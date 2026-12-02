"""IPRPS Screen Capture: the screenshot editor.

Arrows, boxes, a pen, highlighter, text, numbered markers (handy on maps),
"hide" (pixelate names, API keys or spoilers) and crop. Nothing changes the
original picture until you save.

Copyright (C) 2026 Mythical Legends Publishing, LLC
License: GNU GPL v2 (see LICENSE)
"""

from __future__ import annotations

import math
import os
from typing import Callable, List, Optional

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gtk, Pango  # noqa: E402

from . import backend as B  # noqa: E402

TOOLS = [  # key, label, icon, tooltip
    ("arrow", "Arrow", "go-next-symbolic", "Drag to draw an arrow"),
    ("box", "Box", "media-playback-stop-symbolic", "Drag to draw a box"),
    ("pen", "Pen", "document-edit-symbolic", "Draw freehand"),
    ("highlight", "Highlight", "edit-select-all-symbolic", "Drag over something to highlight it"),
    ("text", "Text", "insert-text-symbolic", "Click where the text goes"),
    ("number", "Number", "zoom-original-symbolic", "Click to place numbered markers 1, 2, 3…"),
    ("hide", "Hide", "view-conceal-symbolic", "Drag over names, keys or spoilers to pixelate them"),
    ("crop", "Crop", "object-flip-horizontal-symbolic", "Drag to keep only part of the picture"),
]


def _rgba(c: Gdk.RGBA):
    return (c.red, c.green, c.blue, c.alpha)


def _norm(x0, y0, x1, y1):
    return min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)


