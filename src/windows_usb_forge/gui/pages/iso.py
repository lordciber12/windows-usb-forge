"""ISO page: official Microsoft page, local file, Microsoft's SHA-256, inspection. Next is gated by the wizard."""
import tkinter as tk
from tkinter import filedialog

from ..app import Page
from ..ctl_iso import WORKING, CANCELLED, ERROR, IsoController
from ..theme import COLORS as C, font, status_color
from ..widgets import AnimatedProgressBar, RoundedButton, StatusChip

POLL_MS = 80
MIB = 1024 * 1024


class IsoPage(Page):
    def build(self):
        self.ctl = self.app.services.setdefault("iso", IsoController(self.app.controller))
        self.title_block(self.tr("iso.title"), self.tr("iso.subtitle"))
        row = tk.Frame(self, bg=C["bg"])
        row.pack(fill="x", padx=36, pady=2)
        RoundedButton(row, self.tr("iso.open_ms"), self.open_ms, icon="download", width=330, height=36).pack(side="left")
        self.opened = self._label(row, "muted", pack=False)
        self.opened.pack(side="left", padx=10)
        row = tk.Frame(self, bg=C["bg"])
        row.pack(fill="x", padx=36, pady=(10, 2))
        RoundedButton(row, self.tr("iso.pick"), self.pick, width=190, height=36).pack(side="left")
        self.fname = self._label(row, "text", pack=False)
        self.fname.pack(side="left", padx=10)
        self._label(self, "muted", text=self.tr("iso.hash_label"), pady=(10, 2))
        self.hash_var = tk.StringVar(value=self.state.hash_text)
        entry = tk.Entry(self, textvariable=self.hash_var, bg=C["card"], fg=C["text"], insertbackground=C["text"],
                         relief="flat", font=("Courier", 10), highlightthickness=1,
                         highlightbackground=C["border"], highlightcolor=C["accent"])
        entry.pack(fill="x", padx=36, ipady=5)
        self.hash_var.trace_add("write", lambda *a: self.hash_edited())
        self._label(self, "muted", text=self.tr("iso.next_hint"), side="bottom", pady=(0, 6))
        self.prog = prog = tk.Frame(self, bg=C["bg"])
        self.bar = AnimatedProgressBar(prog, width=380, height=14)
        self.cancel_btn = RoundedButton(prog, self.tr("iso.cancel"), self.cancel, width=100, height=30)
        self.prog_text = self._label(prog, "muted", pack=False)
        self.chip_row = tk.Frame(self, bg=C["bg"])
        self.chip_row.pack(fill="x", padx=36, pady=(8, 0))
        self.banner = tk.Frame(self, bg=C["bg"], highlightbackground=C["bad"], highlightthickness=1)
        self.banner_label = tk.Label(self.banner, text=self.tr("iso.banner"), bg=C["bg"], fg=C["bad"], font=font(10, "bold"),
                                     justify="left", wraplength=700, anchor="w")
        self.banner_label.pack(fill="x", padx=10, pady=(6, 2))
        self.optin_var = tk.BooleanVar(value=self.state.allow_unverified)
        tk.Checkbutton(self.banner, text=self.tr("iso.optin"), variable=self.optin_var, command=self.optin_changed,
                       bg=C["bg"], fg=C["text"], selectcolor=C["card"], activebackground=C["bg"],
                       activeforeground=C["text"], highlightthickness=0, font=font(10)).pack(anchor="w", padx=6, pady=(0, 6))
        self.notes = tk.Frame(self, bg=C["bg"])
        self.notes.pack(fill="x", padx=36, pady=(8, 0))
        self._tick_job = self.after(POLL_MS, self._tick)
        self.render()

    def _label(self, parent, color, text="", pack=True, pady=(0, 0), side=None):
        lb = tk.Label(parent, text=text, bg=C["bg"], fg=C[color], font=font(10), anchor="w", justify="left",
                      wraplength=700)
        if pack:
            lb.pack(fill="x", padx=36, pady=pady, **({"side": side} if side else {}))
        return lb

    def destroy(self):
        job = getattr(self, "_tick_job", None)
        if job:
            self.after_cancel(job)
        tk.Frame.destroy(self)

    def on_show(self):
        self.render()

    # -- actions -------------------------------------------------------------
    def open_ms(self):
        url = self.ctl.open_download()
        self.opened.configure(text=self.tr("iso.opened", url=url) if url else self.tr("open.refused"))

    def pick(self):
        path = filedialog.askopenfilename(parent=self.app, filetypes=[("ISO", "*.iso"), ("*", "*")])
        if path:
            self.choose(path)

    def choose(self, path):
        self.ctl.set_path(path)
        self.render()

    def cancel(self):
        self.ctl.cancel()

    def hash_edited(self):
        self.ctl.set_hash_text(self.hash_var.get())
        self.render()

    def optin_changed(self):
        self.app.controller.set_allow_unverified(self.optin_var.get())
        self.render()

    def _tick(self):
        if self.ctl.poll():
            self.render()
        elif self.ctl.status == WORKING and not self.ctl.inspecting:
            self.render_progress()
        self._tick_job = self.after(POLL_MS, self._tick)

    # -- drawing ---------------------------------------------------------------
    def render_progress(self):
        done, total = self.ctl.progress
        self.bar.set(self.ctl.fraction())
        self.prog_text.configure(text=self.tr("iso.hashing", pct="%d" % (self.ctl.fraction() * 100),
                                              done=done // MIB, total=total // MIB))

    def render(self):
        ctl, st = self.ctl, self.state
        self.fname.configure(text=ctl.file_name() or self.tr("iso.none"))
        for w in (self.bar, self.cancel_btn, self.prog_text):
            w.pack_forget()
        self.prog.pack_forget()
        if ctl.status in (WORKING, CANCELLED, ERROR):
            self.prog.pack(fill="x", padx=36, pady=(10, 0), before=self.chip_row)
        if ctl.status == WORKING:
            self.bar.pack(side="left")
            self.cancel_btn.pack(side="left", padx=10)
            self.prog_text.pack(side="left")
            if ctl.inspecting:
                self.prog_text.configure(text=self.tr("iso.inspecting"))
                self.bar.set(0)
            else:
                self.render_progress()
        elif ctl.status in (CANCELLED, ERROR):
            self.prog_text.configure(text=self.tr("iso.cancelled") if ctl.status == CANCELLED
                                     else self.tr("iso.err", err=ctl.error))
            self.prog_text.pack(side="left")
        for w in self.chip_row.winfo_children():
            w.destroy()
        chip = ctl.chip()
        if st.hash_invalid:
            tk.Label(self.chip_row, text=self.tr("verify.badhash"), bg=C["bg"], fg=C["bad"], font=font(10, "bold")).pack(side="left")
        if chip:
            StatusChip(self.chip_row, self.tr(chip[1]), chip[0], width=330, height=28).pack(side="left", padx=(0 if not st.hash_invalid else 12, 0))
        if ctl.show_unverified_banner():
            self.optin_var.set(st.allow_unverified)
            self.banner.pack(fill="x", padx=36, pady=(8, 0), after=self.chip_row)
        else:
            self.banner.pack_forget()
        for w in self.notes.winfo_children():
            w.destroy()
        if st.computed_hash:
            tk.Label(self.notes, text=self.tr("iso.hashed", h=st.computed_hash), bg=C["bg"], fg=C["muted"],
                     font=("Courier", 9), anchor="w").pack(fill="x")
        for status, key, args in ctl.notices():
            tk.Label(self.notes, text="\u2022 " + self.tr(key, **args), bg=C["bg"], fg=status_color(status),
                     font=font(10), anchor="w", justify="left", wraplength=720).pack(fill="x")
        self.app.refresh()
