# IPRPS Screen Capture for IPRPS OS

Screenshots, a screenshot editor and screen recordings on IPRPS OS. A GTK 3 desktop app that matches the rest of the IPRPS desktop and appears in the **IPRPS** menu.

| Tab | What it does |
|---|---|
| **Screenshot** | The **whole screen**, **a window** (click it) or **part of the screen** (drag a box; the screen freezes while you choose). Optional wait (to open a menu first) and mouse pointer. Saves a PNG or JPEG, copies it ready to paste, then shows it with **Edit**, **Copy**, **Show in Folder** and **Delete**. The last 12 screenshots are shown at the bottom; click one to edit it. |
| **Record** | The whole screen (or one monitor), a window or part of the screen, with the **microphone** and/or **the computer's own sound** (music, the Soundboard, videos), and the **webcam** in a corner if you like. **Pause** and **Resume**; a countdown before it starts; saves as **MP4**, **WebM**, **MKV** or an **animated GIF**. |

**The editor** (Edit, or **≡ → Open a picture to edit…**) adds arrows, boxes, freehand pen, highlighter, text, **numbered markers** (1, 2, 3… for maps and handouts), **Hide** (pixelates names, API keys or spoilers) and **Crop**, with undo. **Save** replaces the picture; **Save As** keeps the original.

**While recording** a small bar shows the time and size, with Pause, Stop and Hide; it stays outside the recorded area when there's room. A red icon in the panel stops the recording too. Recordings are written in pieces next to the final file, so if the computer is switched off mid-recording, the app offers to save what was recorded the next time it opens.

## Keyboard shortcuts

The first time it opens, the app sets these in Xfce (only keys that are free, or that point at a program that isn't installed). **≡ → Use the Print Screen keys** sets them all; change them in **Settings → Keyboard → Application Shortcuts**.

| Keys | Does |
|---|---|
| **Print Screen** | Screenshot of the whole screen |
| **Alt+Print Screen** | Screenshot of the active window |
| **Shift+Print Screen** | Screenshot of part of the screen |
| **Ctrl+Print Screen** | Start recording; press again to stop and save |

From a terminal or a launcher: `iprps-capture --screenshot screen|window|region [--delay N]`, `iprps-capture --record start|stop|toggle|pause`, `iprps-capture --edit picture.png`.

## Where files go

Screenshots: **Pictures/IPRPS Captures**. Recordings: **Videos/IPRPS Captures**. Either can go straight into a *Campaigns* folder (Handouts, Maps, a campaign) or any folder: **Save in**. File names are the date and time, for example `Screenshot 2026-12-02 10-57-03.png`; nothing is ever overwritten. Settings are kept in `~/.config/iprps-capture/settings.json`.

## What it needs

| Package | Why | Edition |
|---|---|---|
| Python 3, **PyGObject 3**, **PyCairo**, **GTK 3** | The app, the area chooser and the editor | Already in every edition (Xfce) |
| **FFmpeg** (x11grab, libx264, AAC; libvpx and GIF for WebM and GIF) | Recording, and screenshots with the pointer | Already in every edition |
| **PulseAudio's tools** (`pactl`, `parec`) or **PipeWire's** `pw-record` | The microphone and the computer's own sound, through PipeWire | Already in every edition |
| `xfconf-query` (Xfconf) | Setting the Print Screen keys | Already in every edition (Xfce) |
| `notify-send` (libnotify) | "Screenshot saved" messages when the window isn't open | Already in every edition |

If a tool is missing, the app still opens, says what's missing, and switches off only what needs it. If the microphone or webcam can't be opened, it records without them and says so.

## Install

**IPRPS → IPRPS Updates → IPRPS apps and optional software → IPRPS Screen Capture → Install**, or `sudo iprps-update install iprps-screen-capture`. Publishing the package: guide **12.16**.

**From the repository, without installing** (for testing): `PYTHONPATH=apps/screen-capture python3 -m iprps_screen_capture`

## Tips

- **Handouts and maps:** Shift+Print Screen around the map, **Edit**, add **Number** markers and **Text**, **Save in → Campaigns/Maps**.
- **Hide before sharing:** use **Hide** over player names, e-mail addresses and API keys before posting a screenshot.
- **Session recordings:** choose **MKV** for long sessions (it survives a power cut best) and **Light** quality on older computers; MP4 plays everywhere.
- **Tutorials for players:** record **Part of the screen** around one app at **15 frames a second**: small, sharp files.
- **Short clips for Discord or a website:** **Animated GIF** (no sound, up to 960 pixels wide).
- **Details (for troubleshooting)** on the Record tab shows the exact FFmpeg command and its messages.

## Files

| Path | What it is |
|---|---|
| `apps/screen-capture/iprps_screen_capture/backend.py` | The capture engine (no GUI): FFmpeg commands, recording in pieces, Pause/Resume, the final file, sound sources, webcams, settings, the Xfce keys |
| `apps/screen-capture/iprps_screen_capture/app.py` | The window, the recording bar, the countdown, the preview and the command line |
| `apps/screen-capture/iprps_screen_capture/selector.py` | Choosing part of the screen or a window |
| `apps/screen-capture/iprps_screen_capture/annotate.py` | The screenshot editor |
| `apps/screen-capture/icon.svg` | The icon |
| `apps/screen-capture/tests/test_backend.py` | Tests: `cd apps/screen-capture && xvfb-run python3 -m unittest discover -s tests -v` (records a real X display with FFmpeg; without a display the live tests are skipped) |
| `rootfs/usr/bin/iprps-capture` | The launcher |
| `packages/iprps-screen-capture/` | The package recipe and menu entry |

## License

© 2026 Mythical Legends Publishing, LLC. Free software under the GNU General Public License, version 2 (see `LICENSE`), like IPRPS OS's other system apps.
