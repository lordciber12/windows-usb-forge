"""Regenerate assets/logo.svg and assets/logo.png (pure Python, no Pillow).

Usage: python tools/make_logo.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from windows_usb_forge.gui import icon  # noqa: E402


def main():
    out = os.path.join(ROOT, "assets")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "logo.svg"), "w", encoding="utf-8") as f:
        f.write(icon.logo_svg())
    with open(os.path.join(out, "logo.png"), "wb") as f:
        f.write(icon.encode_png(256, 256, icon.render_logo(256, 2)))
    print("wrote assets/logo.svg and assets/logo.png")


if __name__ == "__main__":
    main()
