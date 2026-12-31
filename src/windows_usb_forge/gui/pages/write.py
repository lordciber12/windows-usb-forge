"""Create page: runs the plan in a worker thread, animated progress, step checklist, log, Cancel."""
import tkinter as tk

from ..app import Page
from ..ctl_write import CANCELLED, DONE, ERROR, PHASES, WORKING, WriteController
from ..icons import draw
from ..theme import COLORS as C, font
from ..widgets import Animated, AnimatedProgressBar, RoundedButton

POLL_MS = 60
MARK = {"pending": C["border"], "active": C["accent"], "done": C["ok"], "failed": C["bad"], "skipped": C["muted"]}


class StepMark(Animated):
    """Round checklist marker: ring (pending), pulsing dot (active), check (done), cross (failed), dash."""

    def __init__(self, parent, size=24):
        Animated.__init__(self, parent, width=size, height=size, bg=parent.cget("bg"))
        self.size, self.status, self._phase = size, "pending", 0.0
        self.set("pending")

    def set(self, status, phase=0.0):
        self.status, self._phase = status, phase
        self.delete("all")
        s, col = self.size, MARK.get(status, C["border"])
        if status == "done":
            self.create_oval(2, 2, s - 2, s - 2, fill=col, outline="")
            draw(self, "check", s / 2.0, s / 2.0, s * 0.6, C["bg"])
        elif status == "failed":
            self.create_oval(2, 2, s - 2, s - 2, fill=col, outline="")
            self.create_text(s / 2.0, s / 2.0, text="!", fill=C["bg"], font=font(11, "bold"))
        elif status == "active":
            r = 3 + 3 * abs(phase - 0.5) * 2
            self.create_oval(2, 2, s - 2, s - 2, outline=col, width=2)
            self.create_oval(s / 2.0 - r, s / 2.0 - r, s / 2.0 + r, s / 2.0 + r, fill=col, outline="")
        elif status == "skipped":
            self.create_oval(2, 2, s - 2, s - 2, outline=col, width=2)
            self.create_line(7, s / 2.0, s - 7, s / 2.0, fill=col, width=2)
        else:
            self.create_oval(2, 2, s - 2, s - 2, outline=col, width=2)


