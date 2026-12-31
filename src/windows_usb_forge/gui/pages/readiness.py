"""PC check page: report cards (pass / warn / fail) with plain-language fixes. Informational."""
import tkinter as tk

from ..app import Page
from ..ctl_readiness import ERROR, RUNNING, ReadinessController
from ..theme import COLORS as C, font, status_color
from ..widgets import AnimatedProgressBar, RoundedButton, StatusChip

POLL_MS = 100


class ReadinessPage(Page):
    def build(self):
        self.ctl = self.app.services.setdefault("readiness", ReadinessController(self.app.controller))
        self.title_block(self.tr("rpage.title"), self.tr("rpage.subtitle"))
        for key, col in (("rpage.note_machine", "warn"), ("rpage.note_nobypass", "muted")):
            tk.Label(self, text=self.tr(key), bg=C["bg"], fg=status_color(col), font=font(10, "bold"),
                     anchor="w", justify="left", wraplength=740).pack(fill="x", padx=36, pady=(0, 2))
        bar = tk.Frame(self, bg=C["bg"])
        bar.pack(fill="x", padx=36, pady=(6, 6))
        self.rerun = RoundedButton(bar, self.tr("rpage.rerun"), self.run, width=150, height=34)
        self.rerun.pack(side="left")
        self.busy = AnimatedProgressBar(bar, width=200, height=10)
        self.status = tk.Label(bar, text="", bg=C["bg"], fg=C["muted"], font=font(10), anchor="w")
        self.status.pack(side="left", padx=12)
        self.body = self._scroll_area()
        tk.Label(self, text=self.tr("rpage.skip"), bg=C["bg"], fg=C["muted"], font=font(10), anchor="w").pack(
            fill="x", padx=36, pady=(4, 8), side="bottom")
        self._pulse = 0.0
        self.render()
        self._tick_job = self.after(POLL_MS, self._tick)

    def _scroll_area(self):
        """Scrollable frame: the cards plus their fixes can be taller than the window."""
        holder = tk.Frame(self, bg=C["bg"])
        holder.pack(fill="both", expand=True, padx=36)
        cv = tk.Canvas(holder, bg=C["bg"], highlightthickness=0, bd=0)
        sb = tk.Scrollbar(holder, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(cv, bg=C["bg"])
        win = cv.create_window(0, 0, window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(win, width=e.width))
        for widget in (cv, inner):
            widget.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
            widget.bind("<Button-4>", lambda e: cv.yview_scroll(-1, "units"))
            widget.bind("<Button-5>", lambda e: cv.yview_scroll(1, "units"))
        self.canvas = cv
        return inner

    def destroy(self):
        job = getattr(self, "_tick_job", None)
        if job:
            self.after_cancel(job)
        tk.Frame.destroy(self)

    def on_show(self):
        self.ctl.auto_start()
        self.render()

    def run(self):
        self.ctl.start()
        self.render()

    def _tick(self):
        if self.ctl.poll():
            self.render()
        if self.ctl.status == RUNNING:  # indeterminate sweep while the worker reads the machine
            self._pulse = (self._pulse + 0.06) % 2.0
            self.busy.set(self._pulse if self._pulse <= 1.0 else 2.0 - self._pulse)
        self._tick_job = self.after(POLL_MS, self._tick)

    def render(self):
        lang = self.state.lang
        for w in self.body.winfo_children():
            w.destroy()
        running = self.ctl.status == RUNNING
        self.rerun.set_enabled(not running)
        if running:
            self.busy.pack(side="left", padx=(12, 0))
        else:
            self.busy.pack_forget()
        text = self.tr("rpage.running") if running else self.tr("rpage.error", err=self.ctl.error) \
            if self.ctl.status == ERROR else self.ctl.summary(lang)
        self.status.configure(text=text, fg=status_color("fail" if self.ctl.status == ERROR else "muted"),
                              wraplength=600, justify="left")
        for item in self.ctl.cards(lang):
            row = tk.Frame(self.body, bg=C["card"], highlightbackground=C["border"], highlightthickness=1)
            row.pack(fill="x", pady=2)
            row.columnconfigure(2, weight=1)
            StatusChip(row, self.tr("chip." + item["status"]), item["status"], width=100, height=24).grid(
                row=0, column=0, padx=10, pady=6, sticky="nw")
            tk.Label(row, text=item["label"], bg=C["card"], fg=C["text"], font=font(11, "bold"), anchor="w",
                     width=20).grid(row=0, column=1, sticky="nw", pady=6)
            tk.Label(row, text=item["detail"], bg=C["card"], fg=C["muted"], font=font(10), anchor="w",
                     justify="left", wraplength=400).grid(row=0, column=2, sticky="nw", pady=7, padx=(0, 8))
            if item["fix"] and item["status"] != "pass":
                tk.Label(row, text=self.tr("rpage.fix", fix=item["fix"]), bg=C["card"], fg=C["accent2"],
                         font=font(10), anchor="w", justify="left", wraplength=560).grid(
                    row=1, column=1, columnspan=2, sticky="nw", pady=(0, 6))
        self.app.refresh()
