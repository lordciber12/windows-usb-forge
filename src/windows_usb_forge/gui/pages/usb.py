"""USB page: cards of safe removable drives, Refresh, empty state, simulation switch, typed confirmation."""
import tkinter as tk

from ..app import Page
from ..ctl_usb import ERROR, WORKING, UsbController
from ..icons import draw
from ..scroll import scroll_area
from ..theme import COLORS as C, font
from ..widgets import Animated, Card, DarkModal, RoundedButton, rounded

POLL_MS = 100
PER_ROW = 3
CARD_W, CARD_H = 226, 180


class EmptyIllustration(Animated):
    """Dashed slot with a USB stick and an arrow: shown when no usable drive was found."""

    def __init__(self, parent, width=300, height=150):
        Animated.__init__(self, parent, width=width, height=height)
        w, h = width, height
        rounded(self, 4, 4, w - 4, h - 4, 22, fill=C["card"], outline=C["border"], dash=(6, 5), width=2)
        self.create_oval(w / 2 - 46, 22, w / 2 + 46, 114, fill=C["panel"], outline=C["border"])
        draw(self, "usb", w / 2, 68, 56, C["muted"])
        draw(self, "arrow", w / 2 + 74, 68, 26, C["accent2"])
        self.create_text(w / 2, h - 18, text="?", fill=C["muted"], font=font(14, "bold"))