class WritePage(Page):
    def build(self):
        self.ctl = self.app.services.setdefault("write", WriteController(self.app.controller))
        self._log_shown, self._pulse, self._last = 0, 0.0, None
        self.title_block(self.tr("write.title"), self.tr("write.subtitle"))
        self.mode = tk.Label(self, text="", bg=C["bg"], font=font(11, "bold"), anchor="w", justify="left",
                             wraplength=740)
        self.mode.pack(fill="x", padx=36, pady=(0, 6))
        row = tk.Frame(self, bg=C["bg"])
        row.pack(fill="x", padx=36, pady=(2, 4))
        self.bar = AnimatedProgressBar(row, width=520, height=16)
        self.bar.pack(side="left")
        self.pct = tk.Label(row, text="0%", bg=C["bg"], fg=C["text"], font=font(11, "bold"), width=5)
        self.pct.pack(side="left", padx=8)
        self.start_btn = RoundedButton(row, self.tr("write.start"), self.start, primary=True, width=120, height=34)
        self.cancel_btn = RoundedButton(row, self.tr("write.cancel"), self.cancel, width=120, height=34)
        self.step_label = tk.Label(self, text="", bg=C["bg"], fg=C["muted"], font=font(10), anchor="w",
                                   wraplength=740, justify="left")
        self.step_label.pack(fill="x", padx=36)
        self.error = tk.Label(self, text="", bg=C["bg"], fg=C["bad"], font=font(10, "bold"), anchor="w",
                              justify="left", wraplength=740)
        self.error.pack(fill="x", padx=36, pady=(4, 0))
        self.checks = {}
        box = tk.Frame(self, bg=C["card"], highlightbackground=C["border"], highlightthickness=1)
        box.pack(fill="x", padx=36, pady=8)
        for ph in PHASES:
            line = tk.Frame(box, bg=C["card"])
            line.pack(fill="x", padx=12, pady=3)
            mark = StepMark(line)
            mark.configure(bg=C["card"])
            mark.pack(side="left")
            lbl = tk.Label(line, text=self.tr("write.phase." + ph), bg=C["card"], fg=C["text"], font=font(11),
                           anchor="w")
            lbl.pack(side="left", padx=10)
            self.checks[ph] = (mark, lbl)
        tk.Label(self, text=self.tr("write.log"), bg=C["bg"], fg=C["muted"], font=font(10), anchor="w").pack(
            fill="x", padx=36)
        logbox = tk.Frame(self, bg=C["bg"])
        logbox.pack(fill="both", expand=True, padx=36, pady=(2, 6))
        sb = tk.Scrollbar(logbox, orient="vertical")
        self.log = tk.Text(logbox, height=6, bg=C["panel"], fg=C["muted"], font=("Courier", 9), relief="flat",
                           highlightthickness=1, highlightbackground=C["border"], wrap="none", state="disabled",
                           yscrollcommand=sb.set)
        sb.configure(command=self.log.yview)
        sb.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self._tick_job = self.after(POLL_MS, self._tick)
        self.render()

    def destroy(self):
        job = getattr(self, "_tick_job", None)
        if job:
            self.after_cancel(job)
        tk.Frame.destroy(self)

    def on_show(self):
        self.ctl.sync()
        self.render()

    # -- actions -------------------------------------------------------------------
    def start(self):
        self.ctl.start()
        self.render()

    def cancel(self):
        self.ctl.cancel()
        self.render()

    def _tick(self):
        changed = self.ctl.poll()
        if self.ctl.status == WORKING:
            self.ctl.tick()
            self._pulse = (self._pulse + 0.05) % 1.0
            self.render(light=not changed)
        elif changed:
            self.render()
        self._tick_job = self.after(POLL_MS, self._tick)

    # -- drawing ------------------------------------------------------------------------
    def render(self, light=False):
        ctl = self.ctl
        sim = (not ctl.real) if ctl.plan is not None else not ctl.is_real()
        self.mode.configure(text=self.tr("write.mode_sim" if sim else "write.mode_real"),
                            fg=C["warn"] if sim else C["bad"])
        frac = ctl.fraction()
        self.bar.set(frac)
        self.pct.configure(text="%d%%" % int(frac * 100))
        for ph, st in ctl.checklist():
            mark, lbl = self.checks[ph]
            mark.set(st, self._pulse)
            text = self.tr("write.phase." + ph)
            if st == "skipped":
                text += " (%s)" % self.tr("write.phase.skipped")
            lbl.configure(text=text, fg=C["muted"] if st in ("pending", "skipped") else C["text"])
        self._sync_log()
        if light:
            self.step_label.configure(text=self.tr("write.working", step=ctl.current_text()) if ctl.current_text() else "")
            return
        working = ctl.status == WORKING
        self.start_btn.pack_forget()
        self.cancel_btn.pack_forget()
        if working:
            self.cancel_btn.pack(side="left")
            self.cancel_btn.set_enabled(not ctl.cancelling)
        elif ctl.status != DONE:
            self.start_btn.set_text(self.tr("write.retry" if ctl.status in (ERROR, CANCELLED) else "write.start"))
            self.start_btn.pack(side="left")
        if ctl.status == DONE:
            self.step_label.configure(text=self.tr("write.finished_sim" if not ctl.real else "write.finished_real"))
        elif working:
            self.step_label.configure(text=self.tr("write.cancelling") if ctl.cancelling else
                                      self.tr("write.working", step=ctl.current_text()) if ctl.current_text() else "")
        else:
            self.step_label.configure(text="")
        self.error.configure(text=ctl.error_text(self.state.lang) if ctl.status in (ERROR, CANCELLED) else "")
        self.app.refresh()

    def _sync_log(self):
        lines = self.ctl.log
        if len(lines) < self._log_shown:
            self.log.configure(state="normal")
            self.log.delete("1.0", "end")
            self.log.configure(state="disabled")
            self._log_shown = 0
        if len(lines) > self._log_shown:
            self.log.configure(state="normal")
            self.log.insert("end", "\n".join(lines[self._log_shown:]) + "\n")
            self.log.configure(state="disabled")
            self.log.see("end")
            self._log_shown = len(lines)
