"""IPRPS Printers: everything that talks to CUPS. No window code here, so it can be tested on its own.

Copyright (C) 2026 Mythical Legends Publishing, LLC
License: GNU GPL v2 (see LICENSE)
"""

from __future__ import annotations

import glob
import grp
import os
import pwd
import re
import socket
import subprocess
import tempfile
import time
import urllib.parse
from dataclasses import dataclass, field

os.environ["PATH"] = os.environ.get("PATH", "/usr/bin:/bin") + ":/usr/sbin:/sbin"   # lpadmin, lpinfo, cupsenable


class PrintError(Exception):
    """Something to tell the person, in plain words."""


# ---------------------------------------------------------------- printers we know something about
@dataclass(frozen=True)
class Driver:
    id: str          # auto, photo, postscript
    label: str
    detail: str


AUTO = Driver("auto", "Automatic (recommended)", "Asks the printer what it can do. No driver to install.")
PHOTO = Driver("photo", "Photo driver (Gutenprint)",
               "More control over ink, resolution and photo paper. Slower, and colors can differ from Automatic.")
POSTSCRIPT = Driver("postscript", "PostScript",
                    "For when Automatic doesn't work, or the printer is connected by USB.")


@dataclass(frozen=True)
class Known:
    pattern: str
    name: str        # queue name
    extra: Driver
    ppd: str         # what lpadmin -m gets for the extra driver
    note: str
    set: tuple = ()  # settings the extra driver needs


KNOWN = [
    Known(r"XP-?15000", "Epson_XP-15000", PHOTO, "gutenprint.5.3://escp2-xp15000/expert",
          "Wide-format photo printer: paper up to 13 x 19 inches, good for maps and posters. "
          "Choose the paper size before printing a map."),
    Known(r"(WorkCentre|WC)\s*6515|\b6515\b", "Xerox_WorkCentre_6515", POSTSCRIPT, "drv:///sample.drv/generic.ppd",
          "Color laser printer, up to Legal size paper: good for character sheets, rules and handouts.",
          ("Option1=True",)),        # the generic PostScript driver's "Duplexer installed": allows two-sided
]


def known(model: str) -> Known | None:
    for k in KNOWN:
        if re.search(k.pattern, model or "", re.I):
            return k
    return None


def drivers_for(model: str) -> list[Driver]:
    k = known(model)
    return [AUTO, k.extra] if k else [AUTO]


# ---------------------------------------------------------------- running commands
def run(cmd, timeout=30):
    """Run a command. It gets no terminal, so CUPS can't stop to ask for a password nobody sees."""
    env = dict(os.environ, LC_ALL="C.UTF-8", LANG="C.UTF-8")
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout, env=env,
                              stdin=subprocess.DEVNULL, start_new_session=True)
    except FileNotFoundError:
        raise PrintError(f"{cmd[0]} is missing. Remove and install IPRPS Printing again in IPRPS Updates.") from None
    except subprocess.TimeoutExpired:
        raise PrintError("The printer or the print system took too long to answer.") from None


def explain(text: str) -> str:
    """Turn CUPS's words into something a person can act on."""
    t = text.strip()
    if re.search(r"Forbidden|Unauthorized|not authorized|Password for", t, re.I):
        return ("This account isn't allowed to change printers. Ask someone with an administrator account, or run: "
                "sudo usermod -aG lpadmin " + pwd.getpwuid(os.getuid()).pw_name)
    if re.search(r"Unable to connect to|Bad file descriptor|scheduler is not running|Connection refused.*cups", t, re.I):
        return "The print system isn't running. Restart the computer, or run: sudo systemctl restart cups"
    if re.search(r"Unable to create PPD|Printer .*not support|Unable to query printer|IPP Everywhere", t, re.I):
        return ("The printer didn't answer the automatic setup. Check that it's on and awake, "
                "then try again or choose the other driver. (" + t.splitlines()[-1] + ")")
    return t.splitlines()[-1] if t else "The print system gave no reason."