class UsbPage(Page):
    def build(self):
        self.ctl = self.app.services.setdefault("usb", UsbController(self.app.controller))
        self.modal = None
        self._sig, self._pass_next, self.card_widgets = None, False, {}
        self.title_block(self.tr("usb.title"), self.tr("usb.subtitle"))
        bar = tk.Frame(self, bg=C["bg"])
        bar.pack(fill="x", padx=36, pady=(0, 6))
        self.refresh_btn = RoundedButton(bar, self.tr("usb.refresh"), self.refresh, width=130, height=34)
        self.refresh_btn.pack(side="left")
        self.status = tk.Label(bar, text="", bg=C["bg"], fg=C["muted"], font=font(10), anchor="w",
                               justify="left", wraplength=420)
        self.status.pack(side="left", padx=12)
        # the simulation switch shares its variable with the one in the window header
        self.sim_check = tk.Checkbutton(bar, text=self.tr("gui.simulation"), variable=self.app.sim_var,
                                        command=self.sim_changed, bg=C["bg"], fg=C["text"], selectcolor=C["card"],
                                        activebackground=C["bg"], activeforeground=C["text"],
                                        highlightthickness=0, font=font(11, "bold"))
        self.sim_check.pack(side="right")
        if self.app.controller.simulation_locked:
            self.sim_check.configure(state="disabled")
        self.sim_note = tk.Label(self, text="", bg=C["bg"], font=font(10, "bold"), anchor="w", justify="left",
                                 wraplength=740)
        self.sim_note.pack(fill="x", padx=36, pady=(0, 6))
        self.footer = tk.Label(self, text="", bg=C["bg"], fg=C["muted"], font=font(10), anchor="w",
                               justify="left", wraplength=740)
        self.footer.pack(side="bottom", fill="x", padx=36, pady=(2, 6))
        self.body, _ = scroll_area(self)
        self._tick_job = self.after(POLL_MS, self._tick)
        self.render()

    def destroy(self):
        job = getattr(self, "_tick_job", None)
        if job:
            self.after_cancel(job)
        if self.modal is not None and self.modal.winfo_exists():
            self.modal.destroy()
        tk.Frame.destroy(self)

    # -- wizard hooks -------------------------------------------------------------
    def on_show(self):
        self.app.controller.invalidate_device()   # every visit needs a fresh typed confirmation
        self.ctl.refresh()
        self.render()

    def next_enabled(self):
        return self.ctl.can_confirm()

    def intercept_next(self):
        """Next never advances by itself here: it opens the typed confirmation (or does nothing)."""
        if self._pass_next and self.state.confirmation is not None:
            self._pass_next = False
            return False
        if not self.ctl.can_confirm() or (self.modal is not None and self.modal.winfo_exists()):
            return True
        label, size, path, token = self.ctl.modal_texts()
        message = self.tr("confirm.warn", label=label, size=size, path=path)
        self.modal = DarkModal(self.app, self.tr("usb.confirm_title"), message,
                               self.tr("confirm.ask", token=token), self.ctl.check_typed, self._confirmed,
                               confirm_text=self.tr("usb.confirm_btn"), cancel_text=self.tr("iso.cancel"))
        return True

    def _confirmed(self, typed):
        if self.ctl.confirm(typed):
            self._pass_next = True
            self.app.go_next()

    # -- actions --------------------------------------------------------------------
    def refresh(self):
        self.ctl.refresh()
        self.render()

    def sim_changed(self):
        self.app._sim_toggled()
        self.render()

    def pick(self, dev):
        self.ctl.select(dev)
        self.render()

    def _tick(self):
        if self.ctl.poll():
            self.render()
        else:
            self._sync_sim()
        self._tick_job = self.after(POLL_MS, self._tick)

    def _sync_sim(self):
        sim = self.state.simulate
        self.sim_note.configure(text=self.tr("usb.sim_on" if sim else "usb.sim_off"),
                                fg=C["warn"] if sim else C["bad"])

    # -- drawing ----------------------------------------------------------------------
    def render(self):
        ctl = self.ctl
        busy = ctl.status == WORKING
        self.refresh_btn.set_enabled(not busy)
        self.status.configure(text=self.tr("usb.listing") if busy else self.tr("usb.error", err=ctl.error)
                              if ctl.status == ERROR else "", fg=C["bad"] if ctl.status == ERROR else C["muted"])
        self._sync_sim()
        sel = ctl.selected
        hidden = len(ctl.refused)
        parts = [self.tr("usb.min", size="%.1f" % (ctl.min_size() / 1e9))]
        if hidden:
            parts.append(self.tr("usb.hidden", n=hidden))
        parts.append(self.tr("usb.selected", label=sel.label, path=sel.path) if sel is not None
                     else self.tr("usb.none_selected"))
        self.footer.configure(text="\n".join(parts))
        sig = (ctl.status, tuple(c["id"] for c in ctl.cards()), self.state.lang)
        if sig != self._sig:
            self._sig = sig
            self._rebuild_cards()
        for dev_id, card in self.card_widgets.items():
            card.set_selected(sel is not None and sel.id == dev_id)
        self.app.refresh()

    def _rebuild_cards(self):
        for w in self.body.winfo_children():
            w.destroy()
        self.card_widgets = {}
        cards = self.ctl.cards()
        if not cards:
            if self.ctl.empty():
                box = tk.Frame(self.body, bg=C["bg"])
                box.pack(pady=(14, 0))
                EmptyIllustration(box).pack()
                tk.Label(box, text=self.tr("usb.empty_title"), bg=C["bg"], fg=C["text"],
                         font=font(15, "bold")).pack(pady=(10, 2))
                tk.Label(box, text=self.tr("usb.empty_text"), bg=C["bg"], fg=C["muted"], font=font(10),
                         wraplength=460, justify="center").pack()
            return
        grid = tk.Frame(self.body, bg=C["bg"])
        grid.pack(anchor="w", pady=4)
        for i, c in enumerate(cards):
            text = "%s\n%s \u00b7 %s" % (c["title"], c["bus"], c["path"])
            card = Card(grid, c["size"], text, "usb", command=lambda d=c["device"]: self.pick(d),
                        width=CARD_W, height=CARD_H)
            card.grid(row=i // PER_ROW, column=i % PER_ROW, padx=(0, 12), pady=(0, 12))
            self.card_widgets[c["id"]] = card
