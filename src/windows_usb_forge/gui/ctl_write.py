"""Controller of the Create page (no tkinter): runs the plan through runner.Runner in a worker thread.

SIMULATION is the default. A real write needs ALL of: the simulation switch OFF, no
WINDOWS_USB_FORGE_SIMULATE=1 in the environment, the typed confirmation in the wizard state, the
required tools and root/administrator rights. The tool never elevates itself: missing rights are
reported with instructions. In simulation nothing is executed: no subprocess, no device opened and
the executor is replaced by one that fails loudly if it is ever called.
"""
import math
import os
import shutil
import sys
import tempfile
import time

from .. import plan as planmod
from .. import runner
from ..wizard import FINISHED, RUNNING
from ..wizard import IDLE as WIZ_IDLE
from .jobs import Mailbox, spawn_thread

IDLE, WORKING, DONE, ERROR, CANCELLED = "idle", "working", "done", "error", "cancelled"
PHASES = ("prepare", "copy", "split", "sync")
SIM_WORKDIR = "/tmp/windows-usb-forge-work"      # only ever printed in simulation, never created
EXTRA_HINTS = {
    "dism": "DISM is built into Windows (System32\\Dism.exe). If it cannot be found, run this tool from a "
            "normal Windows session or install the Deployment Tools of the Windows ADK.",
    "powershell": "Windows PowerShell 5.1 or newer is part of Windows.",
}
CANCEL_RC = 130
PREPARE_TOOLS = ("wipefs", "parted", "partprobe", "mkfs.vfat")


def hint_for(tool):
    return EXTRA_HINTS.get(tool) or planmod.INSTALL_TOOLS.get(tool, "")


def phase_of(step, platform="linux"):
    """Checklist phase of a plan step: prepare disk / copy files / split install.wim / sync."""
    tool = step.argv[0]
    if platform.startswith("win"):
        return "prepare" if step.destructive else "copy"
    if step.cleanup:
        return "sync"
    if tool in PREPARE_TOOLS or tool == "umount":
        return "prepare"
    if tool == "wimlib-imagex":
        return "split"
    if tool == "sync":
        return "sync"
    return "copy"


def required_tools(plan):
    tools = list(plan.tools)
    if plan.platform.startswith("win") and plan.split and "dism" not in tools:
        tools.append("dism")   # the Windows plan calls it inside its PowerShell script
    return tools


def map_error(exc, platform=None):
    """Exception (or ('step', text, rc)) -> (message key, format args). Pure; the page translates."""
    platform = platform or sys.platform
    if isinstance(exc, runner.NeedsAdmin):
        return ("write.err.admin.win" if platform.startswith("win") else "write.err.admin.linux"), {}
    if isinstance(exc, runner.NotConfirmed):
        return "write.err.confirm", {}
    if isinstance(exc, MissingTools):
        return "write.err.tools", {"tools": "\n".join(
            "- %s: %s" % (t, h) if h else "- %s" % t for t, h in exc.tools)}
    if isinstance(exc, planmod.PlanError):
        return "write.err.plan", {"err": str(exc)}
    if isinstance(exc, StepFailed):
        return "write.err.step", {"step": exc.text, "rc": exc.rc}
    if isinstance(exc, StateError):
        return "write.err.state", {}
    return "write.err.generic", {"err": str(exc) or exc.__class__.__name__}


class MissingTools(Exception):
    def __init__(self, tools):
        Exception.__init__(self, "missing tools: " + ", ".join(t for t, _ in tools))
        self.tools = list(tools)   # [(tool, install hint)]


class StepFailed(Exception):
    def __init__(self, text, rc):
        Exception.__init__(self, "step failed: %s (rc=%s)" % (text, rc))
        self.text, self.rc = text, rc


class StateError(Exception):
    pass


