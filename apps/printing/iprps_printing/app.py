"""IPRPS Printers: the GTK 3 window.

Copyright (C) 2026 Mythical Legends Publishing, LLC
License: GNU GPL v2 (see LICENSE)
"""

from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import __version__, backend as B  # noqa: E402

APP_ID = "space.infiniteplane.Printers"

CSS = b"""
.iprps-title { font-weight: bold; font-size: 115%; }
.iprps-hint { opacity: 0.75; }
.iprps-error { color: #ed333b; }
.iprps-ok { color: #2ec27e; }
"""


def _label(text="", css=None, wrap=False):
    lab = Gtk.Label(label=text, xalign=0.0)
    if wrap:
        lab.set_line_wrap(True)
        lab.set_max_width_chars(56)
    if css:
        lab.get_style_context().add_class(css)
    return lab


def _button(label, icon=None, suggested=False, destructive=False):
    b = Gtk.Button(label=label)
    if icon:
        b.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
        b.set_always_show_image(True)
    if suggested:
        b.get_style_context().add_class("suggested-action")
    if destructive:
        b.get_style_context().add_class("destructive-action")
    return b


def _clear(box):
    for c in box.get_children():
        box.remove(c)


def in_background(work, done):
    """Run work() away from the window; done(result, error) runs back in it."""
    def go():
        try:
            r, e = work(), None
        except B.PrintError as x:
            r, e = None, str(x)
        except Exception as x:                                   # noqa: BLE001 - show it instead of losing it
            r, e = None, f"Something went wrong: {x}"
        GLib.idle_add(lambda: (done(r, e), False)[1])
    threading.Thread(target=go, daemon=True).start()