def cups(cmd, timeout=30):
    r = run(cmd, timeout)
    if r.returncode:
        raise PrintError(explain(r.stderr or r.stdout))
    return r.stdout


# ---------------------------------------------------------------- finding printers
@dataclass
class Found:
    model: str
    uri: str
    host: str = ""       # empty for USB
    where: str = ""

    @property
    def usb(self):
        return not self.host


def _tidy(model: str) -> str:
    m = re.sub(r"\s+", " ", model or "").strip()
    m = re.sub(r"^(\w+) \1\b", r"\1", m, flags=re.I)                     # "EPSON EPSON XP-15000"
    return m


def parse_ippfind(out: str) -> list[Found]:
    """Lines of URI, host name, model and service name, separated by tabs. ipp:// wins over ipps:// for one printer."""
    by: dict[tuple, Found] = {}
    for line in out.splitlines():
        p = line.split("\t")
        if len(p) < 4 or not p[0].startswith(("ipp://", "ipps://")):
            continue
        uri, host, ty, name = p[0], p[1].rstrip("."), p[2], p[3]
        f = Found(_tidy(ty) or name, uri.replace(".local.:", ".local:").replace(".local./", ".local/"), host, name)
        key = (host.lower(), name)
        if key not in by or uri.startswith("ipp://"):
            by[key] = f
    return sorted(by.values(), key=lambda f: f.model.lower())


def parse_lpinfo(out: str) -> list[Found]:
    """USB printers from "lpinfo -l -v"."""
    found, cur = [], {}
    for line in out.splitlines() + ["Device: "]:
        m = re.match(r"(?:Device:)?\s*([\w-]+) = (.*)", line)
        if line.startswith("Device:"):
            if cur.get("uri", "").startswith("usb://"):
                found.append(Found(_tidy(cur.get("make-and-model", "")) or "USB printer", cur["uri"], "", "USB cable"))
            cur = {}
        if m:
            cur[m.group(1)] = m.group(2).strip()
    return found


def find_printers(seconds=5) -> list[Found]:
    out = run(["ippfind", "_ipp._tcp", "_ipps._tcp", "-T", str(seconds), "-x", "printf", r"%s\t%s\t%s\t%s\n",
               "{service_uri}", "{service_hostname}", "{txt_ty}", "{service_name}", ";"], seconds + 20).stdout
    net = parse_ippfind(out)
    usb = run(["lpinfo", "--include-schemes", "usb", "-l", "-v"], 30)     # needs a printer administrator
    return net + (parse_lpinfo(usb.stdout) if usb.returncode == 0 else [])


def clean_address(text: str) -> str:
    """An IP address or name from what someone typed or pasted (http://192.168.1.20/ is fine)."""
    t = text.strip()
    if "://" in t:
        t = urllib.parse.urlparse(t).hostname or ""
    t = t.strip("/").split("/")[0]
    if t.count(":") == 1:
        t = t.split(":")[0]
    if not t or not re.fullmatch(r"[A-Za-z0-9._:-]+", t) or t.startswith("-"):
        raise PrintError("Type the printer's IP address (for example 192.168.1.20) or its network name.")
    return t


def _url_host(host):
    return f"[{host}]" if ":" in host else host


def port_open(host, port, timeout=3.0):
    try:
        with socket.create_connection((host, port), timeout):
            return True
    except OSError:
        return False


