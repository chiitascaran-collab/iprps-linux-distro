"""IPRPS Screen Capture: the GTK 3 window, the recording bar and the command line.

    iprps-capture                          open the window
    iprps-capture --screenshot screen      whole screen   (Print Screen)
    iprps-capture --screenshot window      active window  (Alt+Print Screen)
    iprps-capture --screenshot region      drag an area   (Shift+Print Screen)
    iprps-capture --record toggle          start/stop     (Ctrl+Print Screen)
    iprps-capture --record start|stop|pause
    iprps-capture --edit picture.png       open a picture in the editor

Copyright (C) 2026 Mythical Legends Publishing, LLC
License: GNU GPL v2 (see LICENSE)
"""

from __future__ import annotations

import argparse
import os
import subprocess
import warnings

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango  # noqa: E402

from . import __version__, backend as B  # noqa: E402
from .annotate import Editor, save_pixbuf  # noqa: E402
from .selector import Selector, active_window_region, grab_pixbuf, monitors, root_size, scale_factor  # noqa: E402

warnings.filterwarnings("ignore", category=DeprecationWarning)   # Gtk.StatusIcon

APP_ID = "space.infiniteplane.ScreenCapture"

CSS = b"""
.iprps-title { font-weight: bold; font-size: 115%; }
.iprps-hint { opacity: 0.75; }
.iprps-warning { color: #e5a50a; }
.iprps-error { color: #ed333b; }
.iprps-ok { color: #57e389; }
.iprps-page { padding: 12px; }
.iprps-log { font-family: monospace; font-size: 90%; }
.iprps-big { font-size: 130%; font-weight: bold; padding: 8px 18px; }
.iprps-rec { background-image: none; background-color: #c01c28; color: white; }
.iprps-rec:hover { background-color: #e01b24; }
.iprps-time { font-family: monospace; font-size: 160%; font-weight: bold; }
.iprps-countdown { font-size: 96px; font-weight: bold; color: white; }
.iprps-countdown-bg { background-color: rgba(10, 12, 18, 0.82); border-radius: 24px; }
.iprps-recbar { background-color: #1c1f2b; border: 2px solid #c01c28; }
.iprps-recbar label { color: #f0f0f5; }
.iprps-recbar label.iprps-dot { color: #ed333b; }
.iprps-dot { color: #ed333b; font-size: 130%; }
.iprps-mode { padding: 10px 14px; }
"""


# ---------------------------------------------------------------- small widgets

def _label(text, css=None, xalign=0.0, wrap=False):
    lab = Gtk.Label(label=text, xalign=xalign)
    if wrap:
        lab.set_line_wrap(True)
        lab.set_max_width_chars(70)
    if css:
        for c in css.split():
            lab.get_style_context().add_class(c)
    return lab


def _button(label, icon=None, tooltip=None, css=None):
    b = Gtk.Button(label=label)
    if icon:
        b.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
        b.set_always_show_image(True)
    if tooltip:
        b.set_tooltip_text(tooltip)
    for c in (css or "").split():
        b.get_style_context().add_class(c)
    return b


def _check(label, active=False, tooltip=None):
    c = Gtk.CheckButton(label=label)
    c.set_active(active)
    if tooltip:
        c.set_tooltip_text(tooltip)
    return c


def _combo(items, active_id=None):
    c = Gtk.ComboBoxText()
    for key, text in items:
        c.append(str(key), text)
    if active_id is not None and not c.set_active_id(str(active_id)):
        c.set_active(0)
    elif active_id is None:
        c.set_active(0)
    return c


def _grid():
    g = Gtk.Grid(column_spacing=12, row_spacing=8)
    return g


def _row(grid, row, label, widget, hint=None):
    grid.attach(_label(label), 0, row, 1, 1)
    if hint:
        box = Gtk.Box(spacing=8)
        box.pack_start(widget, False, False, 0)
        box.pack_start(_label(hint, "iprps-hint"), False, False, 0)
        widget = box
    grid.attach(widget, 1, row, 1, 1)


def open_path(path):
    """Open a file or folder in its usual app."""
    for cmd in (["iprps-open", path], ["xdg-open", path]):
        if B.which(cmd[0]):
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
    Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(path).get_uri(), None)


