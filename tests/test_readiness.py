import json
import unittest

from windows_usb_forge import readiness as r
from windows_usb_forge.i18n import STRINGS

GIB = 1024 ** 3
GOOD = {"is_64bit": True, "uefi": True, "secure_boot": "enabled", "tpm_present": True,
        "tpm_enabled": True, "tpm_version": "2.0", "ram_bytes": 16 * GIB,
        "disk_bytes": 512 * 10 ** 9, "cpu_name": "Intel(R) Core(TM) i7-10700 CPU",
        "cpu_cores": 8, "cpu_mhz": 2900}


def status(facts, item):
    return {i.id: i.status for i in r.evaluate(facts).items}[item]


class EvalTests(unittest.TestCase):
    def test_all_good(self):
        rep = r.evaluate(GOOD)
        self.assertEqual(rep.overall, r.PASS)
        self.assertEqual([i.id for i in rep.items], list(r.ORDER))

    def test_empty_facts_all_warn(self):
        rep = r.evaluate({})
        self.assertEqual(rep.overall, r.WARN)
        self.assertTrue(all(i.status == r.WARN for i in rep.items))

    def test_none_facts(self):
        self.assertEqual(r.evaluate(None).overall, r.WARN)

    def test_tpm_cases(self):
        f = dict(GOOD)
        self.assertEqual(status(f, "tpm"), r.PASS)
        self.assertEqual(status(dict(f, tpm_version="1.2"), "tpm"), r.FAIL)
        self.assertEqual(status(dict(f, tpm_present=False, tpm_version=None), "tpm"), r.FAIL)
        self.assertEqual(status(dict(f, tpm_enabled=False), "tpm"), r.WARN)
        self.assertEqual(status(dict(f, tpm_present=None, tpm_version=None), "tpm"), r.WARN)
        self.assertEqual(status(dict(f, tpm_version=None), "tpm"), r.WARN)

    def test_secure_boot(self):
        for v, st in (("enabled", r.PASS), ("disabled", r.WARN), ("unsupported", r.FAIL), (None, r.WARN)):
            self.assertEqual(status(dict(GOOD, secure_boot=v), "secure_boot"), st)

    def test_uefi(self):
        for v, st in ((True, r.PASS), (False, r.FAIL), (None, r.WARN)):
            self.assertEqual(status(dict(GOOD, uefi=v), "uefi"), st)

    def test_ram(self):
        self.assertEqual(status(dict(GOOD, ram_bytes=4 * GIB), "ram"), r.PASS)
        self.assertEqual(status(dict(GOOD, ram_bytes=int(3.7 * GIB)), "ram"), r.PASS)
        self.assertEqual(status(dict(GOOD, ram_bytes=2 * GIB), "ram"), r.FAIL)
        self.assertEqual(status(dict(GOOD, ram_bytes=None), "ram"), r.WARN)

    def test_storage(self):
        self.assertEqual(status(dict(GOOD, disk_bytes=64 * 10 ** 9), "storage"), r.PASS)
        self.assertEqual(status(dict(GOOD, disk_bytes=32 * 10 ** 9), "storage"), r.FAIL)
        self.assertEqual(status(dict(GOOD, disk_bytes=None), "storage"), r.WARN)

    def test_arch(self):
        self.assertEqual(status(dict(GOOD, is_64bit=False), "arch64"), r.FAIL)
        self.assertEqual(status(dict(GOOD, is_64bit=None), "arch64"), r.WARN)

    def test_overall_fail_dominates(self):
        rep = r.evaluate(dict(GOOD, ram_bytes=GIB, secure_boot="disabled"))
        self.assertEqual(rep.overall, r.FAIL)


class CpuTests(unittest.TestCase):
    def cpu(self, name, cores=4, mhz=3000):
        return status(dict(GOOD, cpu_name=name, cpu_cores=cores, cpu_mhz=mhz), "cpu")

    def test_generations(self):
        self.assertEqual(r.intel_generation("Intel(R) Core(TM) i5-8250U"), 8)
        self.assertEqual(r.intel_generation("Intel(R) Core(TM) i7-12700K"), 12)
        self.assertEqual(r.intel_generation("Intel(R) Core(TM) i7-6700"), 6)
        self.assertIsNone(r.intel_generation("Intel Celeron N4020"))
        self.assertEqual(r.amd_ryzen_series("AMD Ryzen 5 3600 6-Core Processor"), 3)
        self.assertEqual(r.amd_ryzen_series("AMD Ryzen 7 1700"), 1)
        self.assertIsNone(r.amd_ryzen_series("AMD FX-8350"))

    def test_status(self):
        self.assertEqual(self.cpu("Intel(R) Core(TM) i5-8250U"), r.PASS)
        self.assertEqual(self.cpu("Intel(R) Core(TM) i7-6700"), r.WARN)
        self.assertEqual(self.cpu("AMD Ryzen 7 1700"), r.WARN)
        self.assertEqual(self.cpu("AMD Ryzen 5 5600X"), r.PASS)
        self.assertEqual(self.cpu("Mystery CPU"), r.WARN)
        self.assertEqual(self.cpu("Intel(R) Core(TM) i7-10700", cores=1), r.FAIL)
        self.assertEqual(self.cpu("Intel(R) Core(TM) i7-10700", mhz=800), r.FAIL)

    def test_never_certain(self):
        d = r.evaluate(GOOD).to_dict("en")
        cpu = [i for i in d["items"] if i["id"] == "cpu"][0]
        self.assertIn("NOT checked", cpu["fix"] or "")
        self.assertIn("not a guarantee", d["disclaimer"])

    def test_cpu_unknown_everything(self):
        self.assertEqual(status({"cpu_name": None}, "cpu"), r.WARN)


class RenderTests(unittest.TestCase):
    def test_json_roundtrip_both_langs(self):
        for lang in ("en", "es"):
            d = r.evaluate(dict(GOOD, secure_boot="disabled")).to_dict(lang)
            json.dumps(d)
            sb = [i for i in d["items"] if i["id"] == "secure_boot"][0]
            self.assertTrue(sb["fix"])
            self.assertNotIn("ready.", sb["detail"])

    def test_render_has_fix_and_marks(self):
        txt = r.evaluate(dict(GOOD, tpm_present=False, tpm_version=None)).render("es")
        self.assertIn("[FAIL]", txt)
        self.assertIn("->", txt)

    def test_every_key_used_exists_in_both_langs(self):
        for facts in ({}, GOOD, dict(GOOD, tpm_version="1.2", secure_boot="unsupported", uefi=False,
                                     ram_bytes=1, disk_bytes=1, is_64bit=False, cpu_cores=1)):
            for item in r.evaluate(facts).items:
                for key in (item.detail, item.fix, "ready.%s.label" % item.id):
                    if key:
                        for lang in STRINGS:
                            self.assertIn(key, STRINGS[lang], key)


if __name__ == "__main__":
    unittest.main()