def probe(address: str, port=631) -> Found:
    """Ask the printer at an address what it is."""
    host = clean_address(address)
    try:
        socket.getaddrinfo(host, None)
    except OSError:
        raise PrintError(f"There's nothing called {host} on the network. Check the address on the printer's screen.") from None
    test = "/usr/share/cups/ipptool/get-printer-attributes.test"
    for scheme in ("ipp", "ipps"):
        for path in ("/ipp/print", "/"):
            uri = f"{scheme}://{_url_host(host)}:{port}{path}"
            r = run(["ipptool", "-T", "5", "-tv", uri, test], 25)
            m = re.search(r"printer-make-and-model \([^)]*\) = (.+)", r.stdout)
            if m:
                return Found(_tidy(m.group(1)), uri, host, host)
        if not port_open(host, port):
            break
    if port_open(host, 9100) or port_open(host, 515):
        return Found("Network printer", "", host, host)      # on, but no IPP: the extra driver can still work
    raise PrintError(f"{host} didn't answer like a printer. Check that the printer is on, awake and on the same "
                     "network, and that IPP (or AirPrint) is turned on in its settings.")


# ---------------------------------------------------------------- installed printers
@dataclass
class Queue:
    name: str
    state: str = "idle"           # idle, printing, stopped
    message: str = ""
    model: str = ""
    uri: str = ""
    default: bool = False
    jobs: list = field(default_factory=list)

    @property
    def title(self):
        return self.name.replace("_", " ")


def running() -> bool:
    return "is running" in run(["lpstat", "-r"]).stdout


def parse_queues(p: str, v: str, d: str, o: str) -> list[Queue]:
    qs: dict[str, Queue] = {}
    cur = None
    for line in p.splitlines():
        m = re.match(r"printer (\S+) (.*)", line)
        if m:
            cur = qs[m.group(1)] = Queue(m.group(1))
            rest = m.group(2)
            cur.state = "stopped" if "disabled" in rest else "printing" if "now printing" in rest else "idle"
        elif cur and line.strip():
            t = line.strip()
            if t.startswith("Description:"):
                cur.model = t.split(":", 1)[1].strip()
            elif not re.match(r"(Form mounted|Content types|Printer types|Alerts|Location|Connection|Interface|On fault|"
                              r"After fault|Users allowed|Forms allowed|Banner required|Charset sets|Default pitch|"
                              r"Default page size|Default port settings|\(all\)|\(none\))", t) and not cur.message:
                cur.message = "" if t.rstrip(".").lower() == "idle" else t
    for line in v.splitlines():
        m = re.match(r"device for ([^:]+): (.*)", line)
        if m and m.group(1) in qs:
            qs[m.group(1)].uri = m.group(2)
    m = re.search(r"system default destination: (\S+)", d)
    if m and m.group(1) in qs:
        qs[m.group(1)].default = True
    for line in o.splitlines():
        job = line.split()[0] if line.split() else ""
        name = job.rpartition("-")[0]
        if name in qs:
            qs[name].jobs.append(job)
    return sorted(qs.values(), key=lambda q: (not q.default, q.name.lower()))


def queues() -> list[Queue]:
    """Printers added to this computer. ("lpstat -e" would also list ones that are only on the network.)"""
    if not running():
        raise PrintError("The print system isn't running. Restart the computer, or run: sudo systemctl restart cups")
    get = lambda *a: run(["lpstat", *a]).stdout                              # noqa: E731
    return parse_queues(get("-l", "-p"), get("-v"), get("-d"), get("-o"))


def queue_name(model: str, taken=()) -> str:
    k = known(model)
    base = k.name if k else re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9.-]+", "_", model)).strip("_-.")[:60] or "Printer"
    name, n = base, 2
    while name in taken:
        name, n = f"{base}_{n}", n + 1
    return name


def raw_uri(f: Found) -> str:
    """Where the extra drivers send their own printer language."""
    if f.usb:
        return f.uri
    if port_open(f.host, 9100):
        return f"socket://{_url_host(f.host)}:9100"
    if port_open(f.host, 515):
        return f"lpd://{_url_host(f.host)}/PASSTHRU"
    raise PrintError(f"{f.host} doesn't take jobs from this driver (ports 9100 and 515 are closed). Choose Automatic, "
                     "or turn on Port 9100 or LPD in the printer's network settings.")


