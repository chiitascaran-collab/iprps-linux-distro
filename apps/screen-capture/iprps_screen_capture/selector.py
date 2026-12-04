"""IPRPS Screen Capture: choosing a part of the screen or a window.

The screen is frozen (a still picture covers it), the rest is darkened, and the
person drags a rectangle, or clicks a window to take the whole window.

Copyright (C) 2026 Mythical Legends Publishing, LLC
License: GNU GPL v2 (see LICENSE)
"""

from __future__ import annotations

from typing import Callable, List, Optional, Tuple

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gtk  # noqa: E402

from .backend import Region  # noqa: E402

ACCENT = (0.40, 0.75, 1.0)


def root_size() -> Tuple[int, int]:
    root = Gdk.get_default_root_window()
    return root.get_width(), root.get_height()


def scale_factor() -> int:
    try:
        return max(1, Gdk.get_default_root_window().get_scale_factor())
    except Exception:
        return 1


def grab_pixbuf(region: Optional[Region] = None) -> Optional[GdkPixbuf.Pixbuf]:
    """A still picture of the screen (or of a region), without the pointer."""
    root = Gdk.get_default_root_window()
    if region is None:
        region = Region(0, 0, root.get_width(), root.get_height())
    return Gdk.pixbuf_get_from_window(root, region.x, region.y, region.w, region.h)


def monitors() -> List[Tuple[str, Region]]:
    """(label, geometry) for each monitor."""
    display = Gdk.Display.get_default()
    out = []
    for i in range(display.get_n_monitors()):
        m = display.get_monitor(i)
        g = m.get_geometry()
        model = m.get_model() or f"Monitor {i + 1}"
        label = f"{i + 1}: {model} ({g.width}×{g.height})" + (" — main" if m.is_primary() else "")
        out.append((label, Region(g.x, g.y, g.width, g.height)))
    return out


def visible_windows(exclude_xids=()) -> List[Region]:
    """Top-level windows on the current workspace, topmost first, with their frames."""
    screen = Gdk.Screen.get_default()
    out = []
    try:
        stack = screen.get_window_stack() or []
    except Exception:
        stack = []
    for w in reversed(stack):
        try:
            if not w.is_viewable() or (w.get_state() & Gdk.WindowState.ICONIFIED):
                continue
            if hasattr(w, "get_xid") and w.get_xid() in exclude_xids:
                continue
            r = w.get_frame_extents()
        except Exception:
            continue
        if r.width > 20 and r.height > 20:
            out.append(Region(r.x, r.y, r.width, r.height))
    return out


def active_window_region() -> Optional[Region]:
    screen = Gdk.Screen.get_default()
    try:
        w = screen.get_active_window()
    except Exception:
        w = None
    if not w:
        return None
    r = w.get_frame_extents()
    return Region(r.x, r.y, r.width, r.height)


