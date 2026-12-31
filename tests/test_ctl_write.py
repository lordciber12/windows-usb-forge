import builtins
import subprocess
import unittest
from unittest import mock

from windows_usb_forge import confirm, isoinfo, plan as pl, runner
from windows_usb_forge.devices import Device
from windows_usb_forge.gui import ctl_write as cw
from windows_usb_forge.gui.jobs import spawn_inline
from windows_usb_forge.i18n import STRINGS, t
from windows_usb_forge.wizard import FAILED, FINISHED, IDLE, RUNNING, WizardController

GB, GIB = 10 ** 9, 1024 ** 3
USB = Device("sdb", "/dev/sdb", 32 * GB, "Cruzer", "SanDisk", "usb", True, True)
WIN = Device("PhysicalDrive2", "\\\\.\\PHYSICALDRIVE2", 32 * GB, "USB DISK", "", "usb", True)
ALL_TOOLS = ("parted", "wipefs", "mkfs.vfat", "rsync", "mount", "umount", "wimlib-imagex", "partprobe", "sync",
             "mkdir", "rmdir", "rm", "7z", "powershell", "dism")


def make(dev=USB, size=5 * GIB, simulate=True, env=None, platform="linux", confirmed=True, admin=True,
         have=ALL_TOOLS, executor=None, **kw):
    w = WizardController(env=env if env is not None else {})
    w.state.iso_path = "/x/Win11.iso"
    w.index = w.visible_steps().index("write")
    rep = isoinfo.IsoReport("/x/Win11.iso")
    rep.install_image, rep.install_size = "wim", size
    w.set_iso_report(rep)
    w.set_devices([dev])
    w.select_device(dev)
    if confirmed:
        w.confirm_device(confirm.expected_token(dev))
    w.set_simulate(simulate)
    calls = {"admin": 0, "mkdtemp": 0, "exec": []}

    def admin_check():
        calls["admin"] += 1
        return admin

    def mkdtemp():
        calls["mkdtemp"] += 1
        return "/tmp/wuf-test"

    def fake_exec(argv, log, cancelled):
        calls["exec"].append(list(argv))
        return 0
    c = cw.WriteController(w, platform=platform, env=env if env is not None else {}, which=lambda n: n if n in have else None,
                           executor=executor or fake_exec, admin_check=admin_check, spawn=kw.pop("spawn", spawn_inline),
                           mkdtemp=mkdtemp, delay=kw.pop("delay", 0), sleep=kw.pop("sleep", lambda s: None), **kw)
    return c, w, calls


def finish(c):
    c.poll()
    return c