def add_printer(f: Found, driver="auto", name="") -> str:
    """Add it and return its name. The first printer added becomes the default."""
    have = [q.name for q in queues()]
    if name and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}", name):
        raise PrintError("Use only letters, digits, - and _ in the printer's name.")
    name = name or queue_name(f.model, have)
    if driver == "auto":
        if f.usb:
            raise PrintError("Automatic needs a network connection to this printer. Connect it to Wi-Fi or Ethernet"
                             + (", or choose the other driver." if known(f.model) else "."))
        if not f.uri:
            raise PrintError("This printer doesn't offer automatic setup (IPP). Turn on IPP or AirPrint in its settings"
                             + (", or choose the other driver." if known(f.model) else "."))
        uri, ppd, extra = f.uri, "everywhere", ()
    else:
        k = known(f.model)
        if not k or k.extra.id != driver:
            raise PrintError("That driver isn't for this printer.")
        uri, ppd, extra = raw_uri(f), k.ppd, k.set
    # retry-job: a printer that was off or out of paper carries on by itself, instead of stopping until someone resumes it
    cups(["lpadmin", "-p", name, "-E", "-v", uri, "-m", ppd, "-D", f.model, "-o", "printer-is-shared=false",
          "-o", "printer-error-policy=retry-job", *(x for o in extra for x in ("-o", o))], 90)
    if name not in [q.name for q in queues()]:
        raise PrintError("The printer wasn't added. Check that it's on and awake, then try again.")
    if not have:
        cups(["lpadmin", "-d", name])
    return name


def set_default(name): cups(["lpadmin", "-d", name])
def remove_printer(name): cups(["lpadmin", "-x", name])


def cancel_jobs(name): cups(["cancel", "-a", name])


def resume(name):
    cups(["cupsenable", name])
    cups(["cupsaccept", name])


# ---------------------------------------------------------------- settings
WANTED = ["PageSize", "MediaType", "InputSlot", "Duplex", "ColorModel", "cupsPrintQuality", "StpQuality", "Resolution"]
TITLES = {"PageSize": "Paper size", "MediaType": "Paper type", "InputSlot": "Paper tray", "Duplex": "Two-sided",
          "ColorModel": "Color", "cupsPrintQuality": "Quality", "StpQuality": "Quality", "Resolution": "Resolution"}


@dataclass
class Option:
    key: str
    title: str
    choices: list
    value: str


def parse_options(out: str) -> list[Option]:
    by = {}
    for line in out.splitlines():
        m = re.match(r"([^/:\s]+)(?:/([^:]*))?:\s*(.*)", line)
        if not m or m.group(1) not in WANTED:
            continue
        ch = [c for c in m.group(3).split() if not c.lstrip("*").startswith("Custom.")]
        cur = next((c[1:] for c in ch if c.startswith("*")), "")
        ch = [c.lstrip("*") for c in ch]
        if len(ch) > 1:
            by[m.group(1)] = Option(m.group(1), TITLES[m.group(1)], ch, cur)
    return [by[k] for k in WANTED if k in by]


NICE = {"None": "One side", "DuplexNoTumble": "Both sides (flip on long edge)", "DuplexTumble": "Both sides (flip on short edge)",
        "Off": "One side", "RGB": "Color", "Gray": "Black and white", "CMYK": "Color (CMYK)", "Letter": 'Letter (8.5 x 11")',
        "Legal": 'Legal (8.5 x 14")', "Tabloid": 'Tabloid (11 x 17")', "SuperB": 'Super B (13 x 19")', "13x19": '13 x 19"',
        "A4": "A4", "A3": "A3", "Auto": "Automatic"}