def pixelate(base: GdkPixbuf.Pixbuf, x, y, w, h) -> Optional[GdkPixbuf.Pixbuf]:
    x, y = max(0, int(x)), max(0, int(y))
    w = min(int(w), base.get_width() - x)
    h = min(int(h), base.get_height() - y)
    if w < 2 or h < 2:
        return None
    sub = base.new_subpixbuf(x, y, w, h)
    block = max(6, min(w, h) // 8)
    small = sub.scale_simple(max(1, w // block), max(1, h // block), GdkPixbuf.InterpType.BILINEAR)
    return small.scale_simple(w, h, GdkPixbuf.InterpType.NEAREST)


def draw_shape(cr, s: dict, base: GdkPixbuf.Pixbuf):
    k = s["kind"]
    r, g, b, a = s["color"]
    w = s["width"]
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    if k == "hide":
        x, y, ww, hh = _norm(*s["pts"])
        pix = pixelate(base, x, y, ww, hh)
        if pix:
            Gdk.cairo_set_source_pixbuf(cr, pix, max(0, int(x)), max(0, int(y)))
            cr.paint()
        return
    if k == "highlight":
        x, y, ww, hh = _norm(*s["pts"])
        cr.set_source_rgba(r, g, b, 0.35)
        cr.rectangle(x, y, ww, hh)
        cr.fill()
        return
    cr.set_source_rgba(r, g, b, a)
    if k == "box":
        x, y, ww, hh = _norm(*s["pts"])
        cr.set_line_width(w)
        cr.rectangle(x, y, ww, hh)
        cr.stroke()
    elif k == "arrow":
        x0, y0, x1, y1 = s["pts"]
        cr.set_line_width(w)
        ang = math.atan2(y1 - y0, x1 - x0)
        head = max(12, w * 4)
        bx, by = x1 - head * 0.8 * math.cos(ang), y1 - head * 0.8 * math.sin(ang)
        cr.move_to(x0, y0)
        cr.line_to(bx, by)
        cr.stroke()
        cr.move_to(x1, y1)
        cr.line_to(x1 - head * math.cos(ang - 0.45), y1 - head * math.sin(ang - 0.45))
        cr.line_to(x1 - head * math.cos(ang + 0.45), y1 - head * math.sin(ang + 0.45))
        cr.close_path()
        cr.fill()
    elif k == "pen":
        pts = s["pts"]
        if len(pts) >= 2:
            cr.set_line_width(w)
            cr.move_to(*pts[0])
            for p in pts[1:]:
                cr.line_to(*p)
            cr.stroke()
    elif k == "text":
        size = 8 + w * 4
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(size)
        x, y = s["pts"]
        for i, line in enumerate(s["text"].split("\n")):
            ly = y + size * (i + 1)
            cr.move_to(x, ly)
            cr.text_path(line)
            cr.set_source_rgba(0, 0, 0, 0.75)        # dark outline: readable on any background
            cr.set_line_width(max(2, size / 7))
            cr.stroke_preserve()
            cr.set_source_rgba(r, g, b, a)
            cr.fill()
    elif k == "number":
        rad = 10 + w * 2
        x, y = s["pts"]
        cr.arc(x, y, rad, 0, 2 * math.pi)
        cr.fill()
        cr.arc(x, y, rad, 0, 2 * math.pi)
        cr.set_source_rgb(1, 1, 1)
        cr.set_line_width(2)
        cr.stroke()
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(rad * 1.1)
        t = str(s["n"])
        ext = cr.text_extents(t)
        cr.move_to(x - ext.width / 2 - ext.x_bearing, y - ext.height / 2 - ext.y_bearing)
        cr.show_text(t)


def render(base: GdkPixbuf.Pixbuf, shapes: List[dict], crop=None) -> GdkPixbuf.Pixbuf:
    """The finished picture at full size."""
    w, h = base.get_width(), base.get_height()
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    Gdk.cairo_set_source_pixbuf(cr, base, 0, 0)
    cr.paint()
    for s in shapes:
        cr.save()
        draw_shape(cr, s, base)
        cr.restore()
    surf.flush()
    out = Gdk.pixbuf_get_from_surface(surf, 0, 0, w, h)
    if crop:
        x, y, cw, ch = (int(v) for v in crop)
        x, y = max(0, x), max(0, y)
        cw, ch = min(cw, w - x), min(ch, h - y)
        if cw > 1 and ch > 1:
            out = out.new_subpixbuf(x, y, cw, ch).copy()
    return out


def save_pixbuf(pix: GdkPixbuf.Pixbuf, path: str) -> None:
    ext = os.path.splitext(path)[1].lower()
    if ext in (".jpg", ".jpeg"):
        if pix.get_has_alpha():
            pix = pix.composite_color_simple(pix.get_width(), pix.get_height(),
                                             GdkPixbuf.InterpType.NEAREST, 255, 8, 0xffffff, 0xffffff)
        pix.savev(path, "jpeg", ["quality"], ["92"])
    else:
        pix.savev(path, "png", [], [])


class Editor(Gtk.Window):
    def __init__(self, app, pixbuf: GdkPixbuf.Pixbuf, path: Optional[str],
                 on_saved: Optional[Callable[[str], None]] = None, copy: Optional[Callable] = None):
        super().__init__(application=app, title="Edit screenshot — IPRPS Screen Capture")
        self.set_icon_name("iprps-screen-capture")
        self.base = pixbuf
        self.path = path
        self.on_saved = on_saved or (lambda p: None)
        self.copy_cb = copy
        self.shapes: List[dict] = []
        self.redo: List[dict] = []
        self.crop = None
        self.drag = None
        self.tool = "arrow"
        self.dirty = False
        self.scale = 1.0
        self.ox = self.oy = 0
        sw, sh = Gdk.Screen.get_default().get_width(), Gdk.Screen.get_default().get_height()
        self.set_default_size(min(1200, int(sw * 0.85)), min(860, int(sh * 0.85)))

        hb = Gtk.HeaderBar(show_close_button=True)
        hb.set_title("Edit screenshot")
        hb.set_subtitle(os.path.basename(path) if path else "Not saved yet")
        self.hb = hb
        self.set_titlebar(hb)
        self.undo_btn = self._icon_button("edit-undo-symbolic", "Undo (Ctrl+Z)", self.on_undo)
        self.redo_btn = self._icon_button("edit-redo-symbolic", "Redo (Ctrl+Shift+Z)", self.on_redo)
        hb.pack_start(self.undo_btn)
        hb.pack_start(self.redo_btn)
        save = Gtk.Button(label="Save")
        save.get_style_context().add_class("suggested-action")
        save.set_tooltip_text("Save (Ctrl+S)" + (" — replaces " + os.path.basename(path) if path else ""))
        save.connect("clicked", lambda *_: self.on_save())
        hb.pack_end(save)
        hb.pack_end(self._icon_button("document-save-as-symbolic", "Save as a new file… (Ctrl+Shift+S)",
                                      lambda *_: self.on_save_as()))
        hb.pack_end(self._icon_button("edit-copy-symbolic", "Copy the picture (Ctrl+C)",
                                      lambda *_: self.on_copy()))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(box)
        bar = Gtk.Box(spacing=4)
        bar.get_style_context().add_class("iprps-page")
        box.pack_start(bar, False, False, 0)
        first = None
        self.tool_buttons = {}
        for key, label, icon, tip in TOOLS:
            b = Gtk.RadioButton.new_with_label_from_widget(first, label)
            b.set_mode(False)
            b.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
            b.set_always_show_image(True)
            b.set_tooltip_text(tip)
            b.connect("toggled", self.on_tool, key)
            first = first or b
            self.tool_buttons[key] = b
            bar.pack_start(b, False, False, 0)
        bar.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 6)
        self.color = Gtk.ColorButton()
        self.color.set_rgba(Gdk.RGBA(0.93, 0.20, 0.23, 1))
        self.color.set_tooltip_text("Colour")
        bar.pack_start(self.color, False, False, 0)
        for rgba in ((0.93, 0.20, 0.23), (1.0, 0.78, 0.15), (0.35, 0.85, 0.45), (0.30, 0.65, 1.0), (1, 1, 1)):
            sw_ = Gtk.Button()
            da = Gtk.DrawingArea()
            da.set_size_request(16, 16)
            da.connect("draw", lambda _w, cr, c=rgba: (cr.set_source_rgb(*c), cr.paint()))
            sw_.add(da)
            sw_.set_relief(Gtk.ReliefStyle.NONE)
            sw_.connect("clicked", lambda _b, c=rgba: self.color.set_rgba(Gdk.RGBA(*c, 1)))
            bar.pack_start(sw_, False, False, 0)
        bar.pack_start(Gtk.Label(label="Size"), False, False, 6)
        self.width = Gtk.SpinButton.new_with_range(1, 20, 1)
        self.width.set_value(4)
        bar.pack_start(self.width, False, False, 0)
        self.hint = Gtk.Label(label="", xalign=1)
        self.hint.set_ellipsize(Pango.EllipsizeMode.END)       # long hints mustn't widen the window
        self.hint.set_width_chars(10)
        self.hint.get_style_context().add_class("iprps-hint")
        bar.pack_end(self.hint, True, True, 6)

        self.area = Gtk.DrawingArea()
        self.area.set_hexpand(True)
        self.area.set_vexpand(True)
        self.area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                             | Gdk.EventMask.POINTER_MOTION_MASK)
        self.area.connect("draw", self.on_draw)
        self.area.connect("button-press-event", self.on_press)
        self.area.connect("motion-notify-event", self.on_motion)
        self.area.connect("button-release-event", self.on_release)
        box.pack_start(self.area, True, True, 0)
        self.connect("key-press-event", self.on_key)
        self.connect("delete-event", self.on_close)
        self.on_tool(self.tool_buttons["arrow"], "arrow")
        self._update_buttons()

    def _icon_button(self, icon, tip, cb):
        b = Gtk.Button.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
        b.set_tooltip_text(tip)
        b.connect("clicked", lambda *_: cb())
        return b

    # -- coordinates
    def _to_img(self, x, y):
        return (x - self.ox) / self.scale, (y - self.oy) / self.scale

    def _style(self):
        return {"color": _rgba(self.color.get_rgba()), "width": int(self.width.get_value())}

    def _update_buttons(self):
        self.undo_btn.set_sensitive(bool(self.shapes) or self.crop is not None)
        self.redo_btn.set_sensitive(bool(self.redo))

    # -- tools
    def on_tool(self, btn, key):
        if btn.get_active():
            self.tool = key
            self.hint.set_text(dict((t[0], t[3]) for t in TOOLS)[key])

    def on_press(self, _w, ev):
        if ev.button != 1:
            return True
        x, y = self._to_img(ev.x, ev.y)
        st = self._style()
        if self.tool == "text":
            self.ask_text(ev, x, y, st)
        elif self.tool == "number":
            n = 1 + sum(1 for s in self.shapes if s["kind"] == "number")
            self._add({"kind": "number", "pts": (x, y), "n": n, **st})
        elif self.tool == "pen":
            self.drag = {"kind": "pen", "pts": [(x, y)], **st}
        else:
            self.drag = {"kind": self.tool, "pts": (x, y, x, y), **st}
        self.area.queue_draw()
        return True

    def on_motion(self, _w, ev):
        if not self.drag:
            return True
        x, y = self._to_img(ev.x, ev.y)
        if self.drag["kind"] == "pen":
            self.drag["pts"].append((x, y))
        else:
            x0, y0, _, _ = self.drag["pts"]
            self.drag["pts"] = (x0, y0, x, y)
        self.area.queue_draw()
        return True

    def on_release(self, _w, ev):
        d, self.drag = self.drag, None
        if not d:
            return True
        if d["kind"] == "pen":
            if len(d["pts"]) > 1:
                self._add(d)
        else:
            x, y, w, h = _norm(*d["pts"])
            if d["kind"] == "arrow" and math.hypot(w, h) > 6 or w > 3 and h > 3:
                if d["kind"] == "crop":
                    self.shapes.append({"kind": "_crop", "prev": self.crop})
                    self.crop = (x, y, w, h)
                    self.redo.clear()
                    self.dirty = True
                else:
                    self._add(d)
        self._update_buttons()
        self.area.queue_draw()
        return True

    def _add(self, shape):
        self.shapes.append(shape)
        self.redo.clear()
        self.dirty = True
        self._update_buttons()
        self.area.queue_draw()

    def ask_text(self, ev, x, y, st):
        pop = Gtk.Popover(relative_to=self.area)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(ev.x), int(ev.y), 1, 1
        pop.set_pointing_to(rect)
        box = Gtk.Box(spacing=6)
        box.set_border_width(6)
        entry = Gtk.Entry(placeholder_text="Type, then Enter")
        entry.set_width_chars(28)
        box.pack_start(entry, True, True, 0)
        pop.add(box)

        def done(*_):
            t = entry.get_text().strip()
            if t:
                self._add({"kind": "text", "pts": (x, y), "text": t, **st})
            pop.popdown()
        entry.connect("activate", done)
        pop.show_all()
        pop.popup()
        entry.grab_focus()

    def on_undo(self):
        if not self.shapes:
            return
        s = self.shapes.pop()
        if s["kind"] == "_crop":
            s["next"] = self.crop
            self.crop = s["prev"]
        self.redo.append(s)
        self.dirty = True
        self._update_buttons()
        self.area.queue_draw()

    def on_redo(self):
        if not self.redo:
            return
        s = self.redo.pop()
        if s["kind"] == "_crop":
            self.crop = s.get("next")
        self.shapes.append(s)
        self._update_buttons()
        self.area.queue_draw()

    def visible_shapes(self):
        return [s for s in self.shapes if not s["kind"].startswith("_")]

    def result(self) -> GdkPixbuf.Pixbuf:
        return render(self.base, self.visible_shapes(), self.crop)

    # -- drawing
    def on_draw(self, w, cr):
        aw, ah = w.get_allocated_width(), w.get_allocated_height()
        bw, bh = self.base.get_width(), self.base.get_height()
        self.scale = min(1.0, (aw - 24) / bw, (ah - 24) / bh) if bw and bh else 1.0
        self.ox = (aw - bw * self.scale) / 2
        self.oy = (ah - bh * self.scale) / 2
        cr.set_source_rgb(0.12, 0.13, 0.17)
        cr.paint()
        cr.translate(self.ox, self.oy)
        cr.scale(self.scale, self.scale)
        Gdk.cairo_set_source_pixbuf(cr, self.base, 0, 0)
        cr.paint()
        for s in self.visible_shapes() + ([self.drag] if self.drag and self.drag["kind"] != "crop" else []):
            cr.save()
            draw_shape(cr, s, self.base)
            cr.restore()
        crop = self.crop
        if self.drag and self.drag["kind"] == "crop":
            crop = _norm(*self.drag["pts"])
        if crop:
            x, y, cw, ch = crop
            cr.set_source_rgba(0, 0, 0, 0.6)
            cr.rectangle(0, 0, bw, bh)
            cr.rectangle(x, y, cw, ch)
            cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
            cr.fill()
            cr.set_source_rgb(0.4, 0.75, 1)
            cr.set_line_width(2 / self.scale)
            cr.rectangle(x, y, cw, ch)
            cr.stroke()
        return False

    # -- keys, saving
    def on_key(self, _w, ev):
        ctrl = ev.state & Gdk.ModifierType.CONTROL_MASK
        shift = ev.state & Gdk.ModifierType.SHIFT_MASK
        k = Gdk.keyval_to_lower(ev.keyval)
        if ctrl and k == Gdk.KEY_z:
            self.on_redo() if shift else self.on_undo()
        elif ctrl and k == Gdk.KEY_y:
            self.on_redo()
        elif ctrl and k == Gdk.KEY_s:
            self.on_save_as() if shift else self.on_save()
        elif ctrl and k == Gdk.KEY_c and not isinstance(self.get_focus(), Gtk.Entry):
            self.on_copy()
        else:
            return False
        return True

    def on_copy(self):
        pix = self.result()
        if self.copy_cb:
            self.copy_cb(pix)
        else:
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_image(pix)
        self.hint.set_text("Copied — paste it into another app with Ctrl+V")

    def on_save(self) -> bool:
        if not self.path:
            return self.on_save_as()
        try:
            save_pixbuf(self.result(), self.path)
        except Exception as e:  # GLib.Error
            self._error(f"Couldn't save: {e}")
            return False
        self.dirty = False
        self.hb.set_subtitle(os.path.basename(self.path))
        self.hint.set_text("Saved " + self.path)
        self.on_saved(self.path)
        return True

    def on_save_as(self) -> bool:
        dlg = Gtk.FileChooserDialog(title="Save the screenshot", transient_for=self,
                                    action=Gtk.FileChooserAction.SAVE)
        dlg.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK)
        dlg.set_do_overwrite_confirmation(True)
        folder = os.path.dirname(self.path) if self.path else B.default_folder("PICTURES")
        os.makedirs(folder, exist_ok=True)
        dlg.set_current_folder(folder)
        stem = os.path.splitext(os.path.basename(self.path))[0] + " (edited)" if self.path \
            else f"Screenshot {B.timestamp()}"
        dlg.set_current_name(stem + ".png")
        for name, pat in (("PNG picture", "*.png"), ("JPEG picture", "*.jpg")):
            f = Gtk.FileFilter()
            f.set_name(name)
            f.add_pattern(pat)
            dlg.add_filter(f)
        ok = False
        if dlg.run() == Gtk.ResponseType.OK:
            p = dlg.get_filename()
            if not p.lower().endswith((".png", ".jpg", ".jpeg")):
                p += ".png"
            self.path = p
            ok = self.on_save()
        dlg.destroy()
        return ok

    def _error(self, msg):
        d = Gtk.MessageDialog(transient_for=self, message_type=Gtk.MessageType.ERROR,
                              buttons=Gtk.ButtonsType.CLOSE, text=msg)
        d.run()
        d.destroy()

    def on_close(self, *_):
        if not self.dirty:
            return False
        d = Gtk.MessageDialog(transient_for=self, message_type=Gtk.MessageType.QUESTION,
                              text="Save your changes to the screenshot?")
        d.add_buttons("Don't save", Gtk.ResponseType.NO, "Cancel", Gtk.ResponseType.CANCEL,
                      "Save", Gtk.ResponseType.YES)
        r = d.run()
        d.destroy()
        if r == Gtk.ResponseType.YES:
            return not self.on_save()
        return r != Gtk.ResponseType.NO
