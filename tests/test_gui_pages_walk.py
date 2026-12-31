"""Walk the wizard pages end to end in simulation with fakes (skipped without tkinter or a display)."""
import unittest

from tests.test_gui_smoke import HAVE_GUI, pump

GB, GIB = 10 ** 9, 1024 ** 3
FACTS = {"is_64bit": True, "uefi": True, "secure_boot": "enabled", "tpm_present": True, "tpm_enabled": True,
         "tpm_version": "2.0", "ram_bytes": 8 * GIB, "disk_bytes": 512 * GB, "cpu_name": "Intel(R) Core(TM) i5-10210U",
         "cpu_cores": 4, "cpu_mhz": 2100}
H = "ab" * 32


@unittest.skipUnless(HAVE_GUI, "tkinter or a display is not available")
class WalkTests(unittest.TestCase):
    def setUp(self):
        from windows_usb_forge import isoinfo
        from windows_usb_forge.devices import Device
        from windows_usb_forge.gui import ctl_iso, ctl_readiness, ctl_usb, ctl_write
        from windows_usb_forge.gui.app import App
        from windows_usb_forge.gui.jobs import spawn_inline
        from windows_usb_forge.wizard import WizardController
        rep = isoinfo.IsoReport("/x/Win11.iso")
        rep.is_windows, rep.tool, rep.install_image, rep.size = True, "7z", "wim", 5 * GIB
        rep.install_size, rep.wim_too_big_for_fat32 = int(4.5 * GIB), True
        self.usb = Device("sdb", "/dev/sdb", 32 * GB, "Cruzer", "SanDisk", "usb", True, True)
        other = Device("sdc", "/dev/sdc", 64 * GB, "Extreme", "SanDisk", "usb", True, True)
        system = Device("sda", "/dev/sda", 512 * GB, "NVMe", "", "nvme", False, False, ["/"], "/")
        self.listed = [self.usb, other, system]
        self.executed = []
        ctl = WizardController(env={})
        self.app = App(lang="en", simulate=True, controller=ctl)
        s = self.app.services
        s["readiness"] = ctl_readiness.ReadinessController(ctl, collect=lambda: FACTS, spawn=spawn_inline)
        s["iso"] = ctl_iso.IsoController(ctl, hasher=lambda p, progress=None, cancel=None: H,
                                         inspector=lambda p, which=None: rep, opener=lambda u: None,
                                         which=lambda n: n, platform="linux", spawn=spawn_inline)
        s["usb"] = ctl_usb.UsbController(ctl, lister=lambda platform: list(self.listed), platform="linux",
                                         spawn=spawn_inline)
        s["write"] = ctl_write.WriteController(ctl, platform="linux", env={}, which=lambda n: n,
                                               executor=lambda argv, log, c: self.executed.append(argv) or 0,
                                               admin_check=lambda: False, delay=0.01)
        pump(self.app, 0.05)

    def tearDown(self):
        self.app.destroy()

    def advance(self, step):
        self.app.go_next()
        self.assertTrue(pump(self.app, 4, until=lambda: not self.app._moving))
        self.assertEqual(self.app.controller.step, step)

    def test_full_walk_in_simulation(self):
        app, ctl = self.app, self.app.controller
        wel = app.pages["welcome"]
        wel.choose("11")
        wel.check_var.set(True)
        wel.toggle()
        self.assertEqual([k for k, *_ in app.sidebar.steps], ["welcome", "readiness", "iso", "usb", "write", "done"])
        self.advance("readiness")
        pump(app, 0.3)
        self.advance("iso")
        iso = app.pages["iso"]
        iso.choose("/x/Win11.iso")
        iso.hash_var.set(H)
        pump(app, 0.3, until=lambda: ctl.can_next())
        self.assertTrue(ctl.can_next())
        self.advance("usb")
        page = app.pages["usb"]
        pump(app, 0.3, until=lambda: page.card_widgets)
        self.assertEqual(sorted(page.card_widgets), ["sdb", "sdc"])      # system disk never offered
        self.assertIsNone(ctl.state.device)
        self.assertFalse(app.next_btn.enabled)
        app.go_next()                                                    # nothing selected: nothing happens
        self.assertEqual(ctl.step, "usb")
        self.assertIsNone(page.modal)
        page.pick(self.usb)
        pump(app, 0.05)
        self.assertTrue(app.next_btn.enabled)
        app.go_next()                                                    # opens the typed confirmation
        pump(app, 0.1)
        self.assertEqual(ctl.step, "usb")
        modal = page.modal
        self.assertTrue(modal.winfo_exists())
        for bad in ("yes", "/dev/sdc", "sdb", ""):
            modal.var.set(bad)
            self.assertFalse(modal.ok.enabled, bad)
            modal._ok()
            self.assertIsNone(ctl.state.confirmation)
        self.assertEqual(ctl.step, "usb")
        modal.var.set("/dev/sdb")
        self.assertTrue(modal.ok.enabled)
        modal._ok()
        self.assertTrue(pump(app, 4, until=lambda: ctl.step == "write" and not app._moving))
        write = app.pages["write"]
        self.assertFalse(app.next_btn.enabled)
        write.start()
        self.assertFalse(app.back_btn.enabled)                           # no Back while it runs
        self.assertTrue(pump(app, 15, until=lambda: ctl.state.write_state == "done"))
        pump(app, 0.2)
        self.assertEqual(self.executed, [])                              # simulation: no real command
        self.assertEqual(write.ctl.fraction(), 1.0)
        self.assertTrue(all(st == "done" for _, st in write.ctl.checklist()))
        self.assertIn("[simulated]", write.log.get("1.0", "end"))
        self.assertTrue(app.next_btn.enabled)
        self.advance("done")
        done = app.pages["done"]
        texts = []

        def collect(w):
            for ch in w.winfo_children():
                if ch.winfo_class() == "Label":
                    texts.append(ch.cget("text"))
                collect(ch)
        collect(done)
        joined = "\n".join(texts)
        self.assertIn("SIMULATION", joined)
        self.assertIn("nothing was written", joined)
        self.assertIn("does not bypass", joined)
        self.assertIn("Dell", joined)
        self.assertFalse(app.next_btn.winfo_ismapped())
        self.assertFalse(app.back_btn.enabled)
        app.set_lang("es")
        pump(app, 0.1)
        self.assertEqual(ctl.step, "done")

    def test_no_devices_shows_empty_state_and_refresh(self):
        app, ctl = self.app, self.app.controller
        self.listed.clear()
        ctl.set_version("11")
        ctl.state.iso_path = "/x/Win11.iso"
        ctl.index = ctl.visible_steps().index("usb")
        app.show_step(animate=False)
        page = app.pages["usb"]
        pump(app, 0.3)
        self.assertTrue(page.ctl.empty())
        self.assertFalse(app.next_btn.enabled)
        texts = [w.cget("text") for w in page.body.winfo_children()[0].winfo_children() if w.winfo_class() == "Label"]
        self.assertTrue(any("No USB drive found" in t for t in texts))
        self.listed.append(self.usb)
        page.refresh()
        pump(app, 0.3, until=lambda: page.card_widgets)
        self.assertEqual(list(page.card_widgets), ["sdb"])
        self.assertIsNone(ctl.state.device)

    def test_real_write_blocked_without_admin_shows_error(self):
        app, ctl = self.app, self.app.controller
        ctl.set_version("11")
        ctl.state.iso_path = "/x/Win11.iso"
        ctl.index = ctl.visible_steps().index("usb")
        app.show_step(animate=False)
        pump(app, 0.3)
        page = app.pages["usb"]
        page.pick(self.usb)
        page.app.sim_var.set(False)
        page.sim_changed()
        self.assertFalse(ctl.state.simulate)
        self.assertIn("OFF", page.sim_note.cget("text"))
        app.go_next()
        pump(app, 0.1)
        page.modal.var.set("/dev/sdb")
        page.modal._ok()
        pump(app, 3, until=lambda: ctl.step == "write" and not app._moving)
        write = app.pages["write"]
        write.start()
        pump(app, 0.1)
        self.assertEqual(write.ctl.status, "error")
        self.assertIn("sudo", write.error.cget("text"))
        self.assertEqual(self.executed, [])
        self.assertTrue(app.back_btn.enabled)


if __name__ == "__main__":
    unittest.main()