class Selector(Gtk.Window):
    """Full-screen picker. done(region or None) is called once.
    mode: 'region' (drag; a click takes the window under the pointer) or 'window' (click only)."""

    def __init__(self, mode: str, done: Callable[[Optional[Region]], None],
                 still: Optional[GdkPixbuf.Pixbuf] = None, hint: str = ""):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.mode = mode
        self.done = done
        self.finished = False
        self.windows = visible_windows()
        self.still = still or grab_pixbuf()
        self.sw, self.sh = root_size()
        self.start = None
        self.cur = None
        self.hover: Optional[Region] = None
        self.hint = hint or ("Drag to choose an area, or click a window.  Enter: whole screen.  Esc: cancel."
                             if mode == "region" else "Click a window.  Esc: cancel.")
        self.move(0, 0)
        self.set_default_size(self.sw, self.sh)
        self.set_app_paintable(True)
        self.area = Gtk.DrawingArea()
        self.area.set_can_focus(True)
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                             | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.area.connect("draw", self.on_draw)
        self.area.connect("button-press-event", self.on_press)
        self.area.connect("button-release-event", self.on_release)
        self.area.connect("motion-notify-event", self.on_motion)
        self.connect("key-press-event", self.on_key)
        self.add(self.area)

    def run(self):
        self.show_all()
        self.resize(self.sw, self.sh)
        gw = self.get_window()
        seat = Gdk.Display.get_default().get_default_seat()
        cursor = Gdk.Cursor.new_for_display(Gdk.Display.get_default(), Gdk.CursorType.CROSSHAIR)
        for _ in range(20):       # another program may still hold the keyboard for a moment
            status = seat.grab(gw, Gdk.SeatCapabilities.ALL, True, cursor, None, None, None)
            if status == Gdk.GrabStatus.SUCCESS:
                break
            Gtk.main_iteration_do(False)
        self.area.grab_focus()
        x, y = self._pointer()
        self.hover = self._window_at(x, y)

    def _pointer(self):
        seat = Gdk.Display.get_default().get_default_seat()
        _, x, y = seat.get_pointer().get_position()
        return x, y

    def _window_at(self, x, y) -> Optional[Region]:
        for r in self.windows:
            if r.x <= x < r.x + r.w and r.y <= y < r.y + r.h:
                return r.clamp(self.sw, self.sh)
        return None

    def _finish(self, region: Optional[Region]):
        if self.finished:
            return
        self.finished = True
        Gdk.Display.get_default().get_default_seat().ungrab()
        self.hide()
        self.destroy()
        self.done(region.clamp(self.sw, self.sh) if region else None)

    def _rect(self) -> Optional[Region]:
        if not self.start or not self.cur:
            return None
        x0, y0 = self.start
        x1, y1 = self.cur
        return Region(int(min(x0, x1)), int(min(y0, y1)), int(abs(x1 - x0)), int(abs(y1 - y0)))

    # -- events
    def on_key(self, _w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self._finish(None)
        elif ev.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            r = self._rect()
            self._finish(r if r and r.w > 4 and r.h > 4 else Region(0, 0, self.sw, self.sh))
        return True

    def on_press(self, _w, ev):
        if ev.button == 3:
            self._finish(None)
            return True
        if ev.button == 1:
            self.start = (ev.x_root, ev.y_root)
            self.cur = self.start
        return True

    def on_motion(self, _w, ev):
        if self.start and self.mode == "region":
            self.cur = (ev.x_root, ev.y_root)
        else:
            self.hover = self._window_at(ev.x_root, ev.y_root)
        self.area.queue_draw()
        return True

    def on_release(self, _w, ev):
        if ev.button != 1 or not self.start:
            return True
        r = self._rect() if self.mode == "region" else None
        if r and r.w > 4 and r.h > 4:
            self._finish(r)
        else:          # a click: the window under the pointer (or the screen)
            self._finish(self._window_at(ev.x_root, ev.y_root) or Region(0, 0, self.sw, self.sh))
        return True

    # -- drawing
    def on_draw(self, _w, cr):
        if self.still:
            Gdk.cairo_set_source_pixbuf(cr, self.still, 0, 0)
            cr.paint()
        cr.set_source_rgba(0, 0, 0, 0.45)
        r = self._rect() if (self.start and self.mode == "region") else self.hover
        if r and r.w > 0 and r.h > 0:
            cr.rectangle(0, 0, self.sw, self.sh)
            cr.rectangle(r.x, r.y, r.w, r.h)
            cr.set_fill_rule(1)          # EVEN_ODD: darken everything but the choice
            cr.fill()
            cr.set_source_rgb(*ACCENT)
            cr.set_line_width(2)
            cr.rectangle(r.x + 1, r.y + 1, r.w - 2, r.h - 2)
            cr.stroke()
            self._label(cr, f"{r.w} × {r.h}", r.x + 6, r.y - 10 if r.y > 30 else r.y + r.h + 22)
        else:
            cr.paint()
        self._label(cr, self.hint, self.sw / 2, 40, center=True)
        return False

    def _label(self, cr, text, x, y, center=False):
        cr.select_font_face("Sans", 0, 1)
        cr.set_font_size(15)
        ext = cr.text_extents(text)
        if center:
            x -= ext.width / 2
        x = max(4, min(x, self.sw - ext.width - 12))
        cr.set_source_rgba(0.08, 0.09, 0.13, 0.85)
        cr.rectangle(x - 8, y - ext.height - 8, ext.width + 16, ext.height + 14)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(x, y)
        cr.show_text(text)