def nice(value: str, key="") -> str:
    if key == "cupsPrintQuality":
        return {"Draft": "Draft", "Normal": "Normal", "High": "Best", "3": "Draft", "4": "Normal", "5": "Best"}.get(value, value)
    base, _, edge = value.partition(".")
    if edge.lower().startswith(("borderless", "fullbleed")):
        return nice(base, key) + ", borderless"
    if value in NICE and not (key != "Duplex" and value in ("None", "Off")):
        return NICE[value]
    m = re.fullmatch(r"w(\d+)h(\d+)J?", value)                                # Gutenprint: points, w288h432 = 4 x 6"
    if m:
        return " x ".join(f"{int(n) / 72:.3g}" for n in m.groups()) + '"'
    m = re.fullmatch(r"c?(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(in|mm)?", value)
    if m:
        return f"{m.group(1)} x {m.group(2)}" + (" mm" if m.group(3) == "mm" else '"' if key == "PageSize" else "")
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", value)


def options(name) -> list[Option]:
    return parse_options(cups(["lpoptions", "-p", name, "-l"]))


def set_option(name, key, value):
    if key not in WANTED:
        raise PrintError("That setting can't be changed here.")
    cups(["lpadmin", "-p", name, "-o", f"{key}={value}"])


# ---------------------------------------------------------------- test page
SIZES = {"Letter": (612, 792), "Legal": (612, 1008), "Tabloid": (792, 1224), "A4": (595, 842), "A3": (842, 1191),
         "SuperB": (936, 1368), "13x19": (936, 1368), "4x6": (288, 432), "5x7": (360, 504), "A5": (420, 595)}


def page_points(size: str):
    base = size.partition(".")[0]
    if base in SIZES:
        return SIZES[base]
    m = re.fullmatch(r"w(\d+)h(\d+)J?", base)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.fullmatch(r"(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(in|mm)?", base)
    if m:
        k = 72 / 25.4 if m.group(3) == "mm" else 72
        w, h = float(m.group(1)) * k, float(m.group(2)) * k
        if 144 <= w <= 2000 and 144 <= h <= 4000:
            return w, h
    return SIZES["Letter"]