def show_in_folder(path):
    folder = path if os.path.isdir(path) else os.path.dirname(path)
    if B.which("thunar") and os.path.isfile(path):
        subprocess.Popen(["thunar", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        open_path(folder)


def notify(title, body="", icon="iprps-screen-capture"):
    if B.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", B.APP_NAME, "-i", icon, title, body],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_ms(ms, then):
    GLib.timeout_add(max(1, int(ms)), lambda: (then(), False)[1])


class FolderChooser(Gtk.Box):
    """IPRPS Captures, the Campaigns folders, or any folder."""

    def __init__(self, kind, current, on_change):
        super().__init__(spacing=6)
        self.kind = kind
        self.on_change = on_change
        self.combo = Gtk.ComboBoxText()
        self.pack_start(self.combo, False, False, 0)
        self.current = current or ""
        self.fill()
        self.combo.connect("changed", self.changed)

    def fill(self):
        self.combo.remove_all()
        default = B.default_folder(self.kind)
        self.combo.append("", f"{B.CAPTURES} ({os.path.basename(os.path.dirname(default))})")
        home = os.path.expanduser("~")
        for p in B.campaign_folders():
            self.combo.append(p, os.path.relpath(p, home))
        if self.current and self.combo.set_active_id(self.current) is False:
            self.combo.append(self.current, self.current.replace(home, "~", 1))
        self.combo.append("__choose__", "Other folder…")
        self.combo.set_active_id(self.current or "")

    def changed(self, combo):
        cid = combo.get_active_id()
        if cid == "__choose__":
            dlg = Gtk.FileChooserDialog(title="Save captures in", transient_for=self.get_toplevel(),
                                        action=Gtk.FileChooserAction.SELECT_FOLDER)
            dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Choose", Gtk.ResponseType.OK)
            if dlg.run() == Gtk.ResponseType.OK:
                self.current = dlg.get_filename()
            dlg.destroy()
            self.combo.handler_block_by_func(self.changed)
            self.fill()
            self.combo.handler_unblock_by_func(self.changed)
        elif cid is not None:
            self.current = cid
        self.on_change(self.current)


# ---------------------------------------------------------------- countdown and recording bar

class Countdown(Gtk.Window):
    def __init__(self, seconds, done):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.left = seconds
        self.done = done
        self.cancelled = False
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.get_style_context().add_class("iprps-countdown-bg")
        box.set_border_width(24)
        self.num = _label(str(seconds), "iprps-countdown", 0.5)
        box.pack_start(self.num, True, True, 0)
        box.pack_start(_label("Recording starts…", None, 0.5), False, False, 0)
        self.add(box)
        self.set_default_size(260, 220)
        self.set_position(Gtk.WindowPosition.CENTER)

    def run(self):
        if self.left <= 0:
            self.done()
            return
        self.show_all()
        GLib.timeout_add(1000, self.tick)

    def tick(self):
        if self.cancelled:
            self.destroy()
            return False
        self.left -= 1
        if self.left <= 0:
            self.hide()
            self.destroy()
            wait_ms(250, self.done)      # let the screen repaint without us
            return False
        self.num.set_text(str(self.left))
        return True


class RecBar(Gtk.Window):
    """The small always-on-top bar while recording: time, size, Pause, Stop."""

    def __init__(self, app):
        super().__init__(type=Gtk.WindowType.TOPLEVEL, title="Recording — IPRPS Screen Capture")
        self.app = app
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        self.stick()
        box = Gtk.Box(spacing=8)
        box.set_border_width(6)
        self.get_style_context().add_class("iprps-recbar")
        self.dot = _label("●", "iprps-dot")
        self.time = _label("00:00", "iprps-time")
        self.time.set_width_chars(7)          # fixed widths: the buttons mustn't move
        self.size = _label("", "iprps-hint")
        self.size.set_width_chars(8)
        self.pause = Gtk.Button.new_from_icon_name("media-playback-pause-symbolic", Gtk.IconSize.BUTTON)
        self.pause.set_tooltip_text("Pause")
        self.pause.connect("clicked", lambda *_: app.toggle_pause())
        stop = Gtk.Button.new_from_icon_name("media-playback-stop-symbolic", Gtk.IconSize.BUTTON)
        stop.set_tooltip_text("Stop and save (Ctrl+Print Screen)")
        stop.connect("clicked", lambda *_: app.stop_recording())
        hide = Gtk.Button.new_from_icon_name("go-down-symbolic", Gtk.IconSize.BUTTON)
        hide.set_tooltip_text("Hide this bar (stop with Ctrl+Print Screen or the red icon in the panel)")
        hide.connect("clicked", lambda *_: self.hide())
        for w in (self.dot, self.time, self.size, self.pause, stop, hide):
            box.pack_start(w, False, False, 0)
        self.add(box)
        self.progress = Gtk.ProgressBar(show_text=True)
        self.drag = None
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self.on_press)

    def on_press(self, _w, ev):
        if ev.button == 1:
            self.begin_move_drag(ev.button, int(ev.x_root), int(ev.y_root), ev.time)
        return False

    def place(self, region):
        """Bottom-right of the main monitor, outside the recorded area when there's room."""
        self.show_all()
        sw, sh = root_size()
        w, h = self.get_size()
        x, y = sw - w - 24, sh - h - 48
        if region:
            inside = (region.x <= x <= region.x + region.w and region.y <= y <= region.y + region.h)
            if inside and region.y + region.h + h + 8 < sh:
                y = region.y + region.h + 8
            elif inside and region.y - h - 8 > 0:
                y = region.y - h - 8
        self.move(max(0, x), max(0, y))

    def update(self, elapsed, size, paused):
        self.time.set_text(B.human_time(elapsed))
        self.size.set_text(B.human_size(size) if size else "")
        self.dot.set_opacity(0.35 if paused else 1.0)
        self.pause.set_image(Gtk.Image.new_from_icon_name(
            "media-record-symbolic" if paused else "media-playback-pause-symbolic", Gtk.IconSize.BUTTON))
        self.pause.set_tooltip_text("Resume" if paused else "Pause")


class Preview(Gtk.Window):
    """After a screenshot: the picture, and Edit / Copy / Show in folder."""

    def __init__(self, app, pix, path):
        super().__init__(application=app, title="Screenshot saved — IPRPS Screen Capture")
        self.set_icon_name("iprps-screen-capture")
        self.app, self.pix, self.path = app, pix, path
        self.set_keep_above(True)
        self.set_position(Gtk.WindowPosition.CENTER)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(14)
        self.add(box)
        w, h = pix.get_width(), pix.get_height()
        s = min(1.0, 560 / max(1, w), 360 / max(1, h))
        img = Gtk.Image.new_from_pixbuf(pix.scale_simple(max(1, int(w * s)), max(1, int(h * s)),
                                                         GdkPixbuf.InterpType.BILINEAR))
        box.pack_start(img, True, True, 0)
        name = _label(os.path.basename(path), "iprps-title", 0.5)
        name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        box.pack_start(name, False, False, 0)
        size = os.path.getsize(path) if os.path.exists(path) else 0
        self.info = _label(f"{w} × {h} · {B.human_size(size)} · in {os.path.dirname(path).replace(os.path.expanduser('~'), '~')}",
                           "iprps-hint", 0.5)
        box.pack_start(self.info, False, False, 0)
        bb = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
        edit = _button("Edit", "document-edit-symbolic", "Arrows, boxes, text, numbers, hide, crop",
                       "suggested-action")
        edit.connect("clicked", self.on_edit)
        copy = _button("Copy", "edit-copy-symbolic", "Copy the picture to paste into another app")
        copy.connect("clicked", lambda *_: (app.copy_image(pix), self.info.set_text("Copied — paste with Ctrl+V")))
        folder = _button("Show in Folder", "folder-open-symbolic")
        folder.connect("clicked", lambda *_: show_in_folder(path))
        another = _button("New Screenshot", "camera-photo-symbolic")
        another.connect("clicked", lambda *_: (self.destroy(), app.present_main("shot")))
        delete = _button("Delete", "user-trash-symbolic", "Move this screenshot to the trash")
        delete.connect("clicked", self.on_delete)
        for b in (edit, copy, folder, another, delete):
            bb.pack_start(b, False, False, 0)
        box.pack_start(bb, False, False, 0)
        self.connect("key-press-event", lambda _w, e: e.keyval == Gdk.KEY_Escape and self.destroy())
        self.show_all()

    def on_edit(self, *_):
        self.destroy()
        self.app.open_editor(self.pix, self.path)

    def on_delete(self, *_):
        try:
            Gio.File.new_for_path(self.path).trash(None)
        except GLib.Error:
            try:
                os.remove(self.path)
            except OSError:
                pass
        self.app.window and self.app.window.refresh_recent()
        self.destroy()


# ---------------------------------------------------------------- the main window

class CaptureWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="IPRPS Screen Capture")
        self.app = app
        self.s = app.settings
        self.tools = app.tools
        self.set_default_size(760, 640)
        self.set_icon_name("iprps-screen-capture")

        hb = Gtk.HeaderBar(show_close_button=True)
        hb.set_subtitle("Screenshots and screen recordings")
        self.set_titlebar(hb)
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        switcher = Gtk.StackSwitcher(stack=self.stack)
        hb.set_custom_title(switcher)
        self.set_title("IPRPS Screen Capture")
        menu_btn = Gtk.MenuButton()
        menu_btn.set_image(Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.BUTTON))
        menu = Gio.Menu()
        menu.append("Use the Print Screen keys", "app.shortcuts")
        menu.append("Open a picture to edit…", "app.open-picture")
        menu.append("Open the screenshots folder", "app.open-shots")
        menu.append("Open the recordings folder", "app.open-recs")
        menu.append("About IPRPS Screen Capture", "app.about")
        menu_btn.set_menu_model(menu)
        hb.pack_end(menu_btn)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(outer)
        self.bar = Gtk.InfoBar(show_close_button=True)
        self.bar.connect("response", self.on_bar_response)
        self.bar_label = _label("", wrap=True)
        self.bar.get_content_area().add(self.bar_label)
        self.bar.set_no_show_all(True)
        self.bar_action = None
        outer.pack_start(self.bar, False, False, 0)
        outer.pack_start(self.stack, True, True, 0)

        self.stack.add_titled(self.build_shot_page(), "shot", "Screenshot")
        self.stack.add_titled(self.build_rec_page(), "rec", "Record")
        self.connect("delete-event", self.on_delete)
        missing = self.tools.missing()
        if missing:
            self.message(" ".join(missing), Gtk.MessageType.WARNING)

    # -- info bar
    def message(self, text, kind=Gtk.MessageType.INFO, action=None):
        """action: (button label, callback) or None."""
        self.bar.set_message_type(kind)
        self.bar_label.set_text(text)
        area = self.bar.get_action_area()
        for child in area.get_children():
            if child.get_label() != "gtk-close":
                area.remove(child)
        self.bar_action = action[1] if action else None
        if action:
            self.bar.add_button(action[0], 1)
        self.bar.set_no_show_all(False)
        self.bar.show_all()

    def on_bar_response(self, bar, rid):
        if rid == 1 and self.bar_action:
            self.bar_action()
        bar.hide()

    # -- screenshot page
    def build_shot_page(self):
        s = self.s
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        page.get_style_context().add_class("iprps-page")
        page.pack_start(_label("What to capture", "iprps-title"), False, False, 0)
        self.shot_mode = self.mode_buttons(page, s.shot_mode, lambda m: setattr(s, "shot_mode", m))

        g = _grid()
        self.shot_delay = Gtk.SpinButton.new_with_range(0, 60, 1)
        self.shot_delay.set_value(s.shot_delay)
        self.shot_delay.connect("value-changed", lambda w: setattr(s, "shot_delay", int(w.get_value())))
        _row(g, 0, "Wait before capturing", self.shot_delay, "seconds (time to open a menu)")
        self.shot_pointer = _check("Show the mouse pointer", s.shot_pointer,
                                   "Whole screen and window captures only")
        self.shot_pointer.connect("toggled", lambda w: setattr(s, "shot_pointer", w.get_active()))
        self.shot_pointer.set_sensitive(self.tools.can_record)
        g.attach(self.shot_pointer, 1, 1, 1, 1)
        after = _combo([("preview", "Show it, with Edit and Copy"),
                        ("editor", "Open it in the editor"),
                        ("save", "Just save it (and tell me)")], s.after_shot)
        after.connect("changed", lambda w: setattr(s, "after_shot", w.get_active_id()))
        _row(g, 2, "Afterwards", after)
        clip = _check("Also copy it, ready to paste (Ctrl+V)", s.copy_to_clipboard)
        clip.connect("toggled", lambda w: setattr(s, "copy_to_clipboard", w.get_active()))
        g.attach(clip, 1, 3, 1, 1)
        self.shot_folder = FolderChooser("PICTURES", s.shot_folder,
                                         lambda p: (setattr(s, "shot_folder", p), self.refresh_recent()))
        _row(g, 4, "Save in", self.shot_folder)
        fmt = _combo([("png", "PNG (sharp, best for text and maps)"), ("jpg", "JPEG (smaller, for photos)")],
                     s.shot_format)
        fmt.connect("changed", lambda w: setattr(s, "shot_format", w.get_active_id()))
        _row(g, 5, "Picture type", fmt)
        page.pack_start(g, False, False, 0)

        take = _button("Take Screenshot", "camera-photo-symbolic", "Print Screen key: whole screen; "
                       "Alt+Print Screen: window; Shift+Print Screen: part of the screen",
                       "suggested-action iprps-big")
        take.set_halign(Gtk.Align.START)
        take.connect("clicked", lambda *_: self.app.screenshot(self.s.shot_mode, self.s.shot_delay, False))
        page.pack_start(take, False, False, 4)

        page.pack_start(_label("Recent screenshots", "iprps-title"), False, False, 0)
        self.recent = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6,
                                  column_spacing=8, row_spacing=8, homogeneous=True)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_height(130)
        sc.add(self.recent)
        page.pack_start(sc, True, True, 0)
        self.refresh_recent()
        return page

    def mode_buttons(self, page, current, on_change):
        box = Gtk.Box(spacing=6)
        first = None
        buttons = {}
        for key, label, icon in (("screen", "Whole screen", "video-display-symbolic"),
                                 ("window", "A window", "window-new-symbolic"),
                                 ("region", "Part of the screen", "edit-select-all-symbolic")):
            b = Gtk.RadioButton.new_from_widget(first)
            b.set_mode(False)
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            inner.get_style_context().add_class("iprps-mode")
            inner.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DND), False, False, 0)
            inner.pack_start(Gtk.Label(label=label), False, False, 0)
            b.add(inner)
            b.connect("toggled", lambda w, k=key: w.get_active() and on_change(k))
            first = first or b
            buttons[key] = b
            box.pack_start(b, False, False, 0)
        (buttons.get(current) or first).set_active(True)
        page.pack_start(box, False, False, 0)
        return buttons

    def refresh_recent(self):
        for c in self.recent.get_children():
            self.recent.remove(c)
        folder = self.s.shot_dir()
        try:
            files = [os.path.join(folder, n) for n in os.listdir(folder)
                     if n.lower().endswith((".png", ".jpg", ".jpeg"))]
        except OSError:
            files = []
        files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        if not files:
            self.recent.add(_label("Your screenshots will appear here.", "iprps-hint"))
        for p in files[:12]:
            try:
                thumb = GdkPixbuf.Pixbuf.new_from_file_at_scale(p, 150, 96, True)
            except GLib.Error:
                continue
            b = Gtk.Button()
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_tooltip_text(os.path.basename(p) + "\nClick to edit")
            b.add(Gtk.Image.new_from_pixbuf(thumb))
            b.connect("clicked", lambda _b, path=p: self.app.edit_file(path))
            self.recent.add(b)
        self.recent.show_all()

    # -- record page
    def build_rec_page(self):
        s = self.s
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        page.get_style_context().add_class("iprps-page")
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.add(page)

        page.pack_start(_label("What to record", "iprps-title"), False, False, 0)
        self.rec_mode = self.mode_buttons(page, s.rec_mode, self.on_rec_mode)
        mons = monitors()
        self.monitor = _combo([(-1, "All monitors")] + [(i, m[0]) for i, m in enumerate(mons)], s.rec_monitor)
        self.monitor.connect("changed", lambda w: setattr(s, "rec_monitor", int(w.get_active_id() or -1)))
        self.monitor_row = Gtk.Box(spacing=8)
        self.monitor_row.pack_start(_label("Monitor"), False, False, 0)
        self.monitor_row.pack_start(self.monitor, False, False, 0)
        self.monitor_row.set_no_show_all(len(mons) < 2)
        page.pack_start(self.monitor_row, False, False, 0)
        self.same_area = _check("Use the same area as last time", bool(B.Region.from_list(s.last_region)))
        self.same_area.set_no_show_all(True)
        page.pack_start(self.same_area, False, False, 0)

        page.pack_start(_label("Sound", "iprps-title"), False, False, 0)
        sb = _grid()
        self.mic = _check("Microphone", s.rec_mic)
        self.mic.connect("toggled", lambda w: setattr(s, "rec_mic", w.get_active()))
        self.mic_source = Gtk.ComboBoxText()
        self.mic_source.connect("changed", lambda w: setattr(s, "rec_mic_source", w.get_active_id() or ""))
        refresh = Gtk.Button.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        refresh.set_tooltip_text("Look for microphones and cameras again")
        refresh.connect("clicked", lambda *_: self.fill_devices())
        mb = Gtk.Box(spacing=6)
        mb.pack_start(self.mic_source, False, False, 0)
        mb.pack_start(refresh, False, False, 0)
        sb.attach(self.mic, 0, 0, 1, 1)
        sb.attach(mb, 1, 0, 1, 1)
        self.desktop = _check("The computer's own sound (music, Soundboard, videos)", s.rec_desktop_audio)
        self.desktop.connect("toggled", lambda w: setattr(s, "rec_desktop_audio", w.get_active()))
        sb.attach(self.desktop, 0, 1, 2, 1)
        if not self.tools.audio_method:
            self.mic.set_sensitive(False)
        if not self.tools.can_desktop_audio:
            self.desktop.set_sensitive(False)
            self.desktop.set_tooltip_text("Needs pactl and parec (PulseAudio tools) or pw-record")
        page.pack_start(sb, False, False, 0)

        page.pack_start(_label("Webcam", "iprps-title"), False, False, 0)
        wb = _grid()
        self.cam = _check("Show my webcam in a corner", s.rec_webcam)
        self.cam.connect("toggled", lambda w: setattr(s, "rec_webcam", w.get_active()))
        self.cam_device = Gtk.ComboBoxText()
        self.cam_device.connect("changed", lambda w: setattr(s, "rec_webcam_device", w.get_active_id() or ""))
        wb.attach(self.cam, 0, 0, 1, 1)
        wb.attach(self.cam_device, 1, 0, 1, 1)
        corner = _combo([("bottom-right", "Bottom right"), ("bottom-left", "Bottom left"),
                         ("top-right", "Top right"), ("top-left", "Top left")], s.rec_webcam_corner)
        corner.connect("changed", lambda w: setattr(s, "rec_webcam_corner", w.get_active_id()))
        size = Gtk.SpinButton.new_with_range(10, 40, 5)
        size.set_value(s.rec_webcam_size)
        size.connect("value-changed", lambda w: setattr(s, "rec_webcam_size", int(w.get_value())))
        cb = Gtk.Box(spacing=8)
        cb.pack_start(corner, False, False, 0)
        cb.pack_start(size, False, False, 0)
        cb.pack_start(_label("% of the width", "iprps-hint"), False, False, 0)
        wb.attach(cb, 1, 1, 1, 1)
        page.pack_start(wb, False, False, 0)

        page.pack_start(_label("Video", "iprps-title"), False, False, 0)
        vg = _grid()
        fps = _combo([(15, "15 frames a second (slides, maps)"), (24, "24"), (30, "30 (usual)"),
                      (60, "60 (fast action; needs a strong computer)")], s.rec_fps)
        fps.connect("changed", lambda w: setattr(s, "rec_fps", int(w.get_active_id())))
        _row(vg, 0, "Smoothness", fps)
        qual = _combo([(k, v[0]) for k, v in B.QUALITIES.items()], s.rec_quality)
        qual.connect("changed", lambda w: setattr(s, "rec_quality", w.get_active_id()))
        _row(vg, 1, "Quality", qual)
        fmt = _combo([(k, v[0]) for k, v in B.FORMATS.items() if self.tools.can_format(k)], s.rec_format)
        fmt.connect("changed", lambda w: setattr(s, "rec_format", w.get_active_id()))
        _row(vg, 2, "Save as", fmt)
        self.rec_folder = FolderChooser("VIDEOS", s.rec_folder,
                                        lambda p: (setattr(s, "rec_folder", p), self.update_space()))
        _row(vg, 3, "Save in", self.rec_folder)
        cd = Gtk.SpinButton.new_with_range(0, 10, 1)
        cd.set_value(s.rec_countdown)
        cd.connect("value-changed", lambda w: setattr(s, "rec_countdown", int(w.get_value())))
        _row(vg, 4, "Countdown", cd, "seconds")
        ptr = _check("Show the mouse pointer", s.rec_pointer)
        ptr.connect("toggled", lambda w: setattr(s, "rec_pointer", w.get_active()))
        vg.attach(ptr, 1, 5, 1, 1)
        hide = _check("Hide this window while recording", s.rec_hide_window)
        hide.connect("toggled", lambda w: setattr(s, "rec_hide_window", w.get_active()))
        vg.attach(hide, 1, 6, 1, 1)
        page.pack_start(vg, False, False, 0)

        # the footer stays in view: Start, or the recording's status and result
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        sc.set_vexpand(True)
        outer.pack_start(sc, True, True, 0)
        outer.pack_start(Gtk.Separator(), False, False, 0)
        foot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        foot.get_style_context().add_class("iprps-page")
        outer.pack_start(foot, False, False, 0)
        self.rec_actions = Gtk.Box(spacing=12)
        self.start_btn = _button("Start Recording", "media-record-symbolic",
                                 "Ctrl+Print Screen starts and stops recording", "iprps-big iprps-rec")
        self.start_btn.connect("clicked", lambda *_: self.app.start_recording(False))
        self.start_btn.set_sensitive(self.tools.can_record)
        self.rec_actions.pack_start(self.start_btn, False, False, 0)
        self.space = _label("", "iprps-hint")
        self.rec_actions.pack_start(self.space, False, False, 0)
        foot.pack_start(self.rec_actions, False, False, 0)

        # while recording / afterwards
        self.status = Gtk.Box(spacing=10)
        self.status.set_no_show_all(True)
        self.st_time = _label("00:00", "iprps-time")
        self.st_text = _label("", wrap=True)
        self.st_pause = _button("Pause", "media-playback-pause-symbolic")
        self.st_pause.connect("clicked", lambda *_: self.app.toggle_pause())
        self.st_stop = _button("Stop and Save", "media-playback-stop-symbolic", css="suggested-action")
        self.st_stop.connect("clicked", lambda *_: self.app.stop_recording())
        self.st_cancel = _button("Discard", "user-trash-symbolic", "Stop and throw this recording away")
        self.st_cancel.connect("clicked", lambda *_: self.app.cancel_recording())
        for w in (self.st_time, self.st_text, self.st_pause, self.st_stop, self.st_cancel):
            self.status.pack_start(w, False, False, 0)
            w.set_no_show_all(False)
        foot.pack_start(self.status, False, False, 0)
        self.progress = Gtk.ProgressBar(show_text=True)
        self.progress.set_no_show_all(True)
        foot.pack_start(self.progress, False, False, 0)
        self.result = Gtk.Box(spacing=8)
        self.result.set_no_show_all(True)
        self.res_label = _label("", "iprps-ok", wrap=True)
        self.res_open = _button("Play", "media-playback-start-symbolic")
        self.res_folder = _button("Show in Folder", "folder-open-symbolic")
        for w in (self.res_label, self.res_open, self.res_folder):
            self.result.pack_start(w, False, False, 0)
            w.set_no_show_all(False)
        self.res_open.connect("clicked", lambda *_: self.app.last_recording and open_path(self.app.last_recording))
        self.res_folder.connect("clicked", lambda *_: self.app.last_recording
                                and show_in_folder(self.app.last_recording))
        foot.pack_start(self.result, False, False, 0)

        exp = Gtk.Expander(label="Details (for troubleshooting)")
        self.log_view = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.log_view.get_style_context().add_class("iprps-log")
        lsc = Gtk.ScrolledWindow()
        lsc.set_min_content_height(120)
        lsc.add(self.log_view)
        exp.add(lsc)
        page.pack_start(exp, False, False, 0)

        self.fill_devices()
        self.on_rec_mode(s.rec_mode)
        self.update_space()
        return outer

    def on_rec_mode(self, mode):
        self.s.rec_mode = mode
        if not hasattr(self, "same_area"):      # still building the page
            return
        self.monitor.set_sensitive(mode == "screen")
        has_last = bool(B.Region.from_list(self.s.last_region))
        self.same_area.set_visible(mode == "region" and has_last)

    def fill_devices(self):
        self.mic_source.remove_all()
        self.mic_source.append("", "The computer's default microphone")
        for src in B.microphones(self.tools):
            self.mic_source.append(src.name, src.description)
        if not self.mic_source.set_active_id(self.s.rec_mic_source):
            self.mic_source.set_active(0)
        self.cam_device.remove_all()
        cams = B.webcams()
        for dev, name in cams:
            self.cam_device.append(dev, f"{name} ({dev})")
        if cams:
            if not self.cam_device.set_active_id(self.s.rec_webcam_device):
                self.cam_device.set_active(0)
            self.cam.set_sensitive("v4l2" in self.tools.devices or "video4linux2" in self.tools.devices)
        else:
            self.cam_device.append("", "No webcam found")
            self.cam_device.set_active(0)
            self.cam.set_active(False)
            self.cam.set_sensitive(False)

    def update_space(self):
        free = B.free_space(self.s.rec_dir())
        if free is not None:
            self.space.set_text(f"{B.human_size(free)} free · about 2–8 MB a minute at 1080p")

    def set_log(self, lines):
        self.log_view.get_buffer().set_text("\n".join(lines))

    def show_rec_state(self, state, elapsed=0.0, size=0, text=""):
        recording = state in ("recording", "paused")
        for widget, on in ((self.rec_actions, state not in ("recording", "paused", "finishing")),
                           (self.status, recording), (self.progress, state == "finishing"),
                           (self.result, state == "done")):
            if on:
                widget.set_no_show_all(False)        # show_all() skips widgets marked no-show-all
                widget.show_all()
            else:
                widget.hide()
        if recording:
            self.st_time.set_text(B.human_time(elapsed))
            self.st_text.set_text(("Paused" if state == "paused" else "Recording") +
                                  (f" · {B.human_size(size)}" if size else ""))
            self.st_pause.set_label("Resume" if state == "paused" else "Pause")
        if state == "done" and text:
            self.res_label.set_text(text)

    def on_delete(self, *_):
        self.app.settings.save()
        if self.app.recorder and self.app.recorder.state in ("recording", "paused", "finishing"):
            self.hide()      # keep recording; the bar and Ctrl+Print Screen still work
            return True
        return False


