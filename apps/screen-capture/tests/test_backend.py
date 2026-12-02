"""Tests for the IPRPS Screen Capture engine.

    cd apps/screen-capture && python3 -m unittest discover -s tests -v

The recording tests use real FFmpeg on a real X display: they run when DISPLAY is
set (a desktop session, or `xvfb-run`), and are skipped otherwise. Sound is
simulated with FFmpeg's sine-wave generator in place of parec, so no sound card
or microphone is needed.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from iprps_screen_capture import backend as B  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
HAS_X = bool(os.environ.get("DISPLAY")) and FFMPEG is not None


def fake_tools(**kw):
    t = B.Tools.__new__(B.Tools)
    t.ffmpeg, t.ffprobe = "ffmpeg", "ffprobe"
    t.pactl = t.parec = t.pw_record = t.xfconf = None
    t.devices = {"x11grab", "alsa"}
    t.encoders = {"libx264", "aac", "gif", "libvpx-vp9", "libopus"}
    for k, v in kw.items():
        setattr(t, k, v)
    return t


PACTL = """Source #52
	State: SUSPENDED
	Name: alsa_output.pci-0000_00_1f.3.analog-stereo.monitor
	Description: Monitor of Built-in Audio Analog Stereo
	Monitor of Sink: alsa_output.pci-0000_00_1f.3.analog-stereo
Source #53
	State: RUNNING
	Name: alsa_input.usb-Blue_Yeti-00.analog-stereo
	Description: Yeti Stereo Microphone Analog Stereo
	Monitor of Sink: n/a