def test_page(path, title, size="Letter"):
    import cairo
    w, h = page_points(size)
    s = cairo.PDFSurface(path, w, h)
    c = cairo.Context(s)
    small = w < 500
    x0, y = 36, 36 + (22 if small else 30)

    def text(t, px, bold=False, gap=1.45):
        nonlocal y
        c.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        c.set_font_size(px)
        while c.text_extents(t).width > w - 72 and px > 5:
            px -= 0.5
            c.set_font_size(px)
        c.set_source_rgb(0, 0, 0)
        c.move_to(x0, y)
        c.show_text(t)
        y += px * gap

    c.set_line_width(0.75)
    c.rectangle(18, 18, w - 36, h - 36)
    c.stroke()
    text("IPRPS OS printer test", 13 if small else 22, True)
    text(title, 8 if small else 11)
    text(f"Paper: {nice(size, 'PageSize')}   Printed {time.strftime('%Y-%m-%d %H:%M')}", 7 if small else 10)
    # Colors: solid and fading to white
    colors = [("Cyan", 0, 1, 1), ("Magenta", 1, 0, 1), ("Yellow", 1, 1, 0), ("Black", 0, 0, 0),
              ("Red", 1, 0, 0), ("Green", 0, .6, 0), ("Blue", 0, 0, 1)]
    bar, left = (11 if small else 18), x0 + (44 if small else 62)
    y += 2
    for n, r, g, b in colors:
        grad = cairo.LinearGradient(left, 0, w - 36, 0)
        grad.add_color_stop_rgb(0, r, g, b)
        grad.add_color_stop_rgb(0.35, r, g, b)
        grad.add_color_stop_rgb(1, 1, 1, 1)
        c.rectangle(left, y, w - 36 - left, bar - 2)
        c.set_source(grad)
        c.fill()
        c.set_source_rgb(0, 0, 0)
        c.set_font_size(6.5 if small else 9)
        c.move_to(x0, y + bar - 5)
        c.show_text(n)
        y += bar
    y += 20 if small else 30
    text("Map scale check: each square must measure exactly 1 inch (25.4 mm).", 7 if small else 10, True)
    cols = int((w - 72) // 72)
    rows = max(1, min(3, int((h - y - 90) // 72)))
    for i in range(cols + 1):
        c.move_to(x0 + i * 72, y)
        c.line_to(x0 + i * 72, y + rows * 72)
    for i in range(rows + 1):
        c.move_to(x0, y + i * 72)
        c.line_to(x0 + cols * 72, y + i * 72)
    c.stroke()
    y += rows * 72 + 22
    text("If the squares are smaller, turn off “fit to page” in the program you print from.", 7 if small else 10)
    if h - y > 60:
        for px in (6, 8, 10, 12):
            if h - y > 40:
                text(f"{px} point: STR 14  DEX 12  Armor Rating 3  Development Points 25", px)
    c.show_page()
    s.finish()


def print_test_page(name) -> str:
    q = next((x for x in queues() if x.name == name), None)
    if not q:
        raise PrintError(f"There's no printer called {name}.")
    size = next((o.value for o in options(name) if o.key == "PageSize"), "Letter") or "Letter"
    fd, path = tempfile.mkstemp(suffix=".pdf", prefix="iprps-test-")
    os.close(fd)
    try:
        test_page(path, q.model or q.title, size)
        # lp copies the file into its queue before it returns, so it can be deleted here
        out = cups(["lp", "-d", name, "-t", "IPRPS test page", "-o", "print-scaling=none", path], 60)
    finally:
        os.unlink(path)
    m = re.search(r"request id is (\S+)", out)
    return m.group(1) if m else ""


# ---------------------------------------------------------------- check the installation
def check() -> list[tuple[str, bool, str]]:
    """(what, is it fine, what to do) for each part of printing on this computer."""
    out = []

    def add(what, ok, fix=""):
        out.append((what, bool(ok), "" if ok else fix))

    try:
        add("Print system (CUPS) is running", running(), "sudo systemctl restart cups")
    except PrintError as e:
        add("Print system (CUPS) is installed", False, str(e))
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(2)
            s.connect("/run/avahi-daemon/socket")
        found = True
    except OSError:
        found = False
    add("Printer discovery (Avahi) is running", found, "sudo systemctl restart avahi-daemon")
    try:
        hosts = next((l for l in open("/etc/nsswitch.conf") if l.startswith("hosts:")), "")
    except OSError:
        hosts = ""
    add("Printer names (.local) can be looked up", "mdns" in hosts, "remove and install IPRPS Printing again in IPRPS Updates")
    # A library an edition doesn't have shows up here
    missing = {}
    for f in glob.glob("/usr/lib/cups/filter/*") + glob.glob("/usr/lib/cups/backend/*") + \
            glob.glob("/usr/lib/cups/driver/*") + ["/usr/sbin/cupsd", "/usr/sbin/avahi-daemon",
                                                   "/usr/lib/gtk-3.0/3.0.0/printbackends/libprintbackend-cups.so"]:
        if not os.path.exists(f):
            missing.setdefault("(not installed)", []).append(f)
            continue
        if not os.access(f, os.R_OK):
            continue
        for lib in re.findall(r"(\S+) => not found", run(["ldd", f]).stdout):
            missing.setdefault(lib, []).append(os.path.basename(f))
    add("Every library is here", not missing,
        "; ".join(f"{k}: needed by {', '.join(sorted(v)[:4])}" for k, v in sorted(missing.items())))
    me = pwd.getpwuid(os.getuid())
    try:
        admin = os.getuid() == 0 or grp.getgrnam("lpadmin").gr_gid in os.getgrouplist(me.pw_name, me.pw_gid)
    except KeyError:
        admin = False
    add("This account may change printers", admin, f"sudo usermod -aG lpadmin {me.pw_name}")
    return out
