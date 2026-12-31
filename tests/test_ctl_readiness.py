import unittest

from windows_usb_forge import readiness
from windows_usb_forge.gui import ctl_readiness as cr
from windows_usb_forge.gui.jobs import spawn_inline
from windows_usb_forge.wizard import WizardController

GOOD = {"is_64bit": True, "uefi": True, "secure_boot": "enabled", "tpm_present": True, "tpm_enabled": True,
        "tpm_version": "2.0", "ram_bytes": 8 * 1024 ** 3, "disk_bytes": 512 * 10 ** 9,
        "cpu_name": "Intel(R) Core(TM) i7-10700 CPU", "cpu_cores": 8, "cpu_mhz": 2900}
BAD = dict(GOOD, tpm_present=False, tpm_version=None, secure_boot="disabled", ram_bytes=2 * 1024 ** 3)


def ctl(facts=None, exc=None, **kw):
    w = WizardController(env={})
    calls = []

    def collect():
        calls.append(1)
        if exc:
            raise exc
        return facts
    kw.setdefault("spawn", spawn_inline)
    return cr.ReadinessController(w, collect=collect, **kw), w, calls


class ReadinessControllerTests(unittest.TestCase):
    def test_runs_collector_and_stores_report_after_poll(self):
        c, w, calls = ctl(GOOD)
        self.assertTrue(c.start())
        self.assertEqual(c.status, cr.RUNNING)
        self.assertIsNone(w.state.readiness)  # worker never writes wizard state itself
        self.assertTrue(c.poll())
        self.assertEqual((c.status, calls), (cr.DONE, [1]))
        self.assertEqual(w.state.readiness.overall, readiness.PASS)
        self.assertFalse(c.poll())

    def test_cards_pass_warn_fail_with_fixes_in_both_languages(self):
        c, w, _ = ctl(BAD)
        c.start()
        c.poll()
        for lang in ("en", "es"):
            cards = {i["id"]: i for i in c.cards(lang)}
            self.assertEqual(set(cards), set(readiness.ORDER))
            self.assertEqual(cards["tpm"]["status"], "fail")
            self.assertEqual(cards["secure_boot"]["status"], "warn")
            self.assertEqual(cards["ram"]["status"], "fail")
            self.assertEqual(cards["uefi"]["status"], "pass")
            self.assertTrue(cards["tpm"]["fix"] and cards["secure_boot"]["fix"] and cards["ram"]["fix"])
        self.assertNotEqual(c.cards("en")[0]["fix"], c.cards("es")[0]["fix"])
        self.assertIn("TPM", c.cards("es")[0]["label"])
        self.assertTrue(c.summary("es"))

    def test_error_is_reported_and_does_not_block_next(self):
        c, w, _ = ctl(exc=OSError("boom"))
        c.start()
        c.poll()
        self.assertEqual((c.status, c.error), (cr.ERROR, "boom"))
        self.assertEqual(c.cards("en"), [])
        w.set_version("11")
        w.set_readiness_check(True)
        w.next()
        self.assertEqual(w.step, "readiness")
        self.assertTrue(w.can_next())  # skippable whatever happens

    def test_next_allowed_before_any_result(self):
        c, w, _ = ctl(GOOD, spawn=lambda fn: None)  # worker never finishes
        w.set_version("10")
        w.set_readiness_check(True)
        w.next()
        c.start()
        self.assertEqual(c.status, cr.RUNNING)
        self.assertTrue(w.can_next())
        self.assertFalse(c.start())  # no second job while running

    def test_auto_start_only_once(self):
        c, w, calls = ctl(GOOD)
        self.assertTrue(c.auto_start())
        c.poll()
        self.assertFalse(c.auto_start())
        self.assertEqual(len(calls), 1)
        self.assertTrue(c.start())  # explicit re-run is allowed
        c.poll()
        self.assertEqual(len(calls), 2)

    def test_runs_in_a_real_worker_thread(self):
        import threading
        import time
        seen = []
        w = WizardController(env={})
        c = cr.ReadinessController(w, collect=lambda: seen.append(threading.current_thread()) or GOOD)
        c.start()
        end = time.time() + 5
        while not c.poll() and time.time() < end:
            time.sleep(0.01)
        self.assertEqual(c.status, cr.DONE)
        self.assertIsNot(seen[0], threading.current_thread())


if __name__ == "__main__":
    unittest.main()