"""


class Basics(unittest.TestCase):
    def test_region(self):
        r = B.Region(5, 7, 801, 603).evened()
        self.assertEqual((r.w, r.h), (800, 602))
        self.assertEqual(B.Region(-5, -5, 5000, 5000).clamp(1920, 1080).as_list(), [0, 0, 1920, 1080])
        self.assertEqual(B.Region(10, 10, 100, 50).scaled(2).as_list(), [20, 20, 200, 100])
        self.assertIsNone(B.Region.from_list([1, 2]))
        self.assertEqual(B.Region.from_list([1, 2, 30, 40]).as_list(), [1, 2, 30, 40])

    def test_names_never_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            a = B.new_name("Screenshot", d, ".png", t=0)
            open(a, "w").close()
            b = B.new_name("Screenshot", d, ".png", t=0)
            self.assertNotEqual(a, b)
            self.assertTrue(b.endswith(" (2).png"))

    def test_user_dirs(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "cfg"))
            with open(os.path.join(d, "cfg", "user-dirs.dirs"), "w") as f:
                f.write('XDG_PICTURES_DIR="$HOME/Bilder"\n')
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": os.path.join(d, "cfg"), "HOME": d}):
                self.assertEqual(B.default_folder("PICTURES"), os.path.join(d, "Bilder", B.CAPTURES))
                self.assertEqual(B.default_folder("VIDEOS"), os.path.join(d, "Videos", B.CAPTURES))

    def test_settings_roundtrip_and_bad_values(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": d}):
            s = B.Settings.load()
            s.rec_fps = 60
            s.last_region = [1, 2, 300, 200]
            s.save()
            self.assertEqual(B.Settings.load().rec_fps, 60)
            with open(B.Settings.path(), "w") as f:
                json.dump({"rec_fps": "fast", "rec_format": "avi", "bogus": 1}, f)
            s = B.Settings.load()
            self.assertEqual((s.rec_fps, s.rec_format), (30, "mp4"))

    def test_pactl_parsing(self):
        src = B.parse_pactl_sources(PACTL)
        self.assertEqual(len(src), 2)
        self.assertTrue(src[0].monitor)
        self.assertFalse(src[1].monitor)
        self.assertEqual(src[1].description, "Yeti Stereo Microphone Analog Stereo")
        short = B.parse_pactl_short("1\tmic.input\tPipeWire\ts16le 2ch 48000Hz\tIDLE\n2\tspk.monitor\tPipeWire\t-\tIDLE\n")
        self.assertEqual([s.monitor for s in short], [False, True])

    def test_shortcut_rules(self):
        self.assertTrue(B.shortcut_is_free(None))
        self.assertTrue(B.shortcut_is_free("xfce4-screenshooter-that-isnt-installed -r"))
        self.assertTrue(B.shortcut_is_free("iprps-capture --screenshot screen"))
        self.assertFalse(B.shortcut_is_free("sh -c true"))
        self.assertEqual(B.key_label("<Primary>Print"), "Ctrl+Print Screen")


class Commands(unittest.TestCase):
    def opts(self, **kw):
        base = dict(region=B.Region(10, 20, 641, 481), out_path="/tmp/x.mp4", display=":5")
        base.update(kw)
        return B.RecordOptions(**base)

    def test_video_only(self):
        cmd = B.build_record_cmd(self.opts(), fake_tools(), "/tmp/seg.mkv")
        self.assertIn("x11grab", cmd)
        self.assertEqual(cmd[cmd.index("-video_size") + 1], "640x480")
        self.assertEqual(cmd[cmd.index("-i") + 1], ":5+10,20")
        self.assertIn("libx264", cmd)
        self.assertNotIn("-c:a", cmd)
        self.assertEqual(cmd[-1], "/tmp/seg.mkv")

    def test_two_sound_sources_through_pipes(self):
        t = fake_tools(pactl="pactl", parec="parec")
        cmd = B.build_record_cmd(self.opts(mic="default", desktop="spk.monitor"), t, "/tmp/s.mkv", [7, 8])
        self.assertIn("pipe:7", cmd)
        self.assertIn("pipe:8", cmd)
        fc = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("amix=inputs=2", fc)
        self.assertIn("-c:a", cmd)

    def test_alsa_cannot_hear_the_computer(self):
        cmd = B.build_record_cmd(self.opts(mic="default", desktop="x.monitor"), fake_tools(), "/tmp/s.mkv")
        self.assertEqual(cmd.count("alsa"), 1)

    def test_webcam_overlay(self):
        cmd = B.build_record_cmd(self.opts(webcam="/dev/video0", webcam_corner="top-left", webcam_size=25),
                                 fake_tools(devices={"x11grab", "v4l2"}), "/tmp/s.mkv")
        fc = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("scale=160:-2", fc)
        self.assertIn("overlay=16:16", fc)

    def test_helper_commands(self):
        t = fake_tools(parec="parec", pw_record="pw-record")
        self.assertIn("--device=mic1", B.audio_helper_cmd(t, "parec", "mic1"))
        self.assertNotIn("--device=default", " ".join(B.audio_helper_cmd(t, "parec", "default")))
        pw = B.audio_helper_cmd(t, "pw-record", "spk.monitor")
        self.assertIn("{ stream.capture.sink=true }", pw)
        self.assertEqual(pw[-1], "-")

    def test_no_x264_falls_back(self):
        cmd = B.build_record_cmd(self.opts(), fake_tools(encoders={"aac"}), "/tmp/s.mkv")
        self.assertIn("mpeg4", cmd)


@unittest.skipUnless(FFMPEG, "FFmpeg isn't installed")
class Exports(unittest.TestCase):
    """Join two real segments into each format."""

    @classmethod
    def setUpClass(cls):
        cls.tools = B.Tools()
        cls.dir = tempfile.mkdtemp()
        cls.segs = []
        for i, freq in enumerate((440, 660)):
            seg = os.path.join(cls.dir, f"part-00{i + 1}.mkv")
            subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=15",
                            "-f", "lavfi", "-i", f"sine=frequency={freq}", "-t", "1.5",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", seg], check=True)
            cls.segs.append(seg)
        cls.list = os.path.join(cls.dir, "parts.txt")
        B.concat_list(cls.segs, cls.list)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def export(self, fmt):
        if not self.tools.can_format(fmt):
            self.skipTest(f"no encoder for {fmt}")
        out = os.path.join(self.dir, "out" + B.FORMATS[fmt][1])
        p = subprocess.run(B.export_cmd(self.tools, self.list, fmt, out, 15), capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("progress=end", p.stdout)
        d = B.probe_duration(self.tools, out)
        self.assertAlmostEqual(d, 3.0, delta=0.4)
        return out

    def test_mp4(self):
        self.export("mp4")

    def test_mkv(self):
        self.export("mkv")

    def test_webm(self):
        self.export("webm")

    def test_gif(self):
        out = self.export("gif")
        with open(out, "rb") as f:
            self.assertEqual(f.read(4), b"GIF8")

    def test_quote_in_folder_name(self):
        d = os.path.join(self.dir, "Kael's Notes")
        os.makedirs(d, exist_ok=True)
        seg = os.path.join(d, "part-001.mkv")
        shutil.copy(self.segs[0], seg)
        lst = os.path.join(d, "parts.txt")
        B.concat_list([seg], lst)
        out = os.path.join(d, "o.mkv")
        p = subprocess.run(B.export_cmd(self.tools, lst, "mkv", out), capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_rescue_leftover(self):
        d = tempfile.mkdtemp(dir=self.dir)
        parts = os.path.join(d, ".Recording 2026-12-02 10-00-00.parts")
        os.makedirs(parts)
        for s in self.segs:
            shutil.copy(s, parts)
        self.assertEqual(B.leftover_parts(d), [parts])
        out = B.rescue_parts(self.tools, parts, "mkv")
        self.assertTrue(out and os.path.exists(out))
        self.assertIn("(recovered)", out)
        self.assertFalse(os.path.exists(parts))


@unittest.skipUnless(HAS_X, "needs an X display (run with xvfb-run) and FFmpeg")
class LiveRecording(unittest.TestCase):
    """Record the real screen: start, pause, resume, stop, with simulated sound."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.tools = B.Tools()
        if not self.tools.can_record:
            self.skipTest("FFmpeg has no x11grab")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def record(self, opts, pause=False, method=None):
        events = []
        rec = B.Recorder(opts, self.tools, lambda k, v: events.append((k, v)))
        rec.start()
        self.assertEqual(rec.state, "recording", list(rec.log))
        time.sleep(1.5)
        if pause:
            rec.pause()
            self.assertEqual(rec.state, "paused")
            time.sleep(0.8)          # not recorded
            rec.resume()
            time.sleep(1.5)
        rec.stop(wait=True)
        self.assertEqual(rec.state, "done", list(rec.log))
        self.assertIn(("done", opts.out_path), events)
        self.assertFalse(os.path.exists(rec.workdir), "pieces should be removed")
        return rec

    def test_screen_with_pause(self):
        out = os.path.join(self.dir, "rec.mp4")
        opts = B.RecordOptions(region=B.Region(0, 0, 320, 240), out_path=out, fps=15, quality="light")
        rec = self.record(opts, pause=True)
        self.assertEqual(len(rec.segments), 2)
        d = B.probe_duration(self.tools, out)
        self.assertGreater(d, 2.0)
        self.assertLess(d, 4.5, "the paused time must not be in the file")

    def test_sound_through_a_pipe(self):
        """The parec path, with FFmpeg's sine generator standing in for parec."""
        self.tools.pactl = self.tools.parec = "fake"
        self.tools.devices.discard("pulse")
        fake = [FFMPEG, "-v", "error", "-re", "-f", "lavfi", "-i", "sine=frequency=500:sample_rate=48000",
                "-ac", "2", "-f", "s16le", "-"]
        out = os.path.join(self.dir, "rec.mkv")
        opts = B.RecordOptions(region=B.Region(0, 0, 320, 240), out_path=out, fps=15, fmt="mkv",
                               mic="default", desktop="spk.monitor")
        with mock.patch.object(B, "audio_helper_cmd", lambda *a: fake):
            self.record(opts)
        p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
                            "-of", "csv=p=0", out], capture_output=True, text=True)
        self.assertEqual(sorted(p.stdout.split()), ["audio", "video"])

    def test_broken_microphone_records_without_sound(self):
        """A microphone that can't be opened mustn't stop the recording."""
        self.tools.pactl = self.tools.parec = self.tools.pw_record = None
        self.tools.devices = {"x11grab", "alsa"}
        out = os.path.join(self.dir, "rec.mkv")
        opts = B.RecordOptions(region=B.Region(0, 0, 320, 240), out_path=out, fps=15, fmt="mkv", mic="default")
        with mock.patch.dict(os.environ, {"ALSA_CONFIG_PATH": "/nonexistent"}):
            events = []
            rec = B.Recorder(opts, self.tools, lambda k, v: events.append((k, v)))
            rec.start()
            time.sleep(2.5)
            rec.stop(wait=True)
        self.assertEqual(rec.state, "done", list(rec.log))
        self.assertTrue(any(k == "error" and "without sound" in v for k, v in events), events)

    def test_screenshot_with_pointer(self):
        out = os.path.join(self.dir, "shot.png")
        self.assertIsNone(B.ffmpeg_screenshot(self.tools, B.Region(0, 0, 200, 100), out))
        with open(out, "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")

    def test_failure_is_reported(self):
        out = os.path.join(self.dir, "bad.mp4")
        opts = B.RecordOptions(region=B.Region(0, 0, 320, 240), out_path=out, display=":987")
        events = []
        rec = B.Recorder(opts, self.tools, lambda k, v: events.append((k, v)))
        rec.start()
        for _ in range(50):
            if rec.state == "failed":
                break
            time.sleep(0.1)
        self.assertEqual(rec.state, "failed")
        self.assertTrue(any(k == "error" for k, _ in events))


if __name__ == "__main__":
    unittest.main()
