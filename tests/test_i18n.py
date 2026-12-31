import os
import re
import unittest

from windows_usb_forge import i18n
from windows_usb_forge.i18n import STRINGS, t

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "windows_usb_forge")


class I18nTests(unittest.TestCase):
    def test_parity(self):
        self.assertEqual(sorted(STRINGS["en"]), sorted(STRINGS["es"]))

    def test_no_empty_values_and_es_differs(self):
        for lang, table in STRINGS.items():
            for k, v in table.items():
                self.assertTrue(v.strip(), (lang, k))
        same = [k for k in STRINGS["en"] if STRINGS["en"][k] == STRINGS["es"][k]]
        self.assertLessEqual(len(same), 2, same)  # only labels like "TPM 2.0"

    def test_placeholders_match(self):
        pat = re.compile(r"\{(\w+)\}")
        for k in STRINGS["en"]:
            self.assertEqual(set(pat.findall(STRINGS["en"][k])), set(pat.findall(STRINGS["es"][k])), k)

    def test_all_literal_keys_in_source_exist(self):
        keys = set()
        for fn in os.listdir(SRC):
            if fn.endswith(".py") and not fn.startswith("lang_"):
                with open(os.path.join(SRC, fn), encoding="utf-8") as f:
                    keys |= set(re.findall(r"""\bt\(\s*["']([a-z_.0-9]+)["']""", f.read()))
        self.assertGreater(len(keys), 20)
        for k in (k for k in keys if not k.endswith(".")):  # skip dynamic prefixes
            self.assertIn(k, STRINGS["en"], k)

    def test_t_formats_and_fallbacks(self):
        self.assertIn("5.0", t("ready.ram.ok", "en", gib="5.0"))
        self.assertIn("5.0", t("ready.ram.ok", "es", gib="5.0"))
        self.assertEqual(t("nonexistent.key", "es"), "nonexistent.key")
        self.assertEqual(t("verify.badhash", "xx"), STRINGS["en"]["verify.badhash"])
        self.assertIn("{gib}", t("ready.ram.ok", "en", wrong="1"))

    def test_detect_lang(self):
        self.assertEqual(i18n.detect_lang({"LANG": "es_ES.UTF-8"}), "es")
        self.assertEqual(i18n.detect_lang({"LANG": "en_US.UTF-8"}), "en")
        self.assertEqual(i18n.detect_lang({"LANG": "fr_FR"}), "en")
        self.assertEqual(i18n.detect_lang({}), "en")
        self.assertEqual(i18n.detect_lang({"WINDOWS_USB_FORGE_LANG": "es", "LANG": "en"}), "es")


if __name__ == "__main__":
    unittest.main()