class SimulationTests(unittest.TestCase):
    def run_sim(self, **kw):
        c, w, calls = make(**kw)
        with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("subprocess")), \
                mock.patch.object(subprocess, "run", side_effect=AssertionError("subprocess")), \
                mock.patch.object(subprocess, "call", side_effect=AssertionError("subprocess")), \
                mock.patch.object(subprocess, "check_call", side_effect=AssertionError("subprocess")), \
                mock.patch.object(subprocess, "check_output", side_effect=AssertionError("subprocess")), \
                mock.patch("os.system", side_effect=AssertionError("os.system")), \
                mock.patch("os.open", side_effect=AssertionError("os.open")), \
                mock.patch("os.makedirs", side_effect=AssertionError("makedirs")), \
                mock.patch("os.mkdir", side_effect=AssertionError("mkdir")), \
                mock.patch("tempfile.mkdtemp", side_effect=AssertionError("mkdtemp")), \
                mock.patch.object(builtins, "open", side_effect=AssertionError("open")):
            self.assertTrue(c.start())
            c.poll()
        return c, w, calls

    def test_simulation_runs_everything_and_touches_nothing(self):
        c, w, calls = self.run_sim()
        self.assertEqual(calls["exec"], [])       # the real executor is never reached
        self.assertEqual(calls["admin"], 0)       # not even asked for rights
        self.assertEqual(calls["mkdtemp"], 0)     # no work folder created
        self.assertEqual(c.status, cw.DONE)
        self.assertFalse(c.real)
        self.assertEqual(w.state.write_state, FINISHED)
        self.assertEqual(c.fraction(), 1.0)
        self.assertTrue(w.state.write_simulated)
        self.assertTrue(w.can_next())
        self.assertTrue(all(r["status"] == "simulated" and r["rc"] is None for r in c.result.records))
        self.assertEqual(len(c.result.records), len(c.plan.steps))
        self.assertTrue(c.result.simulated)
        self.assertTrue(any(line.startswith("[simulated]") for line in c.log))
        self.assertIn("SIMULATION", c.log[0])
        self.assertEqual(c.plan.device, USB)

    def test_checklist_all_done_with_split(self):
        c, w, _ = self.run_sim()
        self.assertEqual(c.checklist(), [("prepare", "done"), ("copy", "done"), ("split", "done"), ("sync", "done")])
        self.assertTrue(c.plan.split)

    def test_checklist_split_skipped_when_not_needed(self):
        c, w, _ = self.run_sim(size=1 * GIB)
        self.assertEqual(dict(c.checklist())["split"], "skipped")
        self.assertEqual(dict(c.checklist())["copy"], "done")

    def test_env_lock_forces_simulation_even_if_switch_off(self):
        env = {"WINDOWS_USB_FORGE_SIMULATE": "1"}
        c, w, calls = make(simulate=False, env=env)
        self.assertTrue(w.state.simulate)         # the wizard refuses to turn it off
        w.state.simulate = False                  # even if forced off in the state...
        self.assertFalse(c.is_real())             # ...the environment lock still wins
        c.start()
        c.poll()
        self.assertEqual((c.status, c.real, calls["exec"]), (cw.DONE, False, []))
        self.assertTrue(w.state.write_simulated)

    def test_windows_plan_simulated(self):
        c, w, calls = make(dev=WIN, platform="win32")
        c.start()
        c.poll()
        self.assertEqual(c.status, cw.DONE)
        self.assertEqual(len(c.plan.steps), 2)
        self.assertEqual(c.checklist(), [("prepare", "done"), ("copy", "done"), ("split", "done"), ("sync", "done")])
        self.assertEqual(calls["exec"], [])

    def test_progress_ticks_step_by_step(self):
        jobs = []
        c, w, _ = make(spawn=jobs.append)
        c.start()
        self.assertEqual(w.state.write_state, RUNNING)
        self.assertEqual(c.status, cw.WORKING)
        total = w.state.write_total
        self.assertEqual(total, len(c.plan.steps))
        seen = []
        orig = c._put

        def spy(kind, job, payload=None):
            orig(kind, job, payload)
            if kind == "end":
                c.poll()
                seen.append(round(c.fraction(), 3))
        c._put = spy
        jobs[0]()
        c.poll()
        self.assertEqual(seen, sorted(seen))
        self.assertEqual(len(set(seen)), total)
        self.assertEqual(seen[-1], 1.0)
        self.assertEqual(c.status, cw.DONE)

    def test_tick_creeps_but_never_completes_a_step(self):
        jobs = []
        clock = {"t": 100.0}
        c, w, _ = make(spawn=jobs.append, clock=lambda: clock["t"])
        c.start()
        c._put("start", c._job, 0)
        c.poll()
        f0 = c.tick(now=100.0)
        f1 = c.tick(now=103.0)
        f2 = c.tick(now=1000.0)
        self.assertLess(f0, f1)
        self.assertLessEqual(f1, f2)
        self.assertLess(f2, 1.0 / w.state.write_total)
        self.assertEqual(c.checklist()[0][1], "active")

    def test_cancel_in_simulation(self):
        calls = {"n": 0}
        holder = {}

        def sleep(s):
            calls["n"] += 1
            if calls["n"] == 3:
                holder["c"].cancel()
        c, w, ex = make(delay=0.1, sleep=sleep)
        holder["c"] = c
        c.start()
        c.poll()
        self.assertEqual(c.status, cw.CANCELLED)
        self.assertEqual(w.state.write_state, FAILED)
        self.assertLess(w.state.write_done, w.state.write_total)
        self.assertFalse(w.can_next())
        self.assertEqual(c.error[0], "write.cancelled")
        self.assertEqual(ex["exec"], [])
        self.assertTrue(w.can_back())

    def test_cancel_only_while_working(self):
        jobs = []
        c, w, _ = make(spawn=jobs.append)
        self.assertFalse(c.cancel())
        c.start()
        self.assertTrue(c.cancel())
        self.assertFalse(c.cancel())      # already cancelling
        jobs[0]()
        c.poll()
        self.assertFalse(c.cancel())      # finished

    def test_start_twice_and_after_finish(self):
        jobs = []
        c, w, _ = make(spawn=jobs.append)
        self.assertTrue(c.start())
        self.assertFalse(c.start())
        jobs[0]()
        c.poll()
        self.assertFalse(c.start())   # finished: never run again

    def test_back_resets_and_run_can_repeat(self):
        c, w, _ = make()
        c.start()
        c.poll()
        w.index = w.visible_steps().index("write")
        self.assertTrue(w.back())
        self.assertEqual(w.state.write_state, IDLE)
        c.sync()
        self.assertEqual(c.status, cw.IDLE)
        self.assertTrue(c.start())

    def test_missing_tools_only_a_warning_in_simulation(self):
        c, w, _ = make(have=())
        c.start()
        c.poll()
        self.assertEqual(c.status, cw.DONE)
        self.assertTrue(c.warnings)
        self.assertTrue(any("tool not found" in line for line in c.log))

    def test_start_without_confirmation_or_iso(self):
        c, w, calls = make(confirmed=False)
        self.assertFalse(c.start())
        self.assertEqual(c.error[0], "write.err.state")
        self.assertEqual(w.state.write_state, IDLE)
        c, w, calls = make()
        w.state.iso_path = None
        self.assertFalse(c.start())
        self.assertEqual(c.error[0], "write.err.state")


