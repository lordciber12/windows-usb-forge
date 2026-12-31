"""Main window: sidebar, animated page transitions, Back/Next, language and simulation switches."""
import base64
import time
import tkinter as tk

from ..i18n import t
from ..wizard import STEP_ICONS, WizardController
from . import icon, theme
from .anim import ease_in_out_cubic
from .theme import COLORS as C, font
from .widgets import AnimatedProgressBar, RoundedButton, StatusChip, StepSidebar, Toast  # noqa: F401

MIN_W, MIN_H = 900, 600
TRANSITION_S = 0.28


class Page(tk.Frame):
    """Base class of every wizard page. Subclasses build widgets in build() and may use self.app."""

    def __init__(self, parent, app, key=""):
        tk.Frame.__init__(self, parent, bg=C["bg"])
        self.app, self.key = app, key
        self.state = app.controller.state
        self.build()

    def tr(self, key, **kw):
        return t(key, self.state.lang, **kw)

    def build(self):
        pass

    def on_show(self):
        """Called after the page became visible."""

    def next_enabled(self):
        """True/False overrides the wizard's can_next() for the Next button; None keeps the wizard's rule."""
        return None

    def intercept_next(self):
        """Called when Next is pressed. Return True to consume it (e.g. after opening a confirmation)."""
        return False

    def title_block(self, title, subtitle=""):
        tk.Label(self, text=title, bg=C["bg"], fg=C["text"], font=font(22, "bold"), anchor="w").pack(
            fill="x", padx=36, pady=(30, 4))
        if subtitle:
            tk.Label(self, text=subtitle, bg=C["bg"], fg=C["muted"], font=font(11), anchor="w",
                     justify="left", wraplength=560).pack(fill="x", padx=36, pady=(0, 14))


class PlaceholderPage(Page):
    def build(self):
        self.title_block(self.tr("gui.step." + self.key), self.tr("gui.placeholder"))


