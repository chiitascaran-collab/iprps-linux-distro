"""Tests of IPRPS Printers' engine. No printer and no running CUPS needed.

    python3 -m unittest discover -s tests -v
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from iprps_printing import backend as B  # noqa: E402

TWO = "\n".join([
    "ipps://EPSONA1B2C3.local.:631/ipp/print\tEPSONA1B2C3.local.\tEPSON XP-15000 Series\tEPSON XP-15000 Series",
    "ipp://EPSONA1B2C3.local.:631/ipp/print\tEPSONA1B2C3.local.\tEPSON XP-15000 Series\tEPSON XP-15000 Series",
    "ipp://XRX9C934E.local:631/ipp/print\tXRX9C934E.local\tXerox WorkCentre 6515DNI\tXerox WorkCentre 6515 (9c:93)",
    "rubbish line"])
LPSTAT = """printer Epson_XP-15000 is idle.  enabled since Tue 22 Dec 2026 06:55:12 AM PST
\tForm mounted:
\tDescription: EPSON XP-15000 Series
\tAlerts: none
\tLocation:
\tConnection: direct
printer Xerox disabled since Tue 22 Dec 2026 06:55:12 AM PST -
\tOut of paper
\tDescription: Xerox WorkCentre 6515DNI
printer Busy now printing Busy-7.  enabled since Tue 22 Dec 2026
\tDescription: Busy
"""


def done(out="", rc=0, err=""):
    return subprocess.CompletedProcess([], rc, out, err)


class Finding(unittest.TestCase):
    def test_network_list(self):
        fs = B.parse_ippfind(TWO)
        self.assertEqual([f.model for f in fs], ["EPSON XP-15000 Series", "Xerox WorkCentre 6515DNI"])
        self.assertEqual(fs[0].uri, "ipp://EPSONA1B2C3.local:631/ipp/print")     # one entry, plain name
        self.assertFalse(fs[0].usb)

    def test_usb_list(self):
        out = ("Device: uri = usb://EPSON/XP-15000%20Series?serial=1\n        class = direct\n        info = EPSON XP\n"
               "        make-and-model = EPSON XP-15000 Series\nDevice: uri = socket\n        class = network\n")
        fs = B.parse_lpinfo(out)
        self.assertEqual(len(fs), 1)
        self.assertTrue(fs[0].usb)
        self.assertEqual(B.known(fs[0].model).name, "Epson_XP-15000")

    def test_addresses(self):
        for t, want in [("192.168.1.20", "192.168.1.20"), (" http://192.168.1.20/index.html ", "192.168.1.20"),
                        ("printer.local:631", "printer.local"), ("192.168.1.20/ipp/print", "192.168.1.20")]:
            self.assertEqual(B.clean_address(t), want)
        for t in ("", "a b", "x;rm -rf", "-oProxy", "$(id)"):
            with self.assertRaises(B.PrintError):
                B.clean_address(t)


class Models(unittest.TestCase):
    def test_the_two_printers(self):
        for m in ("EPSON XP-15000 Series", "Epson Expression Photo HD XP15000"):
            self.assertEqual([d.id for d in B.drivers_for(m)], ["auto", "photo"])
        for m in ("Xerox WorkCentre 6515DNI", "Xerox WC 6515"):
            self.assertEqual([d.id for d in B.drivers_for(m)], ["auto", "postscript"])
        self.assertEqual([d.id for d in B.drivers_for("HP LaserJet 400")], ["auto"])

    def test_names(self):
        self.assertEqual(B.queue_name("EPSON XP-15000 Series", ["Epson_XP-15000"]), "Epson_XP-15000_2")
        self.assertEqual(B.queue_name("HP LaserJet 400 (color)"), "HP_LaserJet_400_color")
        self.assertEqual(B.queue_name("プリンター"), "Printer")


class Adding(unittest.TestCase):
    def add(self, f, driver, ports=()):
        calls, names = [], []

        def cups(cmd, timeout=0):
            calls.append(cmd)
            if "-p" in cmd:
                names.append(B.Queue(cmd[cmd.index("-p") + 1]))
        with mock.patch.object(B, "cups", cups), mock.patch.object(B, "queues", lambda: list(names)), \
                mock.patch.object(B, "port_open", lambda h, p, timeout=0: p in ports):
            B.add_printer(f, driver)
        return calls

    def test_automatic_first_printer_is_default(self):
        c = self.add(B.Found("EPSON XP-15000 Series", "ipp://e.local:631/ipp/print", "e.local"), "auto")
        self.assertIn("everywhere", c[0])
        self.assertIn("printer-is-shared=false", c[0])
        self.assertEqual(c[1], ["lpadmin", "-d", "Epson_XP-15000"])

    def test_photo_driver_routes(self):
        f = B.Found("EPSON XP-15000 Series", "ipp://e.local:631/ipp/print", "e.local")
        self.assertIn("socket://e.local:9100", self.add(f, "photo", {9100, 515})[0])
        self.assertIn("lpd://e.local/PASSTHRU", self.add(f, "photo", {515})[0])
        with self.assertRaises(B.PrintError):
            self.add(f, "photo")

    def test_postscript_can_print_two_sided(self):
        c = self.add(B.Found("Xerox WorkCentre 6515DN", "usb://Xerox/WC"), "postscript")
        self.assertIn("Option1=True", c[0])
        self.assertIn("usb://Xerox/WC", c[0])

    def test_refusals(self):
        with self.assertRaises(B.PrintError):
            self.add(B.Found("Xerox WorkCentre 6515DN", "ipp://x/ipp/print", "x"), "photo")
        with self.assertRaises(B.PrintError):
            self.add(B.Found("HP", "usb://HP/x"), "auto")


class Reading(unittest.TestCase):
    def test_queues(self):
        qs = B.parse_queues(LPSTAT, "device for Xerox: ipp://x.local:631/ipp/print\n", "system default destination: Xerox\n",
                            "Xerox-12  james  1024  Tue\nEpson_XP-15000-3  james 1 Tue\n")
        by = {q.name: q for q in qs}
        self.assertEqual(qs[0].name, "Xerox")                                   # the default comes first
        self.assertEqual((by["Xerox"].state, by["Xerox"].message), ("stopped", "Out of paper"))
        self.assertEqual(by["Epson_XP-15000"].jobs, ["Epson_XP-15000-3"])
        self.assertEqual(by["Epson_XP-15000"].message, "")
        self.assertEqual(by["Busy"].state, "printing")

    def test_options(self):
        o = B.parse_options("PageSize/Media Size: *Letter SuperB Custom.WIDTHxHEIGHT\nDuplex/2-Sided: *None DuplexNoTumble\n"
                            "StpCDInner/x: 1 2\nInputSlot/Source: *Main\n")
        self.assertEqual([(x.key, x.value, len(x.choices)) for x in o], [("PageSize", "Letter", 2), ("Duplex", "None", 2)])

    def test_plain_words(self):
        self.assertEqual(B.nice("SuperB", "PageSize"), 'Super B (13 x 19")')
        self.assertEqual(B.nice("w288h432", "PageSize"), '4 x 6"')
        self.assertEqual(B.nice("4x6.Borderless", "PageSize"), '4 x 6", borderless')
        self.assertEqual(B.nice("PhotographicGlossy", "MediaType"), "Photographic Glossy")
        self.assertIn("lpadmin", B.explain("lpadmin: Forbidden"))
        self.assertIn("didn't answer", B.explain("lpadmin: Unable to create PPD: x"))

    def test_no_password_prompt(self):
        with mock.patch("subprocess.run", return_value=done()) as r:
            B.run(["lpadmin"])
        self.assertTrue(r.call_args.kwargs["start_new_session"])                # no terminal to ask in
        self.assertEqual(r.call_args.kwargs["stdin"], subprocess.DEVNULL)


class TestPage(unittest.TestCase):
    def test_sizes(self):
        try:
            import cairo  # noqa: F401
        except ImportError:
            self.skipTest("no PyCairo here")
        for size in ("Letter", "SuperB", "4x6.Borderless", "A4", "w288h432", "Env10", "3.5x5"):
            with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
                B.test_page(f.name, "EPSON XP-15000 Series", size)
                with open(f.name, "rb") as g:
                    data = g.read()
                self.assertTrue(data.startswith(b"%PDF"))
                box = re.search(rb"/MediaBox\s*\[\s*([\d. ]+)\]", data)
                if box:
                    self.assertEqual([round(float(x)) for x in box.group(1).split()][2:], [round(x) for x in B.page_points(size)])


if __name__ == "__main__":
    unittest.main()