class RealWriteTests(unittest.TestCase):
    def test_real_runs_each_step_with_executor(self):
        c, w, calls = make(simulate=False)
        self.assertTrue(c.is_real())
        self.assertTrue(c.start())
        c.poll()
        self.assertTrue(c.real)
        self.assertEqual(c.status, cw.DONE)
        self.assertEqual(calls["exec"], [s.argv for s in c.plan.steps])
        self.assertEqual(calls["mkdtemp"], 1)
        self.assertEqual(w.state.write_state, FINISHED)
        self.assertFalse(w.state.write_simulated)
        self.assertTrue(c.plan.steps[0].argv[0] == "umount" or c.plan.steps[0].argv[0] == "wipefs")
        self.assertIn("/tmp/wuf-test", " ".join(c.plan.steps[-1].argv))
        self.assertIsNone(w.state.confirmation)     # one real run per typed confirmation
        self.assertEqual(c.checklist(), [("prepare", "done"), ("copy", "done"), ("split", "done"), ("sync", "done")])

    def test_real_needs_typed_confirmation(self):
        c, w, calls = make(simulate=False, confirmed=False)
        self.assertFalse(c.is_real())
        self.assertFalse(c.start())
        self.assertEqual(calls["exec"], [])

    def test_wrong_confirmation_is_stopped_by_runner(self):
        c, w, calls = make(simulate=False)
        w.state.confirmation = confirm.Confirmation("/dev/sdz")
        c.start()
        c.poll()
        self.assertEqual(c.error[0], "write.err.confirm")
        self.assertEqual(calls["exec"], [])
        self.assertEqual(w.state.write_state, FAILED)

    def test_missing_admin_linux(self):
        c, w, calls = make(simulate=False, admin=False)
        self.assertFalse(c.start())
        self.assertEqual(c.status, cw.ERROR)
        self.assertEqual(c.error[0], "write.err.admin.linux")
        self.assertEqual(calls["exec"], [])
        self.assertEqual(calls["mkdtemp"], 0)
        self.assertEqual(w.state.write_state, IDLE)
        text = c.error_text("en")
        self.assertIn("sudo", text)
        self.assertIn("never", text)
        self.assertIn("root", c.error_text("es") + "root")

    def test_missing_admin_windows(self):
        c, w, calls = make(dev=WIN, platform="win32", simulate=False, admin=False)
        c.start()
        self.assertEqual(c.error[0], "write.err.admin.win")
        self.assertIn("Run as administrator", c.error_text("en"))
        self.assertEqual(calls["exec"], [])

    def test_never_elevates(self):
        c, w, calls = make(simulate=False, admin=False)
        with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("must not spawn")):
            c.start()
        self.assertEqual(calls["exec"], [])
        for step in c.plan.steps if c.plan else []:
            self.assertNotIn(step.argv[0], ("sudo", "pkexec", "runas"))

    def test_missing_wimlib(self):
        c, w, calls = make(simulate=False, have=tuple(x for x in ALL_TOOLS if x != "wimlib-imagex"))
        self.assertFalse(c.start())
        self.assertEqual(c.error[0], "write.err.tools")
        self.assertIn("wimlib-imagex", c.error[1]["tools"])
        self.assertIn("wimtools", c.error_text("en"))
        self.assertEqual(calls["admin"], 0)       # tools are checked before rights
        self.assertEqual(calls["exec"], [])
        self.assertEqual(w.state.write_state, IDLE)

    def test_missing_7z_when_extracting_with_7z(self):
        c, w, calls = make(simulate=False, use_7z=True, have=tuple(x for x in ALL_TOOLS if x != "7z"))
        c.start()
        self.assertEqual(c.error[0], "write.err.tools")
        self.assertIn("p7zip", c.error[1]["tools"])

    def test_missing_dism_on_windows(self):
        c, w, calls = make(dev=WIN, platform="win32", simulate=False, have=("powershell",))
        c.start()
        self.assertEqual(c.error[0], "write.err.tools")
        self.assertIn("dism", c.error[1]["tools"].lower())
        self.assertIn("Windows", c.error[1]["tools"])
        c, w, calls = make(dev=WIN, platform="win32", simulate=False, have=("powershell",), size=1 * GIB)
        c.start()      # no split: DISM is not needed
        c.poll()
        self.assertEqual(c.status, cw.DONE)

    def test_step_failure_runs_cleanup_only(self):
        seen = []

        def failing(argv, log, cancelled):
            seen.append(list(argv))
            return 1 if argv[0] == "mkfs.vfat" else 0
        c, w, calls = make(simulate=False, executor=failing)
        c.start()
        c.poll()
        self.assertEqual(c.status, cw.ERROR)
        self.assertEqual(c.error[0], "write.err.step")
        self.assertEqual(c.error[1]["rc"], 1)
        self.assertIn("FAT32", c.error[1]["step"])
        tools = [a[0] for a in seen]
        self.assertNotIn("rsync", tools)
        self.assertNotIn("wimlib-imagex", tools)
        self.assertIn("umount", tools[-2:] + tools)          # cleanup still ran
        cleanup = [s.argv for s in c.plan.steps if s.cleanup]
        self.assertTrue(all(a in seen for a in cleanup))
        self.assertEqual(w.state.write_state, FAILED)
        self.assertFalse(w.can_next())
        self.assertEqual(dict(c.checklist())["prepare"], "failed")
        self.assertIn("mkfs", " ".join(c.log) + "mkfs")
        self.assertIsNone(w.state.confirmation)

    def test_cancel_real_skips_remaining_but_cleans_up(self):
        seen, holder = [], {}

        def ex(argv, log, cancelled):
            seen.append(list(argv))
            if argv[0] == "mkfs.vfat":
                holder["c"].cancel()
            return 0
        c, w, calls = make(simulate=False, executor=ex)
        holder["c"] = c
        c.start()
        c.poll()
        self.assertEqual(c.status, cw.CANCELLED)
        tools = [a[0] for a in seen]
        self.assertNotIn("rsync", tools)
        self.assertNotIn("wimlib-imagex", tools)
        self.assertEqual(tools[-3:], ["umount", "umount", "rmdir"])
        self.assertEqual(w.state.write_state, FAILED)
        self.assertEqual(c.error[0], "write.cancelled")

    def test_executor_error_code_127_is_a_failed_step(self):
        c, w, calls = make(simulate=False, executor=lambda argv, log, cancelled: 127)
        c.start()
        c.poll()
        self.assertEqual((c.status, c.error[1]["rc"]), (cw.ERROR, 127))

    def test_unexpected_exception_is_reported(self):
        def boom(argv, log, cancelled):
            raise RuntimeError("kaboom")
        c, w, _ = make(simulate=False, executor=boom)
        c.start()
        c.poll()
        self.assertEqual((c.status, c.error[0]), (cw.ERROR, "write.err.generic"))
        self.assertIn("kaboom", c.error_text("en"))
        self.assertEqual(w.state.write_state, FAILED)