class App(tk.Tk):
    def __init__(self, lang="en", simulate=True, controller=None):
        tk.Tk.__init__(self)
        self.controller = controller or WizardController()
        self.state = self.controller.state
        self.state.lang = lang
        self.controller.set_simulate(simulate)
        self.configure(bg=C["bg"])
        self.minsize(MIN_W, MIN_H)
        self.geometry("1040x680")
        try:
            self._icon = tk.PhotoImage(data=base64.b64encode(icon.icon_png_bytes(64)))
            self.iconphoto(True, self._icon)
        except tk.TclError:
            pass
        theme.apply_ttk(self)
        self.services = {}  # page controllers; survive a language switch (tests may pre-seed fakes)
        self.pages, self.current_page, self._moving, self._slide_job = {}, None, False, None
        self._build_chrome()
        self.toast = Toast(self)
        self.bind("<Return>", lambda e: self.go_next())
        self.bind("<Escape>", lambda e: self.go_back())
        self.show_step(animate=False)

    def destroy(self):
        if self._slide_job:
            try:
                self.after_cancel(self._slide_job)
            except tk.TclError:
                pass
        if getattr(self, "toast", None):
            self.toast.hide()
        tk.Tk.destroy(self)

    # -- layout -----------------------------------------------------------
    def _steps(self):
        return [(k, t("gui.step." + k, self.state.lang), STEP_ICONS[k]) for k in self.controller.visible_steps()]

    def _build_chrome(self):
        for w in self.winfo_children():
            w.destroy()
        lang = self.state.lang
        self.sidebar = StepSidebar(self, self._steps(), width=230)
        self.sidebar.pack(side="left", fill="y")
        right = tk.Frame(self, bg=C["bg"])
        right.pack(side="left", fill="both", expand=True)
        top = tk.Frame(right, bg=C["bg"])
        top.pack(fill="x", padx=24, pady=(14, 0))
        self.badge = StatusChip(top, t("gui.simulation.badge", lang), "warn", width=270)
        self.badge.pack(side="left")
        self.lang_buttons = {}
        for code in ("es", "en"):
            b = RoundedButton(top, code.upper(), lambda c=code: self.set_lang(c), primary=(code == lang),
                              width=48, height=30)
            b.pack(side="right", padx=3)
        self.sim_var = tk.BooleanVar(value=self.state.simulate)
        self.sim_check = tk.Checkbutton(top, text=t("gui.simulation", lang), variable=self.sim_var,
                                        command=self._sim_toggled, bg=C["bg"], fg=C["text"],
                                        selectcolor=C["card"], activebackground=C["bg"],
                                        activeforeground=C["text"], highlightthickness=0, font=font(10))
        self.sim_check.pack(side="right", padx=14)
        if self.controller.simulation_locked:
            self.sim_check.configure(state="disabled")
        bottom = tk.Frame(right, bg=C["bg"])
        bottom.pack(side="bottom", fill="x", padx=24, pady=16)
        self.back_btn = RoundedButton(bottom, t("gui.back", lang), self.go_back, icon=None, width=120)
        self.back_btn.pack(side="left")
        self.next_btn = RoundedButton(bottom, t("gui.next", lang), self.go_next, icon="arrow", primary=True, width=140)
        self.next_btn.pack(side="right")
        self.content = tk.Frame(right, bg=C["bg"])
        self.content.pack(fill="both", expand=True)
        self.content.pack_propagate(False)

    def _sim_toggled(self):
        got = self.controller.set_simulate(self.sim_var.get())
        self.sim_var.set(got)
        if not got:
            self.badge.set(t("gui.simulation", self.state.lang) + ": OFF", "fail")
        else:
            self.badge.set(t("gui.simulation.badge", self.state.lang), "warn")
            if self.controller.simulation_locked:
                self.toast.show(t("gui.simulation.locked", self.state.lang), "warn")

    def set_lang(self, lang):
        if lang == self.state.lang:
            return
        self.state.lang = lang
        self.toast.hide()
        self.pages.clear()
        self.current_page = None
        self._build_chrome()
        self.toast = Toast(self)
        self.show_step(animate=False)

    # -- pages ------------------------------------------------------------
    def _page(self, key):
        if key not in self.pages:
            if key == "welcome":
                from .pages.welcome import WelcomePage
                cls = WelcomePage
            elif key == "readiness":
                from .pages.readiness import ReadinessPage
                cls = ReadinessPage
            elif key == "iso":
                from .pages.iso import IsoPage
                cls = IsoPage
            elif key == "usb":
                from .pages.usb import UsbPage
                cls = UsbPage
            elif key == "write":
                from .pages.write import WritePage
                cls = WritePage
            elif key == "done":
                from .pages.done import DonePage
                cls = DonePage
            else:
                cls = PlaceholderPage
            self.pages[key] = cls(self.content, self, key)
        return self.pages[key]

    def show_step(self, animate=True, direction=1):
        ctl = self.controller
        self.sidebar.set_state(ctl.index, range(ctl.index))
        new, old = self._page(ctl.step), self.current_page
        self.current_page = new
        self.refresh()
        if old is None or old is new or not animate:
            if old is not None and old is not new:
                old.place_forget()
            new.place(x=0, y=0, relwidth=1, relheight=1)
            new.on_show()
            return
        self._slide(old, new, direction)

    def _slide(self, old, new, direction):
        w = max(self.content.winfo_width(), 1)
        t0 = time.time()
        self._moving = True

        def step():
            f = ease_in_out_cubic((time.time() - t0) / TRANSITION_S)
            old.place(x=int(-direction * w * f), y=0, relwidth=1, relheight=1)
            new.place(x=int(direction * w * (1 - f)), y=0, relwidth=1, relheight=1)
            if f < 1.0:
                self._slide_job = self.after(16, step)
            else:
                old.place_forget()
                new.place(x=0, y=0, relwidth=1, relheight=1)
                self._moving = False
                new.on_show()
        step()

    def refresh(self):
        """Update Back/Next availability; pages call this after their state changes."""
        ctl = self.controller
        self.back_btn.set_enabled(ctl.can_back())
        override = self.current_page.next_enabled() if self.current_page is not None else None
        self.next_btn.set_enabled(ctl.can_next() if override is None else override)
        last = ctl.step == "done"
        if last:
            self.next_btn.pack_forget()
        elif not self.next_btn.winfo_ismapped():
            self.next_btn.pack(side="right")

    def go_next(self):
        if self._moving:
            return
        if self.current_page is not None and self.current_page.intercept_next():
            return
        if self.controller.next():
            self.show_step(direction=1)

    def go_back(self):
        if not self._moving and self.controller.back():
            self.show_step(direction=-1)
