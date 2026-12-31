"""Render the welcome page with simulated data and save a PNG (needs xvfb-run and ImageMagick `import`).

Usage: xvfb-run -a -s "-screen 0 1100x720x24" python tools/screenshot.py docs/screenshots/page-1-welcome.png
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

os.environ["WINDOWS_USB_FORGE_SIMULATE"] = "1"


def main(out):
    from windows_usb_forge.gui.app import App
    app = App(lang="en", simulate=True)
    app.geometry("1040x680+0+0")
    app.controller.set_version("11")
    app.pages["welcome"].sync()
    for _ in range(40):
        app.update()
        app.after(25)
    app.update_idletasks()
    app.update()
    subprocess.check_call(["import", "-window", "root", "-crop", "1040x680+0+0", "+repage", out])
    app.destroy()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "page-1-welcome.png")
