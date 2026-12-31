"""Pure-Python wizard logic for the GUI (no tkinter): steps, state, gating, progress model."""
from dataclasses import dataclass, field
from typing import Any, List, Optional

from . import runner, verify
from .confirm import ConfirmError, confirm_typed

STEPS = ("welcome", "readiness", "iso", "usb", "write", "done")
STEP_ICONS = {"welcome": "window", "readiness": "chip", "iso": "download", "usb": "usb",
              "write": "hammer", "done": "check"}

IDLE, RUNNING, FINISHED, FAILED = "idle", "running", "done", "failed"


def simulation_locked(env=None):
    """True when WINDOWS_USB_FORGE_SIMULATE forces simulation ON (the GUI cannot turn it off)."""
    return runner.env_forces_simulation(env)


@dataclass
class WizardState:
    version: Optional[str] = None          # "11" / "10"
    run_readiness: bool = False
    lang: str = "en"
    simulate: bool = True
    readiness: Any = None                  # readiness.Report
    iso_path: Optional[str] = None
    computed_hash: Optional[str] = None
    hash_text: str = ""
    hash_invalid: bool = False
    allow_unverified: bool = False
    iso_report: Any = None                 # isoinfo.IsoReport
    devices: List[Any] = field(default_factory=list)
    device: Any = None
    confirmation: Any = None               # confirm.Confirmation
    write_state: str = IDLE
    write_total: int = 0
    write_done: int = 0
    write_partial: float = 0.0
    write_text: str = ""
    write_simulated: bool = True           # was the last/current run a simulation?


class WizardController(object):
    def __init__(self, env=None, state=None):
        self.env = env
        self.state = state or WizardState()
        self.state.simulate = True if simulation_locked(env) else self.state.simulate
        self.index = 0

    # -- navigation -------------------------------------------------------
    def visible_steps(self):
        s = self.state
        return [k for k in STEPS if k != "readiness" or s.run_readiness]

    @property
    def step(self):
        return self.visible_steps()[self.index]

    def _sync(self):
        self.index = min(self.index, len(self.visible_steps()) - 1)

    def done_steps(self):
        return self.visible_steps()[:self.index]

    def can_next(self):
        s, step = self.state, self.step
        if step == "welcome":
            return s.version in ("10", "11")
        if step == "readiness":
            return True  # informational page: never blocks the wizard
        if step == "iso":
            return self.iso_ready()
        if step == "usb":
            return s.device is not None and s.confirmation is not None
        if step == "write":
            return s.write_state == FINISHED
        return False

    def can_back(self):
        return self.index > 0 and self.step != "done" and self.state.write_state != RUNNING

    def next(self):
        if not self.can_next():
            return False
        self.index += 1
        return True

    def back(self):
        if not self.can_back():
            return False
        if self.step == "write":
            self.reset_write()
        self.index -= 1
        return True

    def set_readiness_check(self, on):
        self.state.run_readiness = bool(on)
        if not on:
            self.state.readiness = None
        self._sync()

    # -- simulation flag --------------------------------------------------
    @property
    def simulation_locked(self):
        return simulation_locked(self.env)

    def set_simulate(self, value):
        """Returns the resulting value. The environment lock keeps it ON."""
        self.state.simulate = True if (self.simulation_locked or value) else False
        return self.state.simulate

    # -- ISO step ---------------------------------------------------------
    def set_version(self, version):
        if str(version) not in ("10", "11"):
            raise ValueError("version must be 10 or 11")
        self.state.version = str(version)

    def set_iso(self, path):
        s = self.state
        s.iso_path, s.computed_hash, s.iso_report, s.allow_unverified = path or None, None, None, False
        self.invalidate_device()

    def set_computed_hash(self, h):
        self.state.computed_hash = h

    def set_hash_text(self, text):
        self.state.hash_text = text or ""
        self.state.hash_invalid = False
        if self.state.hash_text.strip():
            try:
                verify.normalize_hash(self.state.hash_text)
            except ValueError:
                self.state.hash_invalid = True

    def set_allow_unverified(self, on):
        self.state.allow_unverified = bool(on)

    def set_iso_report(self, report):
        self.state.iso_report = report

    def hash_state(self):
        """verify.MATCH / MISMATCH / NOT_COMPARED (no hash typed, bad text, or file not hashed yet)."""
        s = self.state
        if not s.computed_hash or not s.hash_text.strip() or s.hash_invalid:
            return verify.NOT_COMPARED
        return verify.compare(s.computed_hash, s.hash_text)

    def split_notice(self):
        r = self.state.iso_report
        return bool(r is not None and r.wim_too_big_for_fat32)

    def iso_ready(self):
        s = self.state
        if s.iso_path is None or s.computed_hash is None:
            return False
        if s.iso_report is None or s.iso_report.is_windows is not True:
            return False
        h = self.hash_state()
        if h == verify.MISMATCH:
            return False
        if h == verify.MATCH:
            return True
        return s.allow_unverified and not s.hash_invalid

    # -- USB step ---------------------------------------------------------
    def set_devices(self, devs):
        self.state.devices = list(devs)
        if self.state.device not in self.state.devices:
            self.invalidate_device(clear_device=True)

    def select_device(self, dev):
        if dev not in self.state.devices:
            raise ValueError("device was not offered")
        if dev is not self.state.device:
            self.state.device, self.state.confirmation = dev, None

    def invalidate_device(self, clear_device=False):
        self.state.confirmation = None
        if clear_device:
            self.state.device = None

    def confirm_device(self, typed):
        """True when the exact device id was typed for the selected device."""
        s = self.state
        if s.device is None:
            return False
        try:
            s.confirmation = confirm_typed(s.device, typed)
        except ConfirmError:
            s.confirmation = None
        return s.confirmation is not None

    # -- write progress model ---------------------------------------------
    def reset_write(self):
        s = self.state
        s.write_state, s.write_total, s.write_done, s.write_partial, s.write_text = IDLE, 0, 0, 0.0, ""

    def begin_write(self, total_steps):
        if self.state.confirmation is None or total_steps < 1:
            raise ValueError("write needs a typed confirmation and at least one step")
        self.reset_write()
        self.state.write_state, self.state.write_total = RUNNING, int(total_steps)

    def step_progress(self, text, partial=0.0):
        self.state.write_text, self.state.write_partial = text, min(1.0, max(0.0, partial))

    def step_done(self):
        s = self.state
        s.write_done, s.write_partial = min(s.write_total, s.write_done + 1), 0.0
        if s.write_done >= s.write_total and s.write_state == RUNNING:
            s.write_state = FINISHED

    def fail_write(self, text=""):
        self.state.write_state, self.state.write_text = FAILED, text

    def progress_fraction(self):
        s = self.state
        if s.write_total <= 0:
            return 0.0
        if s.write_state == FINISHED:
            return 1.0
        return min(1.0, (s.write_done + s.write_partial) / float(s.write_total))
