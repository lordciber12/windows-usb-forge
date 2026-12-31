"""Write labelled placeholder SVGs for wizard pages that have no screenshot.

Usage: python tools/make_mockups.py [--all]

For each page in PAGES, if docs/screenshots/<file>.png is missing, write
docs/mockups/<file>.svg. These are hand-authored illustrations, NOT screenshots, and say so
inside the image. --all writes one for every page. Today every page has a screenshot, so
without --all nothing is written.
"""
import os
import sys
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = (
    ("page-1-welcome", "1 Welcome", "Choose Windows 11 or Windows 10; optional PC check."),
    ("page-2-readiness", "2 PC check", "TPM, Secure Boot, UEFI, RAM, storage, 64-bit, CPU hint."),
    ("page-3-iso", "3 ISO and hash", "Pick the ISO, paste Microsoft's SHA-256."),
    ("page-4-usb", "4 USB", "Choose a safe drive and type its exact id."),
    ("page-5-write", "5 Create", "Progress, checklist and log. Simulation is the default."),
    ("page-6-done", "6 Done", "Boot-menu keys and next steps."),
)


def mockup_svg(title, caption):
    t, c = escape(title), escape(caption)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" width="640" height="400" '
        'role="img" aria-label="Mockup: %s">\n'
        '  <rect width="640" height="400" fill="#10131a"/>\n'
        '  <rect x="20" y="20" width="160" height="360" rx="10" fill="#1a1f2b"/>\n'
        '  <rect x="200" y="20" width="420" height="360" rx="10" fill="#161b25" stroke="#2d3446"/>\n'
        '  <text x="220" y="62" fill="#e8ecf4" font-family="sans-serif" font-size="22">%s</text>\n'
        '  <text x="220" y="94" fill="#9aa4b8" font-family="sans-serif" font-size="14">%s</text>\n'
        '  <rect x="220" y="320" width="120" height="36" rx="8" fill="#3b82f6"/>\n'
        '  <text x="20" y="394" fill="#f5c542" font-family="sans-serif" font-size="12">'
        'mockup / illustration, not a screenshot</text>\n'
        '</svg>\n' % (t, t, c))


def main(argv=None, root=ROOT):
    argv = sys.argv[1:] if argv is None else argv
    every = "--all" in argv
    out = os.path.join(root, "docs", "mockups")
    written = []
    for name, title, caption in PAGES:
        if not every and os.path.exists(os.path.join(root, "docs", "screenshots", name + ".png")):
            continue
        os.makedirs(out, exist_ok=True)
        path = os.path.join(out, name + ".svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write(mockup_svg(title, caption))
        written.append(path)
    print("\n".join(written) if written else "every page already has a screenshot; nothing written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