class WriteController(object):
    def __init__(self, wizard, platform=None, env=None, which=None, executor=None, admin_check=None,
                 spawn=None, mkdtemp=None, delay=0.4, sleep=None, clock=None, use_7z=False):
        """Everything with a side effect is injectable. `executor(argv) -> rc` runs a REAL command and is
        only reachable when a real write was authorised; `delay` paces the simulated steps."""
        self.wizard = wizard
        self.platform = platform or sys.platform
        self.env, self.use_7z = env, use_7z
        self.which = which or shutil.which
        self.executor = executor           # None -> _popen_executor (real writes only)
        self.admin_check = admin_check or (lambda: runner.is_admin(self.platform))
        self.spawn = spawn or spawn_thread
        self.mkdtemp = mkdtemp or (lambda: tempfile.mkdtemp(prefix="windows-usb-forge-"))
        self.delay, self.sleep, self.clock = delay, sleep or time.sleep, clock or time.time
        self.status, self.error = IDLE, None      # error: (message key, args)
        self.plan, self.real, self.cancelling = None, False, False
        self.warnings, self.log, self.statuses, self.current = [], [], [], None
        self.result = None
        self._cancel, self._job, self._mail = False, 0, Mailbox()
        self._step_started, self._index = None, {}
        self._popen = None

    # -- decisions ------------------------------------------------------------
    def is_real(self):
        s = self.wizard.state
        return (not s.simulate) and (not runner.env_forces_simulation(self.env)) and s.confirmation is not None

    @property
    def running(self):
        return self.status == WORKING

    # -- start ------------------------------------------------------------------
    def start(self):
        """Validate, build the plan and launch the worker. Returns True when a run started."""
        if self.status == WORKING or self.wizard.state.write_state == FINISHED:
            return False
        s = self.wizard.state
        self._reset_run()
        try:
            if not s.iso_path or s.device is None or s.confirmation is None:
                raise StateError()
            self.real = self.is_real()
            plan = self._build_plan(SIM_WORKDIR)
            missing = [(t, hint_for(t)) for t in required_tools(plan) if not self.which(t)]
            if self.real:
                if missing:
                    raise MissingTools(missing)
                if not self.admin_check():
                    raise runner.NeedsAdmin("administrator/root rights are required")
                if not self.platform.startswith("win"):
                    plan = self._build_plan(self.mkdtemp())
            else:
                self.warnings = missing
            self.plan = plan
            self.wizard.begin_write(len(plan.steps))
        except Exception as exc:
            self._fail_before_start(exc)
            return False
        s.write_simulated = not self.real
        self.statuses = ["pending"] * len(plan.steps)
        self._index = {id(st.argv): i for i, st in enumerate(plan.steps)}
        self.status = WORKING
        self._job += 1
        job = self._job
        if not self.real:
            self._note("SIMULATION: commands are only recorded; nothing is run and no drive is touched.")
            for tool, hint in self.warnings:
                self._note("(simulation) tool not found on this PC: %s. %s" % (tool, hint))
        self.spawn(lambda: self._work(job, plan, s.confirmation))
        return True

    def _build_plan(self, workdir):
        s = self.wizard.state
        rep = s.iso_report
        kw = {"image": getattr(rep, "install_image", None) or "wim", "wim_size": getattr(rep, "install_size", None)}
        if self.use_7z:
            kw["use_7z"] = True     # extract with 7z instead of mounting the UDF image (Linux only)
        return planmod.build_plan(self.platform, s.device, s.iso_path, workdir, **kw)

    def _reset_run(self):
        self.status, self.error, self.plan, self.real, self.cancelling = IDLE, None, None, False, False
        self.warnings, self.log, self.statuses, self.current, self.result = [], [], [], None, None
        self._cancel, self._step_started, self._popen = False, None, None

    def _fail_before_start(self, exc):
        self.status = ERROR
        self.error = map_error(exc, self.platform)
        self.wizard.reset_write()

    def reset(self):
        """Forget a finished/failed run (job is abandoned). Never interrupts anything real: see cancel()."""
        if self.status == WORKING:
            return False
        self._job += 1
        self._reset_run()
        return True

    def sync(self):
        """On page show: clear a stale result after the wizard went Back."""
        if self.status != WORKING and self.wizard.state.write_state == WIZ_IDLE and self.status != IDLE:
            self.reset()

    # -- worker thread (never touches wizard state or widgets) -----------------
    def _put(self, kind, job, payload=None):
        self._mail.put(kind, job, payload)

    def _note(self, line):
        self.log.append(line)

    def _cancelled(self, job):
        return self._cancel or job != self._job

    def _work(self, job, plan, confirmation):
        try:
            if self.real:
                res = self._run_real(job, plan, confirmation)
            else:
                res = self._run_simulated(job, plan)
            self._put("finished", job, res)
        except Exception as exc:
            self._put("error", job, exc)

    def _run_simulated(self, job, plan):
        def forbidden(argv):
            raise AssertionError("simulation must never execute: %r" % (argv,))
        rn = runner.Runner(execute=False, env=self.env, executor=forbidden, platform=self.platform)
        if not rn.simulated:    # cannot happen: execute=False
            raise AssertionError("runner is not simulating")
        total = runner.RunResult(True)
        for i, st in enumerate(plan.steps):
            if self._cancelled(job):
                break
            self._put("start", job, i)
            self._nap(job)
            one = planmod.Plan(plan.platform, plan.device, plan.iso, [st], plan.split)
            part = rn.run(one, log=lambda m: self._put("log", job, m))
            total.records += part.records
            self._put("end", job, (i, 0))
        return total

    def _nap(self, job):
        left = self.delay
        while left > 0 and not self._cancelled(job):
            self.sleep(min(0.05, left))
            left -= 0.05

    def _run_real(self, job, plan, confirmation):
        cleanup = {id(st.argv) for st in plan.steps if st.cleanup}
        run_one = self.executor or self._popen_executor

        def executor(argv):
            i = self._index.get(id(argv))
            if self._cancelled(job) and id(argv) not in cleanup:
                self._put("end", job, (i, CANCEL_RC))
                return CANCEL_RC
            self._put("start", job, i)
            rc = run_one(argv, lambda line: self._put("log", job, line),
                         lambda: self._cancelled(job) and id(argv) not in cleanup)
            self._put("end", job, (i, rc))
            return rc
        rn = runner.Runner(execute=True, env=self.env, executor=executor, platform=self.platform,
                           admin_check=self.admin_check)
        if rn.simulated:     # the environment forced simulation after all: never run for real
            return self._run_simulated(job, plan)
        return rn.run(plan, confirmation, log=lambda m: self._put("log", job, m))

    def _popen_executor(self, argv, log, cancelled):
        """Run one REAL command, streaming its output; terminate it when cancelled."""
        import subprocess
        import threading
        try:
            p = subprocess.Popen(list(argv), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 universal_newlines=True, errors="replace")
        except OSError as exc:
            log("[error] %s: %s" % (argv[0], exc))
            return 127

        def pump():
            for line in p.stdout:
                log(line.rstrip())
        th = threading.Thread(target=pump, daemon=True)
        th.start()
        while p.poll() is None:
            if cancelled():
                p.terminate()
                try:
                    p.wait(10)
                except Exception:
                    p.kill()
                break
            time.sleep(0.1)
        th.join(2)
        return p.returncode if p.returncode is not None else CANCEL_RC

    # -- UI thread ----------------------------------------------------------------
    def cancel(self):
        if self.status == WORKING and not self._cancel:
            self._cancel = self.cancelling = True
            return True
        return False

    def poll(self):
        """Apply worker events to the wizard progress model. True if anything changed."""
        changed = False
        for kind, job, payload in self._mail.drain():
            if job != self._job:
                continue
            changed = True
            w = self.wizard
            if kind == "log":
                self.log.append(payload)
            elif kind == "start":
                self.current, self._step_started = payload, self.clock()
                self.statuses[payload] = "running"
                w.step_progress(self.plan.steps[payload].text, 0.0)
            elif kind == "end":
                i, rc = payload
                if rc == 0:
                    self.statuses[i] = "ok"
                    w.step_done()
                else:
                    self.statuses[i] = "skipped" if rc == CANCEL_RC else "failed"
                self.current, self._step_started = None, None
            elif kind == "finished":
                self._finish(payload)
            else:
                self._abort(payload)
        return changed

    def _finish(self, res):
        self.result = res
        w = self.wizard
        failed = [r for r in res.records if r["status"] == "failed" and r["rc"] != CANCEL_RC]
        if self.real:
            w.invalidate_device()   # a typed confirmation is good for ONE real run only
        if w.state.write_state == FINISHED:
            self.status = DONE
            self._note("Done.")
        elif self._cancel:
            self.status, self.cancelling = CANCELLED, False
            self.error = ("write.cancelled", {})
            w.fail_write(self.error[0])
            self._note("Cancelled by the user.")
        elif failed:
            self.status = ERROR
            self.error = map_error(StepFailed(failed[0]["text"], failed[0]["rc"]), self.platform)
            w.fail_write(self.error[0])
        else:   # no record failed but not every step completed: never claim success
            self.status, self.error = ERROR, map_error(RuntimeError("the run ended early"), self.platform)
            w.fail_write(self.error[0])

    def _abort(self, exc):
        self.status, self.cancelling = ERROR, False
        self.error = map_error(exc, self.platform)
        if self.real:
            self.wizard.invalidate_device()
        self.wizard.fail_write(self.error[0])
        self._note("[error] %s" % exc)

    def tick(self, now=None):
        """Visual creep inside the running step (steps give no real percentage). Returns the fraction."""
        if self._step_started is not None and self.wizard.state.write_state == RUNNING:
            el = max(0.0, (now if now is not None else self.clock()) - self._step_started)
            cur = self.plan.steps[self.current].text if self.plan and self.current is not None else ""
            self.wizard.step_progress(cur, 0.9 * (1.0 - math.exp(-el / 6.0)))
        return self.fraction()

    # -- what the page shows --------------------------------------------------------
    def fraction(self):
        return self.wizard.progress_fraction()

    def checklist(self):
        """[(phase, status)] with status pending / active / done / skipped / failed."""
        plan = self.plan
        if plan is None:
            return [(p, "pending") for p in PHASES]
        groups = {p: [] for p in PHASES}
        for i, st in enumerate(plan.steps):
            groups[phase_of(st, plan.platform)].append(i)
        got = {}
        for p, idx in groups.items():
            sts = [self.statuses[i] if i < len(self.statuses) else "pending" for i in idx]
            if not idx:
                continue
            if "failed" in sts:
                got[p] = "failed"
            elif all(x == "ok" for x in sts):
                got[p] = "done"
            elif "running" in sts or "ok" in sts:
                got[p] = "active"
            else:
                got[p] = "pending"
        if plan.platform.startswith("win"):
            # one PowerShell step copies AND splits; there is no separate sync step
            got["split"] = got["sync"] = got["copy"]
        if not plan.split:
            got["split"] = "skipped"
        return [(p, got.get(p, "pending")) for p in PHASES]

    def current_text(self):
        return self.wizard.state.write_text

    def error_text(self, lang):
        from ..i18n import t
        if not self.error:
            return ""
        key, args = self.error
        return t(key, lang, **args)
