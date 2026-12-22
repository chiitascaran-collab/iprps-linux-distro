"""IPRPS Printers from the command line; without options it opens the window.

Copyright (C) 2026 Mythical Legends Publishing, LLC
License: GNU GPL v2 (see LICENSE)
"""

import argparse
import sys

from . import __version__, backend as B


def main():
    p = argparse.ArgumentParser(prog="iprps-printers", description="Find, add, set up and test printers on IPRPS OS.")
    p.add_argument("--version", action="version", version=f"IPRPS Printers {__version__}")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--list", action="store_true", help="printers added to this computer")
    g.add_argument("--find", action="store_true", help="look for printers on the network and on USB")
    g.add_argument("--add", metavar="ADDRESS", help="add the printer at an IP address or network name")
    g.add_argument("--test", metavar="NAME", help="print a test page")
    g.add_argument("--default", metavar="NAME", help="make a printer the default")
    g.add_argument("--remove", metavar="NAME", help="remove a printer")
    g.add_argument("--check", action="store_true", help="check that printing is set up right on this computer")
    p.add_argument("--driver", choices=["auto", "photo", "postscript"], default="auto", help="with --add (default: auto)")
    p.add_argument("--name", default="", help="with --add: what to call the printer")
    p.add_argument("--port", type=int, default=631, help=argparse.SUPPRESS)
    a = p.parse_args()
    try:
        if a.list:
            qs = B.queues()
            for q in qs:
                print(f"{'*' if q.default else ' '} {q.name:32} {q.state:9} {len(q.jobs)} waiting   {q.model}")
            if not qs:
                print("No printers added yet.")
        elif a.find:
            fs = B.find_printers()
            for f in fs:
                print(f"{f.model:44} {f.host or 'USB':32} {f.uri}")
            if not fs:
                print("No printers found. Check that the printer is on and on the same network.")
        elif a.add:
            f = B.probe(a.add, a.port)
            print(f"Found: {f.model}")
            print(f"Added as {B.add_printer(f, a.driver, a.name)}")
        elif a.test:
            print(f"Sent: {B.print_test_page(a.test)}")
        elif a.default:
            B.set_default(a.default)
        elif a.remove:
            B.remove_printer(a.remove)
        elif a.check:
            bad = 0
            for what, ok, fix in B.check():
                print(("OK    " if ok else "FIX   ") + what + (f"\n      -> {fix}" if not ok else ""))
                bad += not ok
            return 1 if bad else 0
        else:
            from .app import run_app
            return run_app()
    except B.PrintError as e:
        print(f"iprps-printers: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
