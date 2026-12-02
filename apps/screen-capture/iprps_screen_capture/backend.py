"""IPRPS Screen Capture: the capture engine.

Plain Python with no GUI, so it can be tested and used from the command line.
The real work is done by tools every IPRPS OS edition already has:

  * ffmpeg (x11grab)        screen recordings and screenshots with the pointer
  * ffmpeg (libx264, aac)   recording; libvpx-vp9/libopus and gif for exports
  * pactl + parec           which microphones exist, and recording them and the
    (or pw-record)          computer's own sound through PipeWire's Pulse server
  * xfconf-query            the Print Screen keyboard shortcuts in Xfce

Recordings are written in pieces ("segments", Matroska) next to the final file,
so Pause/Resume works and a crash still leaves a playable piece. Stop joins the
pieces and makes the chosen format.

Copyright (C) 2026 Mythical Legends Publishing, LLC
License: GNU GPL v2 (see LICENSE)
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Callable, List, Optional, Tuple

APP_NAME = "IPRPS Screen Capture"
COMMAND = "iprps-capture"
CAPTURES = "IPRPS Captures"

FORMATS = {           # key: (label, extension)
    "mp4": ("MP4 video (plays everywhere)", ".mp4"),
    "webm": ("WebM video (web pages, smaller)", ".webm"),
    "mkv": ("MKV video (safest for long sessions)", ".mkv"),
    "gif": ("Animated GIF (short clips, no sound)", ".gif"),
}

QUALITIES = {         # key: (label, x264 preset, CRF)
    "light": ("Light (older computers)", "ultrafast", 26),
    "standard": ("Standard", "veryfast", 23),
    "high": ("High (bigger files)", "veryfast", 18),
}

AUDIO_RATE = 48000
AUDIO_CHANNELS = 2


# ---------------------------------------------------------------- small helpers

def which(name: str) -> Optional[str]:
    return shutil.which(name)


def run(cmd: List[str], timeout: float = 10) -> Tuple[int, str, str]:
    """Run a command and return (exit code, stdout, stderr); never raises."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, "", str(e)


def even(n: int) -> int:
    """H.264 in yuv420p needs even widths and heights."""
    n = int(n)
    return n - (n % 2)


@dataclass
class Region:
    x: int
    y: int
    w: int
    h: int

    def evened(self) -> "Region":
        return Region(int(self.x), int(self.y), max(2, even(self.w)), max(2, even(self.h)))

    def clamp(self, screen_w: int, screen_h: int) -> "Region":
        x = min(max(0, int(self.x)), max(0, screen_w - 2))
        y = min(max(0, int(self.y)), max(0, screen_h - 2))
        w = min(int(self.w), screen_w - x)
        h = min(int(self.h), screen_h - y)
        return Region(x, y, max(2, w), max(2, h))

    def scaled(self, factor: int) -> "Region":
        f = max(1, int(factor))
        return Region(self.x * f, self.y * f, self.w * f, self.h * f)

    def as_list(self) -> List[int]:
        return [self.x, self.y, self.w, self.h]

    @staticmethod
    def from_list(v) -> Optional["Region"]:
        try:
            x, y, w, h = (int(i) for i in v)
            return Region(x, y, w, h) if w > 1 and h > 1 else None
        except (TypeError, ValueError):
            return None

    def __str__(self) -> str:
        return f"{self.w}×{self.h} at {self.x},{self.y}"


def display_name() -> str:
    d = os.environ.get("DISPLAY", ":0") or ":0"
    return d


def x11grab_input(region: Region, display: Optional[str] = None) -> str:
    return f"{display or display_name()}+{region.x},{region.y}"


# ---------------------------------------------------------------- folders and names

def user_dir(kind: str) -> str:
    """XDG_PICTURES_DIR / XDG_VIDEOS_DIR from ~/.config/user-dirs.dirs, or ~/Pictures."""
    home = os.path.expanduser("~")
    default = {"PICTURES": "Pictures", "VIDEOS": "Videos"}.get(kind, kind.title())
    cfg = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"),
                       "user-dirs.dirs")
    try:
        with open(cfg, encoding="utf-8") as f:
            for line in f:
                m = re.match(rf'\s*XDG_{kind}_DIR\s*=\s*"(.*)"\s*$', line)
                if m:
                    path = m.group(1).replace("$HOME", home)
                    if path.rstrip("/") != home:
                        return path
    except OSError:
        pass
    return os.path.join(home, default)


