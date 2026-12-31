"""Execute a plan. SIMULATION is the default: commands are only recorded.

Real execution needs ALL of: execute=True, no WINDOWS_USB_FORGE_SIMULATE=1 in the
environment, a typed Confirmation for this exact device, and root/admin rights.
The tool never elevates by itself.
"""
import os
import sys

ENV_VAR = "WINDOWS_USB_FORGE_SIMULATE"


class NeedsAdmin(Exception):
    pass


class NotConfirmed(Exception):
    pass


def env_forces_simulation(env=None):
    env = os.environ if env is None else env
    return str(env.get(ENV_VAR, "")).strip().lower() in ("1", "true", "yes", "on")


def is_admin(platform=None, geteuid=None, win_check=None):
    platform = platform or sys.platform
    if platform.startswith("win"):
        if win_check is None:
            def win_check():
                import ctypes
                return bool(ctypes.windll.shell32.IsUserAnAdmin())
        try:
            return bool(win_check())
        except Exception:
            return False
    geteuid = geteuid or getattr(os, "geteuid", None)
    return bool(geteuid and geteuid() == 0)


class RunResult(object):
    def __init__(self, simulated):
        self.simulated, self.records, self.ok = simulated, [], True

    def add(self, step, rc, status):
        self.records.append({"text": step.text, "argv": step.argv, "rc": rc, "status": status})


def _default_executor(argv):
    import subprocess
    return subprocess.call(argv)


class Runner(object):
    def __init__(self, execute=False, env=None, executor=None, platform=None, admin_check=None):
        self.simulated = (not execute) or env_forces_simulation(env)
        self.executor = executor or _default_executor
        self.platform = platform or sys.platform
        self.admin_check = admin_check or (lambda: is_admin(self.platform))

    def run(self, plan, confirmation=None, log=None):
        res = RunResult(self.simulated)
        log = log or (lambda msg: None)
        if self.simulated:
            for s in plan.steps:
                res.add(s, None, "simulated")
                log("[simulated] " + " ".join(s.argv))
            return res
        from .confirm import expected_token
        if confirmation is None or confirmation.token != expected_token(plan.device):
            raise NotConfirmed("typed confirmation for this device is required")
        if not self.admin_check():
            raise NeedsAdmin("administrator/root rights are required")
        failed = False
        for s in plan.steps:
            if failed and not s.cleanup:
                res.add(s, None, "skipped")
                continue
            log("[run] " + s.text)
            try:
                rc = self.executor(s.argv)
            except OSError:
                rc = 127
            res.add(s, rc, "ok" if rc == 0 else "failed")
            if rc != 0 and not s.cleanup:
                failed, res.ok = True, False
        return res
