"""Render a wizard page with SIMULATED data and save a PNG (needs xvfb-run and ImageMagick `import`).

Usage: xvfb-run -a -s "-screen 0 1100x720x24" python tools/screenshot.py [welcome|readiness|iso|usb|write|done] OUT.png
Nothing real is read: the PC facts, hash and ISO inspection below are made-up demo values.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

os.environ["WINDOWS_USB_FORGE_SIMULATE"] = "1"

DEMO_FACTS = {"is_64bit": True, "uefi": True, "secure_boot": "disabled", "tpm_present": True,
              "tpm_enabled": True, "tpm_version": "2.0", "ram_bytes": 8 * 1024 ** 3, "disk_bytes": 512 * 10 ** 9,
              "cpu_name": "Intel(R) Core(TM) i5-10210U CPU @ 1.60GHz", "cpu_cores": 2, "cpu_mhz": 2500}
DEMO_HASH = "0123456789abcdef" * 4


def pump(app, n=40):
    for _ in range(n):
        app.update()
        app.after(25)
    app.update_idletasks()
    app.update()


def demo_iso_report():
    from windows_usb_forge.isoinfo import IsoReport
    r = IsoReport("/home/demo/Win11_English_x64.iso")
    r.is_windows, r.tool, r.install_image = True, "7z", "wim"
    r.install_size, r.wim_too_big_for_fat32 = int(5.2 * 1024 ** 3), True
    return r


def demo_devices():
    from windows_usb_forge.devices import Device
    gb = 10 ** 9
    return [Device("sdb", "/dev/sdb", 32 * gb, "Cruzer Blade", "SanDisk", "usb", True, True),
            Device("sdc", "/dev/sdc", 64 * gb, "Extreme Go", "SanDisk", "usb", True, True),
            Device("sdd", "/dev/sdd", 128 * gb, "DataTraveler", "Kingston", "usb", True, True),
            Device("sdz", "/dev/sdz", 512 * gb, "Demo NVMe", "", "nvme", False, False, ["/"], "/")]  # never offered


def main(page, out):
    from windows_usb_forge.gui import ctl_iso, ctl_readiness
    from windows_usb_forge.gui.app import App
    app = App(lang="en", simulate=True)
    app.geometry("1040x680+0+0")
    ctl = app.controller
    ctl.set_version("11")
    if page == "readiness":
        ctl.set_readiness_check(True)
        app.services["readiness"] = ctl_readiness.ReadinessController(ctl, collect=lambda: DEMO_FACTS,
                                                                     spawn=lambda fn: fn())
    elif page == "iso":
        app.services["iso"] = ctl_iso.IsoController(
            ctl, hasher=lambda p, progress=None, cancel=None: DEMO_HASH,
            inspector=lambda p, which=None: demo_iso_report(), opener=lambda url: None,
            which=lambda n: n if n == "7z" else None, platform="linux", spawn=lambda fn: fn())
    elif page in ("usb", "write", "done"):
        from windows_usb_forge import confirm
        from windows_usb_forge.gui import ctl_usb, ctl_write
        from windows_usb_forge.gui.jobs import spawn_inline
        rep = demo_iso_report()
        rep.size = int(5.6 * 1024 ** 3)
        ctl.set_iso("/home/demo/Win11_English_x64.iso")
        ctl.set_iso_report(rep)
        ctl.set_computed_hash(DEMO_HASH)
        ctl.set_hash_text(DEMO_HASH)
        app.services["usb"] = ctl_usb.UsbController(ctl, lister=lambda platform: demo_devices(), platform="linux",
                                                    spawn=spawn_inline)
        app.services["write"] = ctl_write.WriteController(
            ctl, platform="linux", env={}, which=lambda n: n, delay=0.5,
            executor=lambda argv, log, cancelled: (_ for _ in ()).throw(AssertionError("simulation only")))
    if page == "welcome":
        app.pages["welcome"].sync()
    else:
        while ctl.step != (page if page in ("welcome", "readiness", "iso", "usb") else "usb"):
            ctl.next()
        app.show_step(animate=False)
        if page == "iso":
            pg = app.pages["iso"]
            pg.choose("/home/demo/Win11_English_x64.iso")
            pump(app, 5)
            pg.hash_var.set(DEMO_HASH.upper())
        elif page == "usb":
            pump(app, 5)
            app.pages["usb"].pick(app.services["usb"].candidates[1])
        elif page in ("write", "done"):
            pump(app, 5)
            u = app.services["usb"]
            u.select(u.candidates[0])
            u.confirm(confirm.expected_token(u.candidates[0]))
            ctl.next()
            app.show_step(animate=False)
            app.pages["write"].start()
            if page == "write":   # capture while the simulation is part-way
                while ctl.progress_fraction() < 0.5:
                    pump(app, 2)
            else:
                while ctl.state.write_state != "done":
                    pump(app, 2)
                ctl.next()
                app.show_step(animate=False)
    pump(app)
    subprocess.check_call(["import", "-window", "root", "-crop", "1040x680+0+0", "+repage", out])
    app.destroy()


if __name__ == "__main__":
    args = sys.argv[1:]
    page = args.pop(0) if args and args[0] in ("welcome", "readiness", "iso", "usb", "write", "done") else "welcome"
    main(page, args[0] if args else "page-1-welcome.png")
