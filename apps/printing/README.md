# IPRPS Printing

Adds printing to any IPRPS OS edition: **IPRPS Printers** (this folder) finds, adds, sets up and tests printers, and the package `iprps-print-system` brings the print system it uses. Optional: **IPRPS → IPRPS Updates → IPRPS apps and optional software → IPRPS Printing → Install**, or `sudo iprps-update install iprps-printing`. Publishing: build guide **12.18**.

## Use it

1. Turn the printer on and connect it to the same network as the computer.
2. **IPRPS → IPRPS Printers → Add Printer.** Choose the printer in the list and **Add**. If it isn't listed, type its IP address (it's in the printer's network settings).
3. **Print Test Page.** Measure a square: it must be exactly 1 inch, so battle maps print at the right scale.
4. Set the usual paper size, two-sided printing and quality. Close and reopen programs that were already open.

Only administrators of the computer (accounts that can use `sudo`) can add or change printers. Everyone can print.

## Printers it knows

Any printer with **AirPrint**, **IPP Everywhere** or **Mopria** works with **Automatic**. Two have a second driver:

| Printer | Automatic | Second driver |
|---|---|---|
| Epson Expression Photo HD XP-15000 | Yes | **Photo driver (Gutenprint):** ink, resolution and photo paper settings, 13 x 19" (Super B). Needs port 9100 or LPD turned on in the printer |
| Xerox WorkCentre 6515 | Yes | **PostScript:** for USB, or if Automatic doesn't work |

With a USB cable, use the second driver.

## In a terminal

```
iprps-printers --find                     look for printers
iprps-printers --add 192.168.1.20         add one by address (--driver photo or --driver postscript for the second driver)
iprps-printers --list                     printers added to this computer
iprps-printers --test Epson_XP-15000      print a test page
iprps-printers --check                    is printing set up right on this computer?
```

## Privacy and safety

- CUPS listens on this computer only, and printers aren't shared with the network. The defaults don't announce this computer either. (Medium and Advanced computers keep the CUPS settings they already have.)
- `cups-browsed`, the service behind the 2024 CUPS vulnerabilities, isn't included. Programs find network printers without it.
- `foomatic-rip` isn't included for the same reason.

## Files

| File | |
|---|---|
| `iprps_printing/backend.py` | everything that talks to CUPS; `KNOWN` lists the printers with a second driver |
| `iprps_printing/app.py` | the window |
| `iprps_printing/__main__.py` | the command line |
| `rootfs/usr/bin/iprps-printers` | the launcher |
| `packages/iprps-printing/` | the app's package |
| `packages/iprps-print-system/` | CUPS, filters, Gutenprint, Avahi, nss-mdns and the CUPS print dialog for GTK, in one package |

Tests: `cd apps/printing && python3 -m unittest discover -s tests -v` (no printer needed).
