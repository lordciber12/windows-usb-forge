import subprocess
import unittest
from unittest import mock

from windows_usb_forge import confirm as cf
from windows_usb_forge import plan as pl
from windows_usb_forge import runner as rn
from windows_usb_forge.devices import Device

USB = Device("sdb", "/dev/sdb", 32 * 10 ** 9, "Cruzer", "SanDisk", "usb", True, True)
WIN = Device("PhysicalDrive2", "\\\\.\\PHYSICALDRIVE2", 32 * 10 ** 9, "X", "", "usb", True)


def plan():
    return pl.build_linux_plan(USB, "/i.iso", "/tmp/w", wim_size=5 * 1024 ** 3)


class ConfirmTests(unittest.TestCase):
    def test_exact_linux(self):
        self.assertEqual(cf.confirm_typed(USB, "/dev/sdb").token, "/dev/sdb")
        self.assertEqual(cf.confirm_typed(USB, "  /dev/sdb \n").token, "/dev/sdb")

    def test_exact_windows(self):
        self.assertEqual(cf.confirm_typed(WIN, "PhysicalDrive2").token, "PhysicalDrive2")

    def test_rejections(self):
        for bad in ("", "yes", "y", "Y", "all", "/dev/sdc", "sdb", "/DEV/SDB", "/dev/sdb1", None,
                    "--yes", "yes to all", "/dev/sdb /dev/sdc"):
            with self.assertRaises(cf.ConfirmError, msg=repr(bad)):
                cf.confirm_typed(USB, bad)
        for bad in ("physicaldrive2", "PhysicalDrive20", "2"):
            with self.assertRaises(cf.ConfirmError):
                cf.confirm_typed(WIN, bad)

    def test_prompt_ok_and_shows_device(self):
        out = []
        c = cf.prompt(USB, lambda q: "/dev/sdb", out.append)
        self.assertEqual(c.token, "/dev/sdb")
        self.assertIn("/dev/sdb", out[0])

    def test_prompt_wrong_eof_interrupt(self):
        with self.assertRaises(cf.ConfirmError):
            cf.prompt(USB, lambda q: "yes", lambda m: None)

        def eof(q):
            raise EOFError
        with self.assertRaises(cf.ConfirmError):
            cf.prompt(USB, eof, lambda m: None)

    def test_prompt_es(self):
        out = []
        cf.prompt(USB, lambda q: "/dev/sdb", out.append, lang="es")
        self.assertIn("BORRARÁN", out[0].upper())


class RunnerTests(unittest.TestCase):
    def test_default_is_simulation_and_never_calls_subprocess(self):
        with mock.patch.object(subprocess, "run", side_effect=AssertionError("run")) as r, \
                mock.patch.object(subprocess, "Popen", side_effect=AssertionError("popen")) as p, \
                mock.patch.object(subprocess, "call", side_effect=AssertionError("call")) as c, \
                mock.patch("os.system", side_effect=AssertionError("system")) as s:
            res = rn.Runner().run(plan())
        self.assertTrue(res.simulated and res.ok)
        self.assertEqual(len(res.records), len(plan().steps))
        self.assertTrue(all(x["status"] == "simulated" for x in res.records))
        for m in (r, p, c, s):
            m.assert_not_called()

    def test_env_forces_simulation_even_when_execute_requested(self):
        calls = []
        runner = rn.Runner(execute=True, env={rn.ENV_VAR: "1"}, executor=calls.append,
                           admin_check=lambda: True)
        res = runner.run(plan(), confirmation=cf.Confirmation("/dev/sdb"))
        self.assertTrue(res.simulated)
        self.assertEqual(calls, [])

    def test_env_values(self):
        for v, exp in (("1", True), ("true", True), ("YES", True), ("0", False), ("", False)):
            self.assertEqual(rn.env_forces_simulation({rn.ENV_VAR: v}), exp)
        self.assertFalse(rn.env_forces_simulation({}))

    def test_real_requires_confirmation(self):
        r = rn.Runner(execute=True, env={}, executor=lambda a: 0, admin_check=lambda: True)
        with self.assertRaises(rn.NotConfirmed):
            r.run(plan())
        with self.assertRaises(rn.NotConfirmed):
            r.run(plan(), confirmation=cf.Confirmation("/dev/sdc"))

    def test_real_requires_admin(self):
        r = rn.Runner(execute=True, env={}, executor=lambda a: 0, admin_check=lambda: False)
        with self.assertRaises(rn.NeedsAdmin):
            r.run(plan(), confirmation=cf.Confirmation("/dev/sdb"))

    def test_real_executes_all_steps_in_order(self):
        calls = []
        r = rn.Runner(execute=True, env={}, executor=lambda a: calls.append(a) or 0,
                      admin_check=lambda: True)
        p = plan()
        res = r.run(p, confirmation=cf.Confirmation("/dev/sdb"))
        self.assertTrue(res.ok and not res.simulated)
        self.assertEqual(calls, [s.argv for s in p.steps])

    def test_failure_skips_rest_but_runs_cleanup(self):
        p = plan()
        calls = []

        def ex(argv):
            calls.append(argv)
            return 1 if argv[0] == "mkfs.vfat" else 0

        res = rn.Runner(execute=True, env={}, executor=ex, admin_check=lambda: True).run(
            p, confirmation=cf.Confirmation("/dev/sdb"))
        self.assertFalse(res.ok)
        self.assertNotIn("rsync", [c[0] for c in calls])
        self.assertIn("umount", [c[0] for c in calls])
        st = {r["argv"][0]: r["status"] for r in res.records}
        self.assertEqual(st["mkfs.vfat"], "failed")
        self.assertEqual(st["rsync"], "skipped")

    def test_missing_executable_is_failure_not_crash(self):
        def ex(argv):
            raise FileNotFoundError(argv[0])
        res = rn.Runner(execute=True, env={}, executor=ex, admin_check=lambda: True).run(
            plan(), confirmation=cf.Confirmation("/dev/sdb"))
        self.assertFalse(res.ok)

    def test_is_admin(self):
        self.assertTrue(rn.is_admin("linux", geteuid=lambda: 0))
        self.assertFalse(rn.is_admin("linux", geteuid=lambda: 1000))
        self.assertTrue(rn.is_admin("win32", win_check=lambda: 1))
        self.assertFalse(rn.is_admin("win32", win_check=lambda: 0))

        def boom():
            raise OSError
        self.assertFalse(rn.is_admin("win32", win_check=boom))


if __name__ == "__main__":
    unittest.main()