class AddDialog(Gtk.Dialog):
    """Search the network, or type an address; then choose the driver when there's a choice."""

    def __init__(self, parent, added):
        super().__init__(title="Add a Printer", transient_for=parent, modal=True, use_header_bar=True)
        self.set_default_size(560, 480)
        self.added, self.choice, self.alive = added, None, True
        self.connect("destroy", lambda *_: setattr(self, "alive", False))
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.ok = self.add_button("Add", Gtk.ResponseType.OK)
        self.ok.get_style_context().add_class("suggested-action")
        self.ok.set_sensitive(False)
        self.connect("response", self.on_response)
        box = self.get_content_area()
        box.set_spacing(10)
        box.set_border_width(14)

        top = Gtk.Box(spacing=8)
        self.status = _label("", "iprps-hint", wrap=True)
        self.spin = Gtk.Spinner()
        top.pack_start(self.spin, False, False, 0)
        top.pack_start(self.status, True, True, 0)
        self.again = _button("Search Again", "view-refresh-symbolic")
        self.again.connect("clicked", lambda *_: self.search())
        top.pack_end(self.again, False, False, 0)
        box.pack_start(top, False, False, 0)

        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.list.connect("row-selected", self.on_row)
        sw = Gtk.ScrolledWindow(shadow_type=Gtk.ShadowType.IN, vexpand=True)
        sw.add(self.list)
        box.pack_start(sw, True, True, 0)

        row = Gtk.Box(spacing=8)
        self.addr = Gtk.Entry(placeholder_text="Not listed? Type its IP address, for example 192.168.1.20")
        self.addr.connect("activate", lambda *_: self.on_probe())
        find = _button("Find")
        find.connect("clicked", lambda *_: self.on_probe())
        row.pack_start(self.addr, True, True, 0)
        row.pack_start(find, False, False, 0)
        box.pack_start(row, False, False, 0)

        self.drv = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.pack_start(self.drv, False, False, 0)
        self.driver = "auto"
        self.show_all()
        self.search()

    def say(self, text, css="iprps-hint", busy=False):
        ctx = self.status.get_style_context()
        for c in ("iprps-hint", "iprps-error"):
            ctx.remove_class(c)
        ctx.add_class(css)
        self.status.set_text(text)
        (self.spin.start if busy else self.spin.stop)()

    def search(self):
        _clear(self.list)
        self.again.set_sensitive(False)
        self.say("Looking for printers…", busy=True)

        def done(found, err):
            if not self.alive:
                return
            self.again.set_sensitive(True)
            if err:
                self.say(err, "iprps-error")
                return
            for f in found:
                self.add_row(f)
            self.say("Choose a printer." if found else
                     "No printers found. Check that the printer is on and on the same network, or type its address below.")
        in_background(B.find_printers, done)

    def add_row(self, f, select=False):
        row = Gtk.ListBoxRow()
        row.found = f
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin=8)
        v.pack_start(_label(f.model, "iprps-title"), False, False, 0)
        where = _label("USB cable" if f.usb else f.host, "iprps-hint")
        where.set_ellipsize(Pango.EllipsizeMode.END)
        v.pack_start(where, False, False, 0)
        row.add(v)
        row.show_all()
        self.list.add(row)
        if select:
            self.list.select_row(row)

    def on_probe(self):
        text = self.addr.get_text()
        self.say("Asking the printer what it is…", busy=True)

        def done(f, err):
            if not self.alive:
                return
            if err:
                self.say(err, "iprps-error")
                return
            self.say("Found it. Choose Add.")
            self.add_row(f, select=True)
        in_background(lambda: B.probe(text), done)

    def on_row(self, _list, row):
        self.choice = row.found if row else None
        self.ok.set_sensitive(bool(row))
        _clear(self.drv)
        if not row:
            return
        k = B.known(row.found.model)
        if k:
            self.drv.pack_start(_label(k.note, "iprps-hint", wrap=True), False, False, 0)
        ds, group = B.drivers_for(row.found.model), None
        self.driver = ds[-1].id if row.found.usb or not row.found.uri else "auto"
        if len(ds) > 1:
            for d in ds:
                r = Gtk.RadioButton.new_with_label_from_widget(group, f"{d.label}: {d.detail}")
                r.get_child().set_line_wrap(True)
                r.get_child().set_max_width_chars(62)
                group = group or r
                r.set_active(d.id == self.driver)
                r.connect("toggled", lambda b, i=d.id: b.get_active() and setattr(self, "driver", i))
                self.drv.pack_start(r, False, False, 0)
        self.drv.show_all()

    def on_response(self, _d, resp):
        if resp != Gtk.ResponseType.OK:
            self.destroy()
            return
        self.stop_emission_by_name("response")
        f, drv = self.choice, self.driver
        if not f:
            return
        self.ok.set_sensitive(False)
        self.say(f"Setting up {f.model}…", busy=True)

        def done(name, err):
            if not self.alive:
                return
            if err:
                self.say(err, "iprps-error")
                self.ok.set_sensitive(True)
                return
            self.destroy()
            self.added(name)
        in_background(lambda: B.add_printer(f, drv), done)


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="IPRPS Printers")
        self.set_default_size(820, 540)
        self.set_icon_name("iprps-printing")
        self.current, self.queues, self.filling = None, [], False

        header = Gtk.HeaderBar(show_close_button=True, title="IPRPS Printers")
        header.set_subtitle("Character sheets, handouts and maps")
        self.set_titlebar(header)
        add = _button("Add Printer", "list-add-symbolic", suggested=True)
        add.connect("clicked", lambda *_: AddDialog(self, self.on_added))
        header.pack_start(add)
        about = Gtk.Button.new_from_icon_name("help-about-symbolic", Gtk.IconSize.BUTTON)
        about.set_tooltip_text("About IPRPS Printers")
        about.connect("clicked", self.on_about)
        header.pack_end(about)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(outer)
        self.bar = Gtk.InfoBar(message_type=Gtk.MessageType.INFO, show_close_button=True, no_show_all=True)
        self.bar_label = _label(wrap=True)
        self.bar_label.show()
        self.bar.get_content_area().add(self.bar_label)
        self.bar.connect("response", lambda b, *_: b.hide())
        outer.pack_start(self.bar, False, False, 0)

        self.stack = Gtk.Stack()
        outer.pack_start(self.stack, True, True, 0)

        empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        img = Gtk.Image.new_from_icon_name("printer", Gtk.IconSize.DIALOG)
        img.set_pixel_size(72)
        empty.pack_start(img, False, False, 0)
        empty.pack_start(_label("No printers yet", "iprps-title"), False, False, 0)
        empty.pack_start(_label("Turn your printer on, connect it to your network, then choose Add Printer.", "iprps-hint"), False, False, 0)
        for c in empty.get_children()[1:]:
            c.set_xalign(0.5)
        self.stack.add_named(empty, "empty")

        panes = Gtk.Box()
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE)
        self.list.connect("row-selected", self.on_row)
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        sw.set_size_request(270, -1)
        sw.add(self.list)
        panes.pack_start(sw, False, False, 0)
        panes.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        self.detail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=18)
        dw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        dw.add(self.detail)
        panes.pack_start(dw, True, True, 0)
        self.stack.add_named(panes, "printers")

        self.show_all()
        self.refresh()
        GLib.timeout_add_seconds(5, self._tick)

    # ---- messages
    def say(self, text, error=False):
        self.bar.set_message_type(Gtk.MessageType.ERROR if error else Gtk.MessageType.INFO)
        self.bar_label.set_text(text)
        self.bar.show()

    def do(self, work, message=""):
        """Run something, then say how it went and read the printers again."""
        def done(_r, err):
            if err or message:
                self.say(err or message, bool(err))
            self.refresh()
        in_background(work, done)

    # ---- the list
    def _tick(self):
        self.refresh(quiet=True)
        return True

    def refresh(self, select=None, quiet=False):
        def done(qs, err):
            if err:
                if not quiet:
                    self.say(err, True)
                self.stack.set_visible_child_name("empty")
                self.queues = []
                return
            same = qs == self.queues and select is None and quiet
            self.queues = qs
            if same:
                return
            want = select or (self.current if self.current in [q.name for q in qs] else None)
            self.filling = True
            _clear(self.list)
            pick = None
            for q in qs:
                row = Gtk.ListBoxRow()
                row.queue = q
                v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin=10)
                t = _label(q.title + ("  ★" if q.default else ""), "iprps-title")
                t.set_ellipsize(Pango.EllipsizeMode.END)
                v.pack_start(t, False, False, 0)
                text, css = self.state_of(q)
                v.pack_start(_label(text, css if css == "iprps-error" else "iprps-hint"), False, False, 0)
                row.add(v)
                self.list.add(row)
                if q.name == want or pick is None:
                    pick = row
            self.list.show_all()
            self.stack.set_visible_child_name("printers" if qs else "empty")
            self.filling = False
            if pick:
                self.list.select_row(pick)
                self.show_queue(pick.queue)
        in_background(B.queues, done)

    @staticmethod
    def state_of(q):
        n = f", {len(q.jobs)} waiting" if q.jobs else ""
        return {"idle": ("Ready" + n, "iprps-ok"), "printing": ("Printing" + n, "iprps-ok")}.get(q.state, ("Stopped" + n, "iprps-error"))

    def on_row(self, _l, row):
        if row and not self.filling:
            self.show_queue(row.queue)

    # ---- one printer
    def show_queue(self, q):
        self.current = q.name
        _clear(self.detail)
        self.detail.pack_start(_label(q.title, "iprps-title"), False, False, 0)
        text, css = self.state_of(q)
        self.detail.pack_start(_label(text + (f": {q.message}" if q.message else ""), css, wrap=True), False, False, 0)
        k = B.known(q.model or q.name)
        if k:
            self.detail.pack_start(_label(k.note, "iprps-hint", wrap=True), False, False, 0)

        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3, column_spacing=6, row_spacing=6)

        def act(label, icon, fn, **kw):
            b = _button(label, icon, **kw)
            b.connect("clicked", lambda *_: fn())
            flow.add(b)
        act("Print Test Page", "document-print-symbolic",
            lambda: self.do(lambda: B.print_test_page(q.name), "Test page sent. Measure a square on it: it must be 1 inch."))
        if not q.default:
            act("Make Default", "starred-symbolic", lambda: self.do(lambda: B.set_default(q.name)))
        if q.state == "stopped":
            act("Resume", "media-playback-start-symbolic", lambda: self.do(lambda: B.resume(q.name)), suggested=True)
        if q.jobs:
            act("Cancel All Jobs", "process-stop-symbolic", lambda: self.do(lambda: B.cancel_jobs(q.name), "Jobs cancelled."))
        act("Remove", "user-trash-symbolic", lambda: self.on_remove(q), destructive=True)
        self.detail.pack_start(flow, False, False, 4)

        grid = Gtk.Grid(column_spacing=12, row_spacing=8)
        self.detail.pack_start(_label("Usual settings", "iprps-title"), False, False, 0)
        self.detail.pack_start(_label("Each program can still choose others when you print.", "iprps-hint"), False, False, 0)
        self.detail.pack_start(grid, False, False, 0)
        self.detail.show_all()

        def done(opts, err):
            if self.current != q.name:
                return
            for i, o in enumerate(opts or []):
                grid.attach(_label(o.title), 0, i, 1, 1)
                cb = Gtk.ComboBoxText(hexpand=True)
                cb.get_cells()[0].set_property("ellipsize", Pango.EllipsizeMode.END)
                for c in o.choices:
                    cb.append(c, B.nice(c, o.key))
                cb.set_active_id(o.value)
                # A long list (paper sizes) mustn't change when someone scrolls past it
                cb.connect("scroll-event", lambda w, _e: w.stop_emission_by_name("scroll-event"))
                cb.connect("changed", lambda w, key=o.key: self.do(lambda v=w.get_active_id(): B.set_option(q.name, key, v)))
                grid.attach(cb, 1, i, 1, 1)
            if err:
                grid.attach(_label(err, "iprps-error", wrap=True), 0, 0, 2, 1)
            grid.show_all()
        in_background(lambda: B.options(q.name), done)

    def on_added(self, name):
        self.say(f"{name.replace('_', ' ')} is ready. Choose Print Test Page to try it.")
        self.refresh(select=name)

    def on_remove(self, q):
        d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                              buttons=Gtk.ButtonsType.CANCEL, text=f"Remove {q.title}?")
        d.format_secondary_text("Documents waiting to print on it are cancelled. You can add the printer again at any time.")
        d.add_button("Remove", Gtk.ResponseType.OK).get_style_context().add_class("destructive-action")
        ok = d.run() == Gtk.ResponseType.OK
        d.destroy()
        if ok:
            self.do(lambda: B.remove_printer(q.name), f"{q.title} was removed.")

    def on_about(self, *_):
        a = Gtk.AboutDialog(transient_for=self, modal=True, program_name="IPRPS Printers", version=__version__,
                            comments="Find, add, set up and test printers. Printing by CUPS; photo drivers by Gutenprint.",
                            copyright="© 2026 Mythical Legends Publishing, LLC", license_type=Gtk.License.GPL_2_0_ONLY,
                            website="https://infiniteplane.space")
        a.set_logo_icon_name("iprps-printing")
        a.run()
        a.destroy()


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_activate(self):
        w = self.get_active_window()
        if not w:
            p = Gtk.CssProvider()
            p.load_from_data(CSS)
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            w = Window(self)
        w.present()


def run_app():
    GLib.set_prgname("iprps-printing")          # matches StartupWMClass in the menu entry
    return App().run([])
