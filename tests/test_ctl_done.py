import unittest

from windows_usb_forge.gui.ctl_done import BOOT_KEYS, DoneController
from windows_usb_forge.i18n import STRINGS, t
from windows_usb_forge.wizard import WizardController


class DoneTests(unittest.TestCase):
    def make(self, simulated):
        w = WizardController(env={})
        w.state.write_simulated = simulated
        return DoneController(w)

    def test_simulation_is_stated_clearly(self):
        c = self.make(True)
        self.assertTrue(c.simulated())
        self.assertEqual(c.title_key(), "done.sim_title")
        self.assertEqual(c.banner_key(), "done.sim_banner")
        for lang in ("en", "es"):
            self.assertRegex(t("done.sim_banner", lang).upper(), "SIMULA")
            self.assertNotEqual(t("done.sim_title", lang), t("done.title", lang))
        self.assertIn("nothing was written", t("done.sim_title", "en"))
        self.assertNotIn("done.h.eject", [h for h, _ in c.sections()])

    def test_default_is_simulation(self):
        self.assertTrue(DoneController(WizardController(env={})).simulated())

    def test_real_write_has_no_simulation_banner(self):
        c = self.make(False)
        self.assertEqual((c.title_key(), c.banner_key()), ("done.title", None))
        self.assertEqual(c.sections()[0], ("done.h.eject", "write.done"))

    def test_instructions_always_present(self):
        for sim in (True, False):
            keys = [b for _, b in self.make(sim).sections()]
            for k in ("done.boot_menu", "done.uefi", "done.secure_boot", "done.no_bypass"):
                self.assertIn(k, keys)
            for lang in ("en", "es"):
                for k in keys:
                    self.assertIn(k, STRINGS[lang])

    def test_no_bypass_statement(self):
        self.assertIn("does not bypass", t("done.no_bypass", "en"))
        self.assertIn("no evita", t("done.no_bypass", "es"))

    def test_vendor_keys(self):
        c = self.make(True)
        got = dict(c.vendor_keys())
        self.assertEqual(got["Dell"], "F12")
        self.assertIn("F9", got["HP"])
        self.assertIn("F12", got["Lenovo"])
        self.assertGreaterEqual(len(BOOT_KEYS), 8)
        self.assertIn("F12", c.generic_keys())


if __name__ == "__main__":
    unittest.main()
