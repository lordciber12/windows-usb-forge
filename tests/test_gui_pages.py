"""GUI smoke: pages 1-3 with fake collectors/hasher/inspector (no real commands, no network, no browser)."""
import unittest

from tests.test_gui_smoke import HAVE_GUI, pump
from tests.test_ctl_iso import H1, H2, report
from tests.test_ctl_readiness import BAD


@unittest.skipUnless(HAVE_GUI, "tkinter or a display is not available")
class GuiPagesTests(unittest.TestCase):
    def setUp(self):
        from windows_usb_forge.gui import ctl_iso, ctl_readiness
        from windows_usb_forge.gui.app import App
        from windows_usb_forge.wizard import WizardController
        self.opened = []
        self.app = App(lang="en", simulate=True, controller=WizardController(env={}))
        ctl = self.app.controller
        self.app.services["readiness"] = ctl_readiness.ReadinessController(ctl, collect=lambda: BAD)
        self.app.services["iso"] = ctl_iso.IsoController(
            ctl, hasher=lambda p, progress=None, cancel=None: (progress(1, 2), H1)[1],
            inspector=lambda p, which=None: report(size=5 * 1024 ** 3), opener=self.opened.append,
            which=lambda n: n if n == "7z" else None, platform="linux")
        pump(self.app, 0.05)

    def tearDown(self):
        self.app.destroy()

    def go(self, step):
        while self.app.controller.step != step:
            self.assertTrue(self.app.controller.next(), step)
            self.app.show_step(animate=False)
        pump(self.app, 0.3)

    def labels(self, widget):
        import tkinter as tk
        out = []
        for w in widget.winfo_children():
            if isinstance(w, tk.Label):
                out.append(w.cget("text"))
            out += self.labels(w)
        return out

    def test_readiness_page_shows_cards_and_never_blocks(self):
        page = self.app.pages["welcome"]
        page.choose("11")
        page.check_var.set(True)
        page.toggle()
        self.go("readiness")
        rp = self.app.pages["readiness"]
        self.assertTrue(pump(self.app, 3, until=lambda: self.app.state.readiness is not None))
        pump(self.app, 0.2)
        text = "\n".join(self.labels(rp))
        self.assertIn("TARGET PC", text)
        self.assertIn("does NOT bypass", text)
        self.assertIn("TPM 2.0", text)
        self.assertIn("How to fix", text)
        self.assertTrue(self.app.next_btn.enabled)
        self.app.set_lang("es")
        pump(self.app, 0.3)
        text = "\n".join(self.labels(self.app.pages["readiness"]))
        self.assertIn("DESTINO", text)
        self.assertIn("Cómo solucionarlo", text)

    def test_iso_page_flow(self):
        self.app.pages["welcome"].choose("11")
        self.go("iso")
        ip = self.app.pages["iso"]
        self.assertFalse(self.app.next_btn.enabled)
        ip.open_ms()
        self.assertEqual(len(self.opened), 1)
        self.assertTrue(self.opened[0].startswith("https://www.microsoft.com/"))
        ip.choose("/x/Win11.iso")
        self.assertTrue(pump(self.app, 3, until=lambda: self.app.state.computed_hash is not None))
        pump(self.app, 0.2)
        self.assertEqual(self.app.pages["iso"].ctl.chip()[0], "not_compared")
        self.assertTrue(ip.banner.winfo_ismapped())
        self.assertFalse(self.app.next_btn.enabled)
        ip.optin_var.set(True)
        ip.optin_changed()
        self.assertTrue(self.app.next_btn.enabled)
        ip.hash_var.set(H2)
        pump(self.app, 0.1)
        self.assertFalse(self.app.next_btn.enabled)
        self.assertFalse(ip.banner.winfo_ismapped())
        ip.hash_var.set(H1.upper())
        pump(self.app, 0.1)
        self.assertTrue(self.app.next_btn.enabled)
        text = "\n".join(self.labels(ip))
        self.assertIn("split", text)
        self.assertIn("wimlib-imagex", text)


if __name__ == "__main__":
    unittest.main()