# ---------------------------------------------------------------- the application

class CaptureApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.settings = B.Settings.load()
        self.tools = None
        self.window = None
        self.recorder = None
        self.recbar = None
        self.tray = None
        self.countdown = None
        self.last_recording = None
        self.busy = False
        self.window_was_visible = False
        self.rec_region = None
        self._clip_hold = False

    # -- setup
    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.tools = B.Tools()
        settings = Gtk.Settings.get_default()
        if settings:
            settings.set_property("gtk-application-prefer-dark-theme", True)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        for name, cb in (("shortcuts", lambda *_: self.setup_keys(True)),
                         ("open-picture", lambda *_: self.choose_picture()),
                         ("open-shots", lambda *_: self.open_folder(self.settings.shot_dir())),
                         ("open-recs", lambda *_: self.open_folder(self.settings.rec_dir())),
                         ("about", lambda *_: self.about())):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", cb)
            self.add_action(a)

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        p = argparse.ArgumentParser(prog=B.COMMAND, add_help=True, exit_on_error=False)
        p.add_argument("--screenshot", choices=["screen", "window", "region"])
        p.add_argument("--delay", type=int, default=0)
        p.add_argument("--record", choices=["start", "stop", "toggle", "pause"])
        p.add_argument("--edit", metavar="PICTURE")
        p.add_argument("--version", action="store_true")
        try:
            a, _ = p.parse_known_args(args)
        except (argparse.ArgumentError, SystemExit):
            cmdline.printerr(p.format_usage())
            return 2
        if a.version:
            cmdline.print_literal(f"{B.APP_NAME} {__version__}\n")
            return 0
        if a.edit:
            path = a.edit if os.path.isabs(a.edit) else os.path.join(cmdline.get_cwd() or "", a.edit)
            self.edit_file(path)
        elif a.screenshot:
            self.screenshot(a.screenshot, max(0, a.delay), True)
        elif a.record:
            self.record_command(a.record)
        else:
            self.present_main()
        return 0

    def do_activate(self):
        self.present_main()

    def ensure_window(self):
        if not self.window:
            self.window = CaptureWindow(self)
            self.window.connect("destroy", lambda *_: setattr(self, "window", None))
            self.window.show_all()
            self.window.hide()
            self.first_run_checks()
        return self.window

    def present_main(self, page=None):
        w = self.ensure_window()
        if page:
            w.stack.set_visible_child_name(page)
        w.present()

    def first_run_checks(self):
        s = self.settings
        if not s.shortcuts_offered and self.tools.xfconf:
            s.shortcuts_offered = True
            res = B.setup_shortcuts(self.tools, force=False)
            done = [B.key_label(k) for k, _, ok in res if ok]
            if done:
                self.window.message("Keyboard shortcuts are ready: " + ", ".join(done) +
                                    ". Change them in Settings → Keyboard → Application Shortcuts.")
            s.save()
        for parts in B.leftover_parts(s.rec_dir()):
            name = os.path.basename(parts)[1:-len(".parts")]
            self.window.message(f"A recording didn't finish (\"{name}\"): the computer may have been "
                                "switched off while recording. Save what was recorded?",
                                Gtk.MessageType.WARNING,
                                ("Save it", lambda p=parts: self.rescue(p)))
            self.window.stack.set_visible_child_name("rec")
            break

    def rescue(self, parts):
        out = B.rescue_parts(self.tools, parts, "mkv")
        if out:
            self.last_recording = out
            self.window.show_rec_state("done", text=f"Saved {os.path.basename(out)}")
        else:
            self.window.message("Couldn't join the pieces. They're kept in " + parts, Gtk.MessageType.ERROR)

    # -- menu actions
    def setup_keys(self, force):
        if not self.tools.xfconf:
            self.ensure_window().message("xfconf-query isn't installed, so the keys can't be set here.",
                                         Gtk.MessageType.WARNING)
            return
        res = B.setup_shortcuts(self.tools, force=force)
        lines = [f"{B.key_label(k)}: {d}" + ("" if ok else " (couldn't set)") for k, d, ok in res]
        self.present_main()
        self.window.message("Keyboard shortcuts — " + "; ".join(lines))

    def open_folder(self, folder):
        os.makedirs(folder, exist_ok=True)
        open_path(folder)

    def choose_picture(self):
        dlg = Gtk.FileChooserDialog(title="Open a picture to edit", transient_for=self.window,
                                    action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.OK)
        f = Gtk.FileFilter()
        f.set_name("Pictures")
        f.add_pixbuf_formats()
        dlg.add_filter(f)
        dlg.set_current_folder(self.settings.shot_dir() if os.path.isdir(self.settings.shot_dir())
                               else os.path.expanduser("~"))
        if dlg.run() == Gtk.ResponseType.OK:
            self.edit_file(dlg.get_filename())
        dlg.destroy()

    def about(self):
        d = Gtk.AboutDialog(transient_for=self.window, modal=True)
        d.set_program_name(B.APP_NAME)
        d.set_version(__version__)
        d.set_logo_icon_name("iprps-screen-capture")
        d.set_comments("Screenshots, a screenshot editor and screen recordings for IPRPS OS.\n"
                       "Recording uses FFmpeg.")
        d.set_copyright("© 2026 Mythical Legends Publishing, LLC")
        d.set_license_type(Gtk.License.GPL_2_0_ONLY)
        d.set_website("https://infiniteplane.space")
        d.run()
        d.destroy()

    # -- clipboard
    def copy_image(self, pix):
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_image(pix)
        clip.store()
        if not self._clip_hold:      # keep serving the picture until something else is copied
            self._clip_hold = True
            self.hold()

            def released(*_):
                if self._clip_hold:
                    self._clip_hold = False
                    clip.disconnect_by_func(released)
                    self.release()
                return False
            GLib.timeout_add_seconds(1, lambda: (clip.connect("owner-change", released), False)[1])
            GLib.timeout_add_seconds(600, released)

    # -- screenshots
    def screenshot(self, mode, delay, from_keys):
        if self.busy:
            return
        self.busy = True
        self.hold()
        w = self.window
        self.window_was_visible = bool(w and w.get_visible())
        if w:
            w.hide()
        wait_ms(delay * 1000 + (350 if self.window_was_visible else 120),
                lambda: self._grab(mode, from_keys))

    def _grab(self, mode, from_keys):
        s = self.settings
        sw, sh = root_size()
        whole = B.Region(0, 0, sw, sh)
        if mode == "screen":
            self._shot_region(whole, None, pointer=s.shot_pointer)
        elif mode == "window" and from_keys:
            r = active_window_region()
            self._shot_region(r.clamp(sw, sh) if r else whole, None, pointer=s.shot_pointer)
        else:
            still = grab_pixbuf()
            sel = Selector(mode, lambda r: self._selected(r, still, mode), still)
            sel.run()

    def _selected(self, region, still, mode):
        if not region:
            self._shot_done(None)
            return
        if mode == "window" and self.settings.shot_pointer:
            self._shot_region(region, None, pointer=True)
            return
        self._shot_region(region, still.new_subpixbuf(region.x, region.y, region.w, region.h).copy(), False)

    def _shot_region(self, region, pix, pointer):
        if pix is None and pointer and self.tools.can_record:
            tmp = os.path.join(GLib.get_user_runtime_dir() or "/tmp", f"iprps-capture-{os.getpid()}.png")
            err = B.ffmpeg_screenshot(self.tools, region.scaled(scale_factor()), tmp, pointer=True)
            if not err:
                try:
                    pix = GdkPixbuf.Pixbuf.new_from_file(tmp)
                except GLib.Error:
                    pix = None
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        if pix is None:
            pix = grab_pixbuf(region)
        self._shot_done(pix)

    def _shot_done(self, pix):
        self.busy = False
        s = self.settings
        if pix is None:
            if self.window_was_visible:
                self.window.present()
            self.release()
            return
        ext = "." + ("jpg" if s.shot_format == "jpg" else "png")
        path = B.new_name("Screenshot", s.shot_dir(), ext)
        try:
            save_pixbuf(pix, path)
        except Exception as e:
            notify("Couldn't save the screenshot", str(e), "dialog-error")
            self.release()
            return
        if s.copy_to_clipboard:
            self.copy_image(pix)
        if self.window:
            self.window.refresh_recent()
            if self.window_was_visible:
                self.window.present()
        if s.after_shot == "editor":
            self.open_editor(pix, path)
        elif s.after_shot == "preview":
            Preview(self, pix, path).present()
        else:
            notify("Screenshot saved", path + ("\nCopied — paste with Ctrl+V" if s.copy_to_clipboard else ""))
        self.release()

    def open_editor(self, pix, path):
        ed = Editor(self, pix, path, on_saved=lambda p: self.window and self.window.refresh_recent(),
                    copy=self.copy_image)
        ed.show_all()
        ed.present()

    def edit_file(self, path):
        try:
            pix = GdkPixbuf.Pixbuf.new_from_file(path)
        except GLib.Error as e:
            self.present_main()
            self.window.message(f"Couldn't open {os.path.basename(path)}: {e.message}", Gtk.MessageType.ERROR)
            return
        self.open_editor(pix, path)

    # -- recording
    def record_command(self, what):
        state = self.recorder.state if self.recorder else "idle"
        active = state in ("recording", "paused")
        if what == "start" or (what == "toggle" and not active and state != "finishing"):
            if not active and not self.countdown:
                self.start_recording(True)
            elif self.countdown:
                self.countdown.cancelled = True
                self.countdown = None
                self._after_rec()
        elif what in ("stop", "toggle") and active:
            self.stop_recording()
        elif what == "pause" and active:
            self.toggle_pause()

    def start_recording(self, from_keys):
        if not self.tools.can_record:
            self.present_main("rec")
            return
        if self.recorder and self.recorder.state in ("recording", "paused", "finishing"):
            return
        if self.busy:          # already choosing an area or counting down
            return
        s = self.settings
        s.save()
        self.hold()
        self.busy = True
        w = self.window
        self.window_was_visible = bool(w and w.get_visible())
        if w and (s.rec_hide_window or s.rec_mode != "screen"):
            w.iconify() if s.rec_mode == "screen" else w.hide()
        sw, sh = root_size()
        mode = s.rec_mode
        if mode == "region" and w and w.same_area.get_active() and B.Region.from_list(s.last_region):
            wait_ms(300, lambda: self._rec_region(B.Region.from_list(s.last_region).clamp(sw, sh)))
        elif mode == "screen":
            mons = monitors()
            r = mons[s.rec_monitor][1] if 0 <= s.rec_monitor < len(mons) else B.Region(0, 0, sw, sh)
            wait_ms(300, lambda: self._rec_region(r))
        elif mode == "window" and from_keys:
            r = active_window_region()
            self._rec_region(r.clamp(sw, sh) if r else B.Region(0, 0, sw, sh))
        else:
            def go():
                Selector(mode, self._rec_region,
                         hint=("Drag the area to record, or click a window.  Enter: whole screen.  Esc: cancel."
                               if mode == "region" else "Click the window to record.  Esc: cancel.")).run()
            wait_ms(300, go)

    def _rec_region(self, region):
        s = self.settings
        if not region:
            self.busy = False
            self._after_rec()
            return
        if s.rec_mode == "region":
            s.last_region = region.as_list()
            s.save()
        self.rec_region = region
        fmt = s.rec_format if self.tools.can_format(s.rec_format) else "mp4"
        out = B.new_name("Recording", s.rec_dir(), B.FORMATS[fmt][1])
        mic = None
        if s.rec_mic and self.tools.audio_method:
            mic = s.rec_mic_source or "default"
        desktop = B.default_monitor(self.tools) if (s.rec_desktop_audio and self.tools.can_desktop_audio) else None
        cam = s.rec_webcam_device if (s.rec_webcam and s.rec_webcam_device) else None
        opts = B.RecordOptions(region=region.scaled(scale_factor()).evened(), out_path=out, fps=s.rec_fps,
                               quality=s.rec_quality, fmt=fmt, pointer=s.rec_pointer,
                               show_region=s.rec_mode != "screen", mic=mic, desktop=desktop, webcam=cam,
                               webcam_corner=s.rec_webcam_corner, webcam_size=s.rec_webcam_size)
        self.recorder = B.Recorder(opts, self.tools, self._event)
        if self.window:
            self.window.set_log([self.recorder.command_preview()])

        def begin():
            self.countdown = None
            self.busy = False        # screenshots work while recording
            if self.recorder:
                self.recorder.start()
        self.countdown = Countdown(s.rec_countdown, begin)
        self.countdown.run()

    def _event(self, kind, value):
        GLib.idle_add(self._on_event, kind, value)

    def _on_event(self, kind, value):
        r = self.recorder
        w = self.window
        if kind == "state":
            if value == "recording":
                self._show_controls()
            if value in ("done", "failed", "idle"):
                self._hide_controls()
            if value == "finishing":
                if self.recbar:
                    self.recbar.hide()
                self.ensure_window()
                self.window.show_rec_state("finishing")
                self.window.progress.set_fraction(0)
                self.window.progress.set_text("Saving the recording…")
                if r and r.opts.fmt in ("webm", "gif"):
                    self.present_main("rec")
            if value == "failed":
                self.present_main("rec")
                self.window.show_rec_state("idle")
                self.window.set_log(list(r.log) if r else [])
                self._after_rec(restore=False)
            if value == "idle":
                self.ensure_window().show_rec_state("idle")
            self._tick()
        elif kind == "progress" and w:
            w.progress.set_fraction(float(value))
            w.progress.set_text(f"Saving the recording… {int(float(value) * 100)}%")
        elif kind == "error":
            self.ensure_window()
            self.window.message(str(value), Gtk.MessageType.ERROR)
            notify("Recording problem", str(value), "dialog-error")
        elif kind == "done":
            self.last_recording = value
            size = os.path.getsize(value) if os.path.exists(value) else 0
            dur = sum(r.durations) if r else 0
            text = f"Saved {os.path.basename(value)} ({B.human_time(dur)}, {B.human_size(size)})"
            self.ensure_window().show_rec_state("done", text=text)
            self.window.set_log(list(r.log) if r else [])
            self.window.update_space()
            notify("Recording saved", value)
            self._after_rec(restore=False)
            self.present_main("rec")
        return False

    def _show_controls(self):
        if not self.recbar:
            self.recbar = RecBar(self)
        if not self.recbar.get_visible():
            self.recbar.place(self.rec_region)
        if not self.tray:
            try:
                self.tray = Gtk.StatusIcon.new_from_icon_name("media-record")
                self.tray.set_tooltip_text("Recording — click to stop and save")
                self.tray.connect("activate", lambda *_: self.stop_recording())
                self.tray.connect("popup-menu", lambda *_: self.recbar and self.recbar.show_all())
            except Exception:
                self.tray = None
        if self.tray:
            self.tray.set_visible(True)
        if not getattr(self, "_ticking", False):
            self._ticking = True
            GLib.timeout_add(500, self._tick)

    def _hide_controls(self):
        if self.recbar:
            self.recbar.hide()
        if self.tray:
            self.tray.set_visible(False)

    def _tick(self):
        r = self.recorder
        if not r or r.state not in ("recording", "paused"):
            self._ticking = False
            if self.window and r:
                self.window.show_rec_state(r.state)
            return False
        size = 0
        try:
            for n in os.listdir(r.workdir):
                size += os.path.getsize(os.path.join(r.workdir, n))
        except OSError:
            pass
        el = r.elapsed()
        if self.recbar:
            self.recbar.update(el, size, r.state == "paused")
        if self.tray:
            self.tray.set_tooltip_text(f"Recording {B.human_time(el)} — click to stop and save")
        if self.window:
            self.window.show_rec_state(r.state, el, size)
        return True

    def toggle_pause(self):
        r = self.recorder
        if not r:
            return
        if r.state == "recording":
            r.pause()
        elif r.state == "paused":
            r.resume()
        self._tick()

    def stop_recording(self):
        r = self.recorder
        if r and r.state in ("recording", "paused"):
            r.stop()

    def cancel_recording(self):
        r = self.recorder
        if not r:
            return
        d = Gtk.MessageDialog(transient_for=self.window, message_type=Gtk.MessageType.QUESTION,
                              buttons=Gtk.ButtonsType.YES_NO, text="Throw this recording away?")
        if d.run() == Gtk.ResponseType.YES:
            r.cancel()
            self._hide_controls()
            self._after_rec()
        d.destroy()

    def _after_rec(self, restore=True):
        self.busy = False
        if restore and self.window_was_visible and self.window:
            self.window.present()
        self.release()


def main(argv=None):
    import sys
    GLib.set_prgname("iprps-screen-capture")          # matches StartupWMClass in the menu entry
    GLib.set_application_name(B.APP_NAME)
    return CaptureApp().run(argv if argv is not None else sys.argv)
