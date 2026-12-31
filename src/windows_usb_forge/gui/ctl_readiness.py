"""Controller of the PC check page (no tkinter). Collects facts in a worker thread."""
from .. import collectors, readiness
from .jobs import Mailbox, spawn_thread

IDLE, RUNNING, DONE, ERROR = "idle", "running", "done", "error"


class ReadinessController(object):
    def __init__(self, wizard, collect=None, spawn=None):
        """collect() -> facts dict. Default reads this PC; tests inject a fake (no real commands)."""
        self.wizard = wizard
        self.collect = collect or collectors.collect
        self.spawn = spawn or spawn_thread
        self.status, self.error = IDLE, ""
        self._mail = Mailbox()

    def start(self):
        """Begin a check unless one is running. Returns True when a job was started."""
        if self.status == RUNNING:
            return False
        self.status, self.error = RUNNING, ""

        def job():
            try:
                self._mail.put("report", readiness.evaluate(self.collect()))
            except Exception as exc:  # collectors read OS state; never crash the UI
                self._mail.put("error", str(exc) or exc.__class__.__name__)
        self.spawn(job)
        return True

    def poll(self):
        """UI thread: apply finished work. Returns True if anything changed."""
        changed = False
        for kind, payload in self._mail.drain():
            changed = True
            if kind == "report":
                self.wizard.state.readiness, self.status = payload, DONE
            else:
                self.wizard.state.readiness, self.status, self.error = None, ERROR, payload
        return changed

    def auto_start(self):
        """First visit: run once; later visits keep the existing report."""
        if self.status == IDLE and self.wizard.state.readiness is None:
            return self.start()
        return False

    def cards(self, lang):
        """[{id,status,label,detail,fix}] for the report, or []."""
        rep = self.wizard.state.readiness
        return rep.to_dict(lang)["items"] if rep is not None else []

    def summary(self, lang):
        rep = self.wizard.state.readiness
        return rep.to_dict(lang)["summary"] if rep is not None else ""