def default_folder(kind: str) -> str:
    """Where screenshots ("PICTURES") or recordings ("VIDEOS") go by default."""
    return os.path.join(user_dir(kind), CAPTURES)


def campaign_folders() -> List[str]:
    """The folders inside ~/Campaigns (Handouts, Maps, campaign folders...)."""
    root = os.path.join(os.path.expanduser("~"), "Campaigns")
    try:
        names = sorted(n for n in os.listdir(root)
                       if not n.startswith(".") and os.path.isdir(os.path.join(root, n)))
    except OSError:
        return []
    return [os.path.join(root, n) for n in names]


def timestamp(t: Optional[float] = None) -> str:
    return time.strftime("%Y-%m-%d %H-%M-%S", time.localtime(t))


def unique_path(folder: str, stem: str, ext: str) -> str:
    path = os.path.join(folder, stem + ext)
    n = 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{stem} ({n}){ext}")
        n += 1
    return path


def new_name(kind: str, folder: str, ext: str, t: Optional[float] = None) -> str:
    """"Screenshot 2026-12-02 10-57-03.png", "Recording ... .mp4" (never overwrites)."""
    os.makedirs(folder, exist_ok=True)
    return unique_path(folder, f"{kind} {timestamp(t)}", ext)


def human_size(n: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def human_time(seconds: float) -> str:
    s = int(max(0, seconds))
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def free_space(folder: str) -> Optional[int]:
    probe = folder
    while probe and not os.path.isdir(probe):
        parent = os.path.dirname(probe)
        if parent == probe:
            break
        probe = parent
    try:
        st = os.statvfs(probe or "/")
        return st.f_bavail * st.f_frsize
    except OSError:
        return None


# ---------------------------------------------------------------- settings

@dataclass
class Settings:
    shot_mode: str = "screen"            # screen | window | region
    shot_delay: int = 0
    shot_pointer: bool = False
    shot_folder: str = ""
    shot_format: str = "png"             # png | jpg
    after_shot: str = "preview"          # preview | editor | save
    copy_to_clipboard: bool = True
    rec_mode: str = "screen"             # screen | window | region
    rec_monitor: int = -1                # -1 = all monitors
    rec_fps: int = 30
    rec_quality: str = "standard"
    rec_format: str = "mp4"
    rec_folder: str = ""
    rec_pointer: bool = True
    rec_mic: bool = True
    rec_mic_source: str = ""             # "" = the computer's default microphone
    rec_desktop_audio: bool = False
    rec_webcam: bool = False
    rec_webcam_device: str = ""
    rec_webcam_corner: str = "bottom-right"
    rec_webcam_size: int = 20            # percent of the video's width
    rec_countdown: int = 3
    rec_hide_window: bool = True
    last_region: List[int] = field(default_factory=list)
    shortcuts_offered: bool = False

    @staticmethod
    def path() -> str:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
        return os.path.join(base, "iprps-capture", "settings.json")

    @classmethod
    def load(cls) -> "Settings":
        s = cls()
        try:
            with open(cls.path(), encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.items():
                if hasattr(s, k) and type(v) is type(getattr(s, k)):
                    setattr(s, k, v)
        except (OSError, ValueError):
            pass
        if s.rec_format not in FORMATS:
            s.rec_format = "mp4"
        if s.rec_quality not in QUALITIES:
            s.rec_quality = "standard"
        return s

    def save(self) -> None:
        p = self.path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=1)
        os.replace(tmp, p)

    def shot_dir(self) -> str:
        return self.shot_folder or default_folder("PICTURES")

    def rec_dir(self) -> str:
        return self.rec_folder or default_folder("VIDEOS")


# ---------------------------------------------------------------- what's installed

class Tools:
    """What this computer can do. Missing tools switch off only what needs them."""

    def __init__(self):
        self.ffmpeg = which("ffmpeg")
        self.ffprobe = which("ffprobe")
        self.pactl = which("pactl")
        self.parec = which("parec")
        self.pw_record = which("pw-record")
        self.xfconf = which("xfconf-query")
        self.devices: set = set()
        self.encoders: set = set()
        if self.ffmpeg:
            _, out, _ = run([self.ffmpeg, "-hide_banner", "-devices"])
            for line in out.splitlines():
                m = re.match(r"\s*D\S*\s+([\w,]+)\s", line)
                if m:
                    self.devices.update(m.group(1).split(","))
            _, out, _ = run([self.ffmpeg, "-hide_banner", "-encoders"])
            for line in out.splitlines():
                m = re.match(r"\s*[VAS][\w.]{5}\s+(\S+)", line)
                if m:
                    self.encoders.add(m.group(1))

    @property
    def can_record(self) -> bool:
        return bool(self.ffmpeg) and "x11grab" in self.devices

    @property
    def video_encoder(self) -> str:
        return "libx264" if "libx264" in self.encoders else "mpeg4"

    @property
    def audio_method(self) -> Optional[str]:
        """How sound is recorded: 'pulse' (ffmpeg itself), 'parec', 'pw-record', 'alsa' or None."""
        if "pulse" in self.devices and self.pactl:
            return "pulse"
        if self.parec and self.pactl:
            return "parec"
        if self.pw_record:
            return "pw-record"
        if "alsa" in self.devices:
            return "alsa"
        return None

    @property
    def can_desktop_audio(self) -> bool:
        return self.audio_method in ("pulse", "parec", "pw-record")

    def can_format(self, fmt: str) -> bool:
        if fmt == "webm":
            return "libvpx-vp9" in self.encoders or "libvpx" in self.encoders
        if fmt == "gif":
            return "gif" in self.encoders
        return True

    def missing(self) -> List[str]:
        out = []
        if not self.ffmpeg:
            out.append("FFmpeg isn't installed: recording and pointer screenshots are off.")
        elif "x11grab" not in self.devices:
            out.append("This FFmpeg can't capture the screen (x11grab): recording is off.")
        if self.ffmpeg and not self.audio_method:
            out.append("No way to record sound was found (pactl/parec or pw-record).")
        return out


# ---------------------------------------------------------------- sound and cameras

@dataclass
class AudioSource:
    name: str
    description: str
    monitor: bool = False


def parse_pactl_sources(text: str) -> List[AudioSource]:
    """Parse `pactl list sources` (long form)."""
    out: List[AudioSource] = []
    cur: dict = {}

    def flush():
        if cur.get("name"):
            name = cur["name"]
            mon = name.endswith(".monitor") or cur.get("monitor_of", "n/a") not in ("n/a", "")
            out.append(AudioSource(name, cur.get("desc") or name, mon))

    for line in text.splitlines():
        if re.match(r"^\S.*#\d+", line):
            flush()
            cur = {}
            continue
        s = line.strip()
        if s.startswith("Name:"):
            cur["name"] = s[5:].strip()
        elif s.startswith("Description:"):
            cur["desc"] = s[12:].strip()
        elif s.startswith("Monitor of Sink:"):
            cur["monitor_of"] = s[16:].strip()
    flush()
    return out


def parse_pactl_short(text: str) -> List[AudioSource]:
    out = []
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[1]:
            out.append(AudioSource(parts[1], parts[1], parts[1].endswith(".monitor")))
    return out


def audio_sources(tools: Tools) -> List[AudioSource]:
    if not tools.pactl:
        return []
    code, out, _ = run([tools.pactl, "list", "sources"])
    if code == 0 and out.strip():
        found = parse_pactl_sources(out)
        if found:
            return found
    code, out, _ = run([tools.pactl, "list", "short", "sources"])
    return parse_pactl_short(out) if code == 0 else []


def microphones(tools: Tools) -> List[AudioSource]:
    return [s for s in audio_sources(tools) if not s.monitor]


def default_monitor(tools: Tools) -> Optional[str]:
    """The source that carries the computer's own sound (the default speakers' monitor)."""
    if not tools.pactl:
        return None
    code, out, _ = run([tools.pactl, "get-default-sink"])
    sink = out.strip()
    if code == 0 and sink:
        return sink + ".monitor"
    return "@DEFAULT_MONITOR@"


def webcams() -> List[Tuple[str, str]]:
    """(device, name) for every camera: video capture nodes with index 0."""
    out = []
    base = "/sys/class/video4linux"
    try:
        names = sorted(os.listdir(base), key=lambda n: int(re.sub(r"\D", "", n) or 0))
    except OSError:
        return out
    for n in names:
        if not n.startswith("video"):
            continue
        try:
            with open(os.path.join(base, n, "index")) as f:
                if f.read().strip() not in ("0", ""):
                    continue
        except OSError:
            pass
        try:
            with open(os.path.join(base, n, "name")) as f:
                label = f.read().strip()
        except OSError:
            label = n
        out.append((f"/dev/{n}", label or n))
    return out


# ---------------------------------------------------------------- screenshots via ffmpeg

def screenshot_cmd(tools: Tools, region: Region, out_png: str, pointer: bool = True,
                   display: Optional[str] = None) -> List[str]:
    return [tools.ffmpeg or "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "x11grab", "-draw_mouse", "1" if pointer else "0",
            "-video_size", f"{region.w}x{region.h}", "-i", x11grab_input(region, display),
            "-frames:v", "1", "-update", "1", out_png]


def ffmpeg_screenshot(tools: Tools, region: Region, out_png: str, pointer: bool = True) -> Optional[str]:
    """Grab one frame (with the pointer). Returns an error message, or None when it worked."""
    if not tools.ffmpeg or "x11grab" not in tools.devices:
        return "FFmpeg screen capture isn't available"
    code, _, err = run(screenshot_cmd(tools, region, out_png, pointer), timeout=15)
    if code != 0 or not os.path.exists(out_png):
        return (err.strip().splitlines() or ["FFmpeg failed"])[-1]
    return None


# ---------------------------------------------------------------- recording

@dataclass
class RecordOptions:
    region: Region
    out_path: str
    fps: int = 30
    quality: str = "standard"
    fmt: str = "mp4"
    pointer: bool = True
    show_region: bool = False
    mic: Optional[str] = None            # a source name, "default", or None for no microphone
    desktop: Optional[str] = None        # monitor source name, or None for no computer sound
    webcam: Optional[str] = None         # /dev/videoN
    webcam_corner: str = "bottom-right"
    webcam_size: int = 20
    display: Optional[str] = None


def webcam_position(corner: str, margin: int = 16) -> Tuple[str, str]:
    x = f"{margin}" if "left" in corner else f"W-w-{margin}"
    y = f"{margin}" if "top" in corner else f"H-h-{margin}"
    return x, y


def audio_helper_cmd(tools: Tools, method: str, source: str) -> List[str]:
    """A process that writes raw s16le stereo 48 kHz sound to stdout."""
    if method == "parec":
        cmd = [tools.parec or "parec", "--raw", "--format=s16le", f"--rate={AUDIO_RATE}",
               f"--channels={AUDIO_CHANNELS}", "--latency-msec=30"]
        if source and source != "default":
            cmd.append(f"--device={source}")
        return cmd
    if method == "pw-record":
        cmd = [tools.pw_record or "pw-record", "--format", "s16", "--rate", str(AUDIO_RATE),
               "--channels", str(AUDIO_CHANNELS)]
        if source and source.endswith(".monitor"):
            cmd += ["-P", "{ stream.capture.sink=true }"]
        elif source and source != "default":
            cmd += ["--target", source]
        return cmd + ["-"]
    raise ValueError(method)


def build_record_cmd(opts: RecordOptions, tools: Tools, segment: str,
                     audio_fds: Optional[List[int]] = None) -> List[str]:
    """The ffmpeg command for one segment. audio_fds: pipe fds for 'parec'/'pw-record' sources,
    in the order [mic, desktop] (only those that are on)."""
    r = opts.region.evened()
    q = QUALITIES.get(opts.quality, QUALITIES["standard"])
    cmd = [tools.ffmpeg or "ffmpeg", "-hide_banner", "-nostats", "-loglevel", "warning", "-y",
           "-thread_queue_size", "1024", "-f", "x11grab",
           "-framerate", str(int(opts.fps)), "-video_size", f"{r.w}x{r.h}",
           "-draw_mouse", "1" if opts.pointer else "0",
           "-show_region", "1" if opts.show_region else "0",
           "-i", x11grab_input(r, opts.display)]
    n_in = 1
    cam_index = None
    if opts.webcam:
        cmd += ["-thread_queue_size", "512", "-f", "v4l2", "-framerate", str(min(30, int(opts.fps))),
                "-i", opts.webcam]
        cam_index = n_in
        n_in += 1

    sources = [s for s in (opts.mic, opts.desktop) if s]
    method = tools.audio_method
    audio_inputs = []
    fds = list(audio_fds or [])
    for i, src in enumerate(sources):
        if method == "pulse":
            cmd += ["-thread_queue_size", "1024", "-f", "pulse", "-ac", str(AUDIO_CHANNELS),
                    "-i", "default" if src == "default" else src]
        elif method in ("parec", "pw-record"):
            if i >= len(fds):
                continue
            cmd += ["-thread_queue_size", "1024", "-f", "s16le", "-ar", str(AUDIO_RATE),
                    "-ac", str(AUDIO_CHANNELS), "-i", f"pipe:{fds[i]}"]
        elif method == "alsa":
            if src == opts.desktop:      # ALSA alone can't hear the computer's own sound
                continue
            cmd += ["-thread_queue_size", "1024", "-f", "alsa", "-i", "default"]
        else:
            continue
        audio_inputs.append(n_in)
        n_in += 1

    filters = []
    vout = "0:v"
    if cam_index is not None:
        frac = max(5, min(50, int(opts.webcam_size))) / 100.0
        cam_w = max(2, even(r.w * frac))
        x, y = webcam_position(opts.webcam_corner)
        filters.append(f"[{cam_index}:v]scale={cam_w}:-2[cam]")
        filters.append(f"[0:v][cam]overlay={x}:{y}:shortest=0:eof_action=pass,format=yuv420p[v]")
        vout = "[v]"
    aout = None
    if len(audio_inputs) == 1:
        filters.append(f"[{audio_inputs[0]}:a]aresample=async=1000[a]")
        aout = "[a]"
    elif len(audio_inputs) > 1:
        ins = "".join(f"[{i}:a]" for i in audio_inputs)
        filters.append(f"{ins}amix=inputs={len(audio_inputs)}:duration=longest:"
                       f"dropout_transition=0:normalize=0,aresample=async=1000[a]")
        aout = "[a]"
    if filters:
        cmd += ["-filter_complex", ";".join(filters)]
    cmd += ["-map", vout]
    if aout:
        cmd += ["-map", aout]

    venc = tools.video_encoder
    if venc == "libx264":
        cmd += ["-c:v", "libx264", "-preset", q[1], "-crf", str(q[2]), "-tune", "zerolatency"]
    else:
        cmd += ["-c:v", "mpeg4", "-q:v", "3"]
    cmd += ["-pix_fmt", "yuv420p", "-g", str(int(opts.fps) * 2)]
    if aout:
        cmd += ["-c:a", "aac", "-b:a", "160k", "-ar", str(AUDIO_RATE)]
    cmd += ["-f", "matroska", segment]
    return cmd


def concat_list(segments: List[str], list_path: str) -> None:
    with open(list_path, "w", encoding="utf-8") as f:
        for s in segments:
            f.write("file '" + s.replace("'", "'\\''") + "'\n")


def export_cmd(tools: Tools, list_path: str, fmt: str, out_path: str, fps: int = 30) -> List[str]:
    """Join the segments into the final file."""
    base = [tools.ffmpeg or "ffmpeg", "-hide_banner", "-nostats", "-loglevel", "error", "-y",
            "-progress", "pipe:1", "-f", "concat", "-safe", "0", "-i", list_path]
    if fmt == "mp4":
        return base + ["-map", "0", "-c", "copy", "-movflags", "+faststart", out_path]
    if fmt == "mkv":
        return base + ["-map", "0", "-c", "copy", out_path]
    if fmt == "webm":
        v = "libvpx-vp9" if "libvpx-vp9" in tools.encoders else "libvpx"
        a = "libopus" if "libopus" in tools.encoders else "libvorbis"
        return base + ["-map", "0:v", "-map", "0:a?", "-c:v", v, "-crf", "33", "-b:v", "0",
                       "-row-mt", "1", "-deadline", "good", "-cpu-used", "5",
                       "-c:a", a, "-b:a", "128k", out_path]
    if fmt == "gif":
        gfps = max(5, min(15, int(fps)))
        vf = (f"fps={gfps},scale='min(960,iw)':-2:flags=lanczos,split[a][b];"
              f"[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4")
        return base + ["-an", "-filter_complex", vf, "-loop", "0", out_path]
    raise ValueError(fmt)


def probe_duration(tools: Tools, path: str) -> Optional[float]:
    if not tools.ffprobe:
        return None
    code, out, _ = run([tools.ffprobe, "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", path])
    try:
        return float(out.strip()) if code == 0 else None
    except ValueError:
        return None


class Recorder:
    """Records the screen in segments. Events go to on_event(kind, value) from worker threads:
    'state' (idle|recording|paused|finishing|done|failed), 'progress' (0..1 while finishing),
    'done' (final path), 'error' (message)."""

    def __init__(self, opts: RecordOptions, tools: Tools,
                 on_event: Optional[Callable[[str, object], None]] = None):
        self.opts = opts
        self.tools = tools
        self.on_event = on_event or (lambda *_: None)
        self.state = "idle"
        self.segments: List[str] = []
        self.durations: List[float] = []
        self.log: deque = deque(maxlen=200)
        self.proc: Optional[subprocess.Popen] = None
        self.helpers: List[subprocess.Popen] = []
        self._seg_start = 0.0
        self._retried = False
        self._lock = threading.Lock()
        folder = os.path.dirname(os.path.abspath(opts.out_path))
        os.makedirs(folder, exist_ok=True)
        stem = os.path.splitext(os.path.basename(opts.out_path))[0]
        # Next to the final file, not in /tmp (which is RAM on many systems)
        self.workdir = os.path.join(folder, f".{stem}.parts")

    # -- state
    def _set(self, state: str):
        self.state = state
        self.on_event("state", state)

    def elapsed(self) -> float:
        t = sum(self.durations)
        if self.state == "recording":
            t += time.monotonic() - self._seg_start
        return t

    def command_preview(self) -> str:
        fds = [3, 4][: len([s for s in (self.opts.mic, self.opts.desktop) if s])]
        return shlex.join(build_record_cmd(self.opts, self.tools, os.path.join(self.workdir, "part-001.mkv"), fds))

    # -- control
    def start(self) -> None:
        if self.state not in ("idle",):
            return
        os.makedirs(self.workdir, exist_ok=True)
        self._start_segment()

    def pause(self) -> None:
        if self.state == "recording":
            self._stop_segment()
            if self.state != "failed":
                self._set("paused")

    def resume(self) -> None:
        if self.state == "paused":
            self._start_segment()

    def stop(self, wait: bool = False) -> None:
        """Stop and make the final file (in a thread unless wait=True)."""
        if self.state == "recording":
            self._stop_segment()
        if self.state == "failed" or not self.segments:
            if self.state != "failed":
                self._fail("Nothing was recorded.")
            return
        self._set("finishing")
        if wait:
            self._finish()
        else:
            threading.Thread(target=self._finish, daemon=True).start()

    def cancel(self) -> None:
        for p in [self.proc] + self.helpers:
            if p and p.poll() is None:
                try:
                    p.kill()
                except OSError:
                    pass
        self.proc = None
        self.helpers = []
        shutil.rmtree(self.workdir, ignore_errors=True)
        self._set("idle")

    # -- segments
    def _start_segment(self) -> None:
        seg = os.path.join(self.workdir, f"part-{len(self.segments) + 1:03d}.mkv")
        sources = [s for s in (self.opts.mic, self.opts.desktop) if s]
        method = self.tools.audio_method
        fds: List[int] = []
        self.helpers = []
        if method in ("parec", "pw-record"):
            for src in sources:
                try:
                    h = subprocess.Popen(audio_helper_cmd(self.tools, method, src),
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                except OSError as e:
                    self.log.append(f"sound: {e}")
                    continue
                self.helpers.append(h)
                fds.append(h.stdout.fileno())
        cmd = build_record_cmd(self.opts, self.tools, seg, fds)
        self.log.append("$ " + shlex.join(cmd))
        try:
            self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.PIPE, pass_fds=tuple(fds))
        except OSError as e:
            self._kill_helpers()
            self._fail(f"Couldn't start FFmpeg: {e}")
            return
        for h in self.helpers:      # ffmpeg has its own copy now
            h.stdout.close()
        threading.Thread(target=self._read_stderr, args=(self.proc,), daemon=True).start()
        self._seg_start = time.monotonic()
        self.segments.append(seg)
        self._set("recording")
        threading.Thread(target=self._watch, args=(self.proc,), daemon=True).start()

    def _read_stderr(self, proc: subprocess.Popen):
        for raw in iter(proc.stderr.readline, b""):
            line = raw.decode("utf-8", "replace").rstrip()
            if line:
                self.log.append(line)
        proc.stderr.close()

    def _watch(self, proc: subprocess.Popen):
        """Report when FFmpeg stops on its own (no permission, display gone, disk full)."""
        proc.wait()
        try:
            proc.stdin.close()
        except (OSError, ValueError):
            pass
        with self._lock:
            if proc is self.proc and self.state == "recording":
                self.durations.append(time.monotonic() - self._seg_start)
                self.proc = None
                self._kill_helpers()
                seg = self.segments[-1]
                if not os.path.exists(seg) or os.path.getsize(seg) == 0:
                    self.segments.pop()
                    self.durations.pop()
                msg = self.last_error() or f"FFmpeg stopped (exit code {proc.returncode})"
                if not self.segments and (self.opts.mic or self.opts.desktop or self.opts.webcam) \
                        and not self._retried:
                    # Usually a microphone or camera that can't be opened: record without them
                    self._retried = True
                    what = " and ".join(w for w, on in (("sound", self.opts.mic or self.opts.desktop),
                                                       ("webcam", self.opts.webcam)) if on)
                    self.opts.mic = self.opts.desktop = self.opts.webcam = None
                    self.on_event("error", f"Recording without {what}: it couldn't be opened ({msg}).")
                    self.state = "idle"
                    self._start_segment()
                    return
                if self.segments:
                    self.on_event("error", f"Recording stopped unexpectedly: {msg}. "
                                           "What was recorded so far will be saved.")
                    self._set("paused")
                else:
                    self._fail(msg)

    def _stop_segment(self) -> None:
        with self._lock:
            proc, self.proc = self.proc, None
            if not proc:
                return
            self.durations.append(time.monotonic() - self._seg_start)
            try:
                proc.stdin.write(b"q")
                proc.stdin.flush()
                proc.stdin.close()
            except (OSError, ValueError):
                pass
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            self._kill_helpers()
            seg = self.segments[-1] if self.segments else None
            if seg and (not os.path.exists(seg) or os.path.getsize(seg) == 0):
                self.segments.pop()
                self.durations.pop()
                if not self.segments:
                    self._fail(self.last_error() or "FFmpeg didn't write anything.")

    def _kill_helpers(self):
        for h in self.helpers:
            if h.poll() is None:
                h.terminate()
                try:
                    h.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    h.kill()
        self.helpers = []

    def last_error(self) -> str:
        for line in reversed(list(self.log)):    # the reader thread may still be adding lines
            if not line.startswith("$ "):
                return line
        return ""

    def _fail(self, msg: str):
        self.log.append(msg)
        self.on_event("error", msg)
        self._set("failed")

    # -- the final file
    def _finish(self) -> None:
        list_path = os.path.join(self.workdir, "parts.txt")
        concat_list(self.segments, list_path)
        out = self.opts.out_path
        tmp = out + ".partial" + os.path.splitext(out)[1]
        cmd = export_cmd(self.tools, list_path, self.opts.fmt, tmp, self.opts.fps)
        self.log.append("$ " + shlex.join(cmd))
        total = max(0.1, sum(self.durations))
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        except OSError as e:
            self._fail(f"Couldn't start FFmpeg: {e}")
            return
        for line in p.stdout:
            m = re.match(r"out_time_us=(\d+)", line.strip())
            if m:
                self.on_event("progress", min(1.0, int(m.group(1)) / 1e6 / total))
        err = p.stderr.read()
        p.wait()
        p.stdout.close()
        p.stderr.close()
        if p.returncode != 0 or not os.path.exists(tmp) or os.path.getsize(tmp) == 0:
            try:
                os.remove(tmp)
            except OSError:
                pass
            msg = (err.strip().splitlines() or ["FFmpeg couldn't join the recording"])[-1]
            self.log.append(msg)
            self.on_event("error", f"Couldn't make the {self.opts.fmt.upper()} file: {msg}. "
                                   f"The recorded pieces are kept in {self.workdir}")
            self._set("failed")
            return
        os.replace(tmp, out)
        shutil.rmtree(self.workdir, ignore_errors=True)
        self.on_event("progress", 1.0)
        self.on_event("done", out)
        self._set("done")


def leftover_parts(folder: str) -> List[str]:
    """Pieces of recordings that never finished (power cut, crash): folders '.<name>.parts'."""
    try:
        return sorted(os.path.join(folder, n) for n in os.listdir(folder)
                      if n.startswith(".") and n.endswith(".parts")
                      and os.path.isdir(os.path.join(folder, n)))
    except OSError:
        return []


def rescue_parts(tools: Tools, parts_dir: str, fmt: str = "mkv") -> Optional[str]:
    """Join the pieces in a leftover folder into a file. Returns its path, or None."""
    segs = sorted(os.path.join(parts_dir, n) for n in os.listdir(parts_dir)
                  if n.startswith("part-") and n.endswith(".mkv")
                  and os.path.getsize(os.path.join(parts_dir, n)) > 0)
    if not segs:
        return None
    name = os.path.basename(parts_dir)[1:-len(".parts")] + " (recovered)"
    out = unique_path(os.path.dirname(parts_dir), name, FORMATS[fmt][1])
    lst = os.path.join(parts_dir, "parts.txt")
    concat_list(segs, lst)
    code, _, _ = run(export_cmd(tools, lst, fmt, out), timeout=3600)
    if code == 0 and os.path.exists(out):
        shutil.rmtree(parts_dir, ignore_errors=True)
        return out
    return None


# ---------------------------------------------------------------- Xfce keyboard shortcuts

SHORTCUTS = [
    ("Print", f"{COMMAND} --screenshot screen", "Screenshot of the whole screen"),
    ("<Alt>Print", f"{COMMAND} --screenshot window", "Screenshot of the active window"),
    ("<Shift>Print", f"{COMMAND} --screenshot region", "Screenshot of a part of the screen"),
    ("<Primary>Print", f"{COMMAND} --record toggle", "Start or stop recording"),
]
SHORTCUT_CHANNEL = "xfce4-keyboard-shortcuts"


def get_shortcut(tools: Tools, key: str) -> Optional[str]:
    if not tools.xfconf:
        return None
    code, out, _ = run([tools.xfconf, "-c", SHORTCUT_CHANNEL, "-p", f"/commands/custom/{key}"])
    return out.strip() if code == 0 else None


def set_shortcut(tools: Tools, key: str, command: str) -> bool:
    if not tools.xfconf:
        return False
    prop = f"/commands/custom/{key}"
    code, _, _ = run([tools.xfconf, "-c", SHORTCUT_CHANNEL, "-p", prop, "-s", command])
    if code != 0:
        code, _, _ = run([tools.xfconf, "-c", SHORTCUT_CHANNEL, "-p", prop, "-n",
                          "-t", "string", "-s", command])
    return code == 0


def shortcut_is_free(current: Optional[str]) -> bool:
    """A key can be taken over when nothing uses it, it's ours, or its program isn't installed."""
    if not current:
        return True
    try:
        prog = shlex.split(current)[0]
    except (ValueError, IndexError):
        return True
    return os.path.basename(prog) == COMMAND or which(prog) is None


def setup_shortcuts(tools: Tools, force: bool = False) -> List[Tuple[str, str, bool]]:
    """Bind the Print Screen keys. Returns [(key, description, applied)]."""
    result = []
    for key, cmd, desc in SHORTCUTS:
        cur = get_shortcut(tools, key)
        ok = False
        if force or shortcut_is_free(cur):
            ok = set_shortcut(tools, key, cmd)
        else:
            ok = cur == cmd
        result.append((key, desc, ok))
    return result


def key_label(key: str) -> str:
    return (key.replace("<Primary>", "Ctrl+").replace("<Shift>", "Shift+")
               .replace("<Alt>", "Alt+").replace("Print", "Print Screen"))
