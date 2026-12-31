"""Done page: boot instructions, Secure Boot note, the no-bypass statement, and a clear SIMULATION notice."""
import tkinter as tk

from ..app import Page
from ..ctl_done import DoneController
from ..scroll import scroll_area
from ..theme import COLORS as C, font
from ..widgets import RoundedButton


class DonePage(Page):
    def build(self):
        self.ctl = self.app.services.setdefault("done", DoneController(self.app.controller))
        self.holder = tk.Frame(self, bg=C["bg"])
        self.holder.pack(fill="both", expand=True)
        self.render()

    def on_show(self):
        self.render()

    def render(self):
        for w in self.holder.winfo_children():
            w.destroy()
        ctl, sim = self.ctl, self.ctl.simulated()
        tk.Label(self.holder, text=self.tr(ctl.title_key()), bg=C["bg"], fg=C["warn"] if sim else C["ok"],
                 font=font(22, "bold"), anchor="w", justify="left", wraplength=740).pack(
            fill="x", padx=36, pady=(30, 8))
        banner = ctl.banner_key()
        if banner:
            box = tk.Frame(self.holder, bg=C["card"], highlightbackground=C["warn"], highlightthickness=2)
            box.pack(fill="x", padx=36, pady=(0, 10))
            tk.Label(box, text=self.tr(banner), bg=C["card"], fg=C["warn"], font=font(11, "bold"), anchor="w",
                     justify="left", wraplength=720).pack(fill="x", padx=14, pady=10)
        body, _ = scroll_area(self.holder)
        for head, text in ctl.sections():
            tk.Label(body, text=self.tr(head), bg=C["bg"], fg=C["accent2"], font=font(12, "bold"),
                     anchor="w").pack(fill="x", pady=(8, 1))
            tk.Label(body, text=self.tr(text), bg=C["bg"], fg=C["text"], font=font(10), anchor="w",
                     justify="left", wraplength=720).pack(fill="x")
            if head == "done.h.boot_menu":
                self._vendors(body)
        RoundedButton(body, self.tr("done.close"), self.app.destroy, width=130, height=34).pack(
            anchor="w", pady=14)

    def _vendors(self, parent):
        grid = tk.Frame(parent, bg=C["card"], highlightbackground=C["border"], highlightthickness=1)
        grid.pack(fill="x", pady=6)
        grid.columnconfigure(1, weight=1)
        for i, (vendor, key) in enumerate(self.ctl.vendor_keys()):
            tk.Label(grid, text=vendor, bg=C["card"], fg=C["text"], font=font(10, "bold"), anchor="w", width=18).grid(
                row=i, column=0, sticky="w", padx=(10, 6), pady=2)
            tk.Label(grid, text=key, bg=C["card"], fg=C["muted"], font=font(10), anchor="w").grid(
                row=i, column=1, sticky="w", pady=2)
        tk.Label(parent, text=self.tr("done.generic", keys=self.ctl.generic_keys()) + " " + self.tr("done.vendor_note"),
                 bg=C["bg"], fg=C["muted"], font=font(10), anchor="w", justify="left", wraplength=720).pack(fill="x")