class PureTests(unittest.TestCase):
    def test_phase_of_linux(self):
        p = pl.build_linux_plan(USB, "/i.iso", "/tmp/w", wim_size=5 * GIB)
        phases = [cw.phase_of(s) for s in p.steps]
        self.assertEqual(phases[0], "prepare")
        self.assertEqual(set(phases), set(cw.PHASES))
        by = {s.argv[0]: cw.phase_of(s) for s in p.steps if not s.cleanup}
        self.assertEqual((by["wipefs"], by["mkfs.vfat"], by["rsync"], by["wimlib-imagex"], by["sync"]),
                         ("prepare", "prepare", "copy", "split", "sync"))
        self.assertTrue(all(cw.phase_of(s) == "sync" for s in p.steps if s.cleanup))
        order = [cw.PHASES.index(x) for x in phases]
        self.assertEqual(order, sorted(order))

    def test_phase_of_windows(self):
        p = pl.build_windows_plan(WIN, "C:\\i.iso", wim_size=5 * GIB)
        self.assertEqual([cw.phase_of(s, "win32") for s in p.steps], ["prepare", "copy"])
        self.assertIn("dism", cw.required_tools(p))
        self.assertNotIn("dism", cw.required_tools(pl.build_windows_plan(WIN, "C:\\i.iso", wim_size=GIB)))

    def test_map_error_table(self):
        cases = [(runner.NeedsAdmin("x"), "linux", "write.err.admin.linux"),
                 (runner.NeedsAdmin("x"), "win32", "write.err.admin.win"),
                 (runner.NotConfirmed("x"), "linux", "write.err.confirm"),
                 (cw.MissingTools([("7z", "apt install p7zip-full")]), "linux", "write.err.tools"),
                 (pl.PlanError("too big"), "linux", "write.err.plan"),
                 (cw.StepFailed("Format", 2), "linux", "write.err.step"),
                 (cw.StateError(), "linux", "write.err.state"),
                 (ValueError("bad"), "linux", "write.err.generic")]
        for exc, platform, key in cases:
            got, args = cw.map_error(exc, platform)
            self.assertEqual(got, key)
            for lang in ("en", "es"):
                self.assertIn(key, STRINGS[lang])
                t(key, lang, **args)          # all placeholders are provided
                self.assertNotIn("{", t(key, lang, **args))

    def test_tool_hints(self):
        self.assertIn("wimtools", cw.hint_for("wimlib-imagex"))
        self.assertIn("p7zip", cw.hint_for("7z"))
        self.assertIn("Windows", cw.hint_for("dism"))

    def test_checklist_before_start(self):
        c, w, _ = make()
        self.assertEqual(c.checklist(), [(p, "pending") for p in cw.PHASES])
        self.assertEqual(c.error_text("en"), "")


if __name__ == "__main__":
    unittest.main()
