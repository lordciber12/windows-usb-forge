"""Welcome page: choose Windows 11 or Windows 10, optional PC readiness check."""
import tkinter as tk

from ..app import Page
from ..icons import draw
from ..theme import COLORS as C, font
from ..widgets import Card


class WelcomePage(Page):
    def build(self):
        self.title_block(self.tr("welcome.title"), self.tr("welcome.subtitle"))
        row = tk.Frame(self, bg=C["bg"])
        row.pack(padx=36, pady=8, anchor="w")
        self.cards = {}
        for ver in ("11", "10"):
            card = Card(row, "Windows " + ver, self.tr("welcome.win%s.text" % ver), "window",
                        command=lambda v=ver: self.choose(v), width=300, height=210)
            card.pack(side="left", padx=(0, 20))
            self.cards[ver] = card
        self.check_var = tk.BooleanVar(value=self.state.run_readiness)
        tk.Checkbutton(self, text=self.tr("welcome.readiness"), variable=self.check_var, command=self.toggle,
                       bg=C["bg"], fg=C["text"], selectcolor=C["card"], activebackground=C["bg"],
                       activeforeground=C["text"], highlightthickness=0, font=font(11)).pack(
            anchor="w", padx=34, pady=(18, 4))
        note = tk.Frame(self, bg=C["bg"])
        note.pack(anchor="w", padx=36, pady=6)
        cv = tk.Canvas(note, width=22, height=22, bg=C["bg"], highlightthickness=0)
        cv.pack(side="left")
        draw(cv, "shield", 11, 11, 18, C["accent2"])
        tk.Label(note, text=self.tr("welcome.note"), bg=C["bg"], fg=C["muted"], font=font(10)).pack(
            side="left", padx=6)
        self.sync()

    def choose(self, ver):
        self.app.controller.set_version(ver)
        self.sync()

    def toggle(self):
        self.app.controller.set_readiness_check(self.check_var.get())
        self.app.sidebar.steps = self.app._steps()
        self.app.sidebar.set_state(self.app.controller.index)
        self.sync()

    def sync(self):
        for v, card in self.cards.items():
            card.set_selected(self.state.version == v)
        self.app.refresh()
