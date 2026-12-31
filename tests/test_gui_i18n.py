import os
import re
import unittest

from windows_usb_forge.i18n import STRINGS
from windows_usb_forge.wizard import STEPS

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "windows_usb_forge")


class GuiI18nTests(unittest.TestCase):
    def test_gui_keys_exist_in_both_languages(self):
        for lang in ("en", "es"):
            self.assertGreater(len([k for k in STRINGS[lang] if k.startswith(("gui.", "welcome.", "done.", "chip."))]), 30)
        self.assertEqual(sorted(STRINGS["en"]), sorted(STRINGS["es"]))

    def test_every_step_has_a_label(self):
        for s in STEPS:
            for lang in ("en", "es"):
                self.assertIn("gui.step." + s, STRINGS[lang])

    def test_literal_keys_used_in_gui_sources_exist(self):
        pat = re.compile(r"""\b(?:t|tr)\(\s*["']([a-z_.0-9]+)["']""")
        keys = set()
        for base, _, files in os.walk(os.path.join(SRC, "gui")):
            for fn in files:
                if fn.endswith(".py"):
                    with open(os.path.join(base, fn), encoding="utf-8") as f:
                        keys |= set(pat.findall(f.read()))
        self.assertIn("welcome.title", keys)
        for k in (k for k in keys if not k.endswith(".")):  # skip dynamic prefixes
            self.assertIn(k, STRINGS["en"], k)
            self.assertIn(k, STRINGS["es"], k)

    def test_dynamic_gui_keys_exist(self):
        for k in ("welcome.win11.text", "welcome.win10.text", "chip.match", "chip.mismatch", "chip.not_compared"):
            self.assertIn(k, STRINGS["es"])

    def test_usb_write_done_keys_in_both_languages_with_same_placeholders(self):
        import string
        from windows_usb_forge.lang_usb import USB_EN, USB_ES
        self.assertEqual(sorted(USB_EN), sorted(USB_ES))
        self.assertGreater(len(USB_EN), 45)
        fmt = string.Formatter()
        for k in USB_EN:
            en = {n for _, n, _, _ in fmt.parse(USB_EN[k]) if n}
            es = {n for _, n, _, _ in fmt.parse(USB_ES[k]) if n}
            self.assertEqual(en, es, k)
            self.assertTrue(USB_EN[k].strip() and USB_ES[k].strip(), k)
            self.assertIn(k, STRINGS["en"])
            self.assertIn(k, STRINGS["es"])
        for ph in ("prepare", "copy", "split", "sync"):
            self.assertIn("write.phase." + ph, STRINGS["es"])


if __name__ == "__main__":
    unittest.main()
