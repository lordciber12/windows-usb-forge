"""Custom dark widgets drawn on Canvas, with smooth animations. Requires tkinter."""
import time
import tkinter as tk

from . import icons
from .anim import Tween, approach, blend, ease_out_cubic
from .theme import COLORS as C, font, status_color

FRAME_MS = 16


def round_points(x1, y1, x2, y2, r):
    r = max(0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
            x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


def rounded(c, x1, y1, x2, y2, r, **kw):
    return c.create_polygon(round_points(x1, y1, x2, y2, r), smooth=True, **kw)


class Animated(tk.Canvas):
    """Canvas with a small tween runner (one running animation per name)."""

    def __init__(self, parent, **kw):
        kw.setdefault("highlightthickness", 0)
        kw.setdefault("bd", 0)
        kw.setdefault("bg", C["bg"])
        tk.Canvas.__init__(self, parent, **kw)
        self._anims, self._jobs = {}, set()

    def later(self, ms, fn):
        """after() that is cancelled automatically when the widget is destroyed."""
        def run():
            self._jobs.discard(job)
            fn()
        job = self.after(ms, run)
        self._jobs.add(job)

    def destroy(self):
        for job in list(self._jobs):
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._jobs.clear()
        self._anims.clear()
        tk.Canvas.destroy(self)

    def animate(self, name, start, end, duration, apply, easing=ease_out_cubic):
        tw = Tween(start, end, duration, easing, time.time())
        self._anims[name] = tw

        def tick():
            if self._anims.get(name) is not tw:
                return
            now = time.time()
            apply(tw.value(now))
            if tw.done(now):
                self._anims.pop(name, None)
            else:
                self.later(FRAME_MS, tick)
        tick()


class RoundedButton(Animated):
    def __init__(self, parent, text, command=None, icon=None, primary=False, width=130, height=40):
        Animated.__init__(self, parent, width=width, height=height, bg=parent.cget("bg") if "bg" in parent.keys() else C["bg"])
        self.text, self.command, self.icon, self.primary = text, command, icon, primary
        self.w, self.h, self.enabled, self._hover = width, height, True, 0.0
        self.configure(cursor="hand2")
        self.bind("<Enter>", lambda e: self._to(1.0))
        self.bind("<Leave>", lambda e: self._to(0.0))
        self.bind("<ButtonRelease-1>", self._click)
        self._draw()

    def _base(self):
        return (C["accent"], C["accent2"]) if self.primary else (C["btn"], C["btn_hover"])

    def _to(self, target):
        if self.enabled:
            self.animate("hover", self._hover, target, 0.18, self._set_hover)

    def _set_hover(self, v):
        self._hover = v
        self._draw()

    def _draw(self):
        self.delete("all")
        a, b = self._base()
        fill = blend(a, b, self._hover) if self.enabled else C["panel"]
        fg = C["text"] if self.enabled else C["muted"]
        rounded(self, 1, 1, self.w - 1, self.h - 1, 12, fill=fill, outline=fill)
        x = self.w / 2.0
        if self.icon:
            icons.draw(self, self.icon, 22, self.h / 2.0, 16, fg)
            x += 10
        self.create_text(x, self.h / 2.0, text=self.text, fill=fg, font=font(11, "bold"))

    def set_text(self, text):
        self.text = text
        self._draw()

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        self.configure(cursor="hand2" if enabled else "arrow")
        self._hover = 0.0
        self._draw()

    def _click(self, e):
        if self.enabled and self.command and 0 <= e.x <= self.w and 0 <= e.y <= self.h:
            self.command()


class Card(Animated):
    """Clickable card with an icon, title and text; border glows on hover."""

    def __init__(self, parent, title, text, icon, command=None, width=300, height=200):
        Animated.__init__(self, parent, width=width, height=height)
        self.title, self.text, self.icon, self.command = title, text, icon, command
        self.w, self.h, self._glow, self.selected = width, height, 0.0, False
        self.configure(cursor="hand2")
        self.bind("<Enter>", lambda e: self.animate("glow", self._glow, 1.0, 0.2, self._set_glow))
        self.bind("<Leave>", lambda e: self.animate("glow", self._glow, 0.0, 0.25, self._set_glow))
        self.bind("<ButtonRelease-1>", lambda e: self.command and self.command())
        self._draw()

    def _set_glow(self, v):
        self._glow = v
        self._draw()

    def set_selected(self, sel):
        self.selected = bool(sel)
        self._draw()

    def _draw(self):
        self.delete("all")
        g = 1.0 if self.selected else self._glow
        border = blend(C["border"], C["accent2"] if self.selected else C["accent"], g)
        for i in range(3, 0, -1):  # soft outer glow
            rounded(self, 3 - i, 3 - i, self.w - 3 + i, self.h - 3 + i, 18 + i,
                    fill="", outline=blend(C["bg"], border, g * 0.18 * (4 - i)), width=1)
        rounded(self, 3, 3, self.w - 3, self.h - 3, 18, fill=blend(C["card"], C["card_hover"], self._glow),
                outline=border, width=2)
        icons.draw(self, self.icon, self.w / 2.0, 52, 46, blend(C["accent"], C["accent2"], g))
        self.create_text(self.w / 2.0, 108, text=self.title, fill=C["text"], font=font(15, "bold"))
        self.create_text(self.w / 2.0, 150, text=self.text, fill=C["muted"], font=font(10),
                         width=self.w - 40, justify="center")
        if self.selected:
            self.create_oval(self.w - 34, 12, self.w - 12, 34, fill=C["accent2"], outline="")
            icons.draw(self, "check", self.w - 23, 23, 14, C["bg"])


class AnimatedProgressBar(Animated):
    def __init__(self, parent, width=420, height=18):
        Animated.__init__(self, parent, width=width, height=height)
        self.w, self.h, self.target, self.shown, self._last = width, height, 0.0, 0.0, None
        self._loop_running = False
        self._draw()

    def set(self, value):
        self.target = min(1.0, max(0.0, float(value)))
        if not self._loop_running:
            self._loop_running, self._last = True, time.time()
            self._step()

    def _step(self):
        now = time.time()
        self.shown = approach(self.shown, self.target, now - self._last, 7.0)
        self._last = now
        self._draw()
        if self.shown == self.target:
            self._loop_running = False
        else:
            self.later(FRAME_MS, self._step)

    def _draw(self):
        self.delete("all")
        r = self.h / 2.0
        rounded(self, 0, 0, self.w, self.h, r, fill=C["card"], outline=C["border"])
        fw = self.w * self.shown
        if fw >= self.h * 0.6:
            n = 24  # gradient in slices, clipped by the rounded track
            rounded(self, 1, 1, max(fw, self.h) - 1, self.h - 1, r - 1, fill=C["accent"], outline="")
            for i in range(n):
                x0, x1 = fw * i / n, fw * (i + 1) / n
                if x0 > r and x1 < fw - r:
                    self.create_rectangle(x0, 1, x1 + 1, self.h - 1,
                                          fill=blend(C["accent"], C["accent2"], i / float(n)), outline="")


class StatusChip(Animated):
    def __init__(self, parent, text, status="warn", width=140, height=26):
        Animated.__init__(self, parent, width=width, height=height, bg=parent.cget("bg") if "bg" in parent.keys() else C["bg"])
        self.w, self.h = width, height
        self.set(text, status)

    def set(self, text, status):
        self.delete("all")
        col = status_color(status)
        rounded(self, 1, 1, self.w - 1, self.h - 1, self.h / 2.0, fill=blend(C["bg"], col, 0.18), outline=col)
        self.create_oval(10, self.h / 2.0 - 4, 18, self.h / 2.0 + 4, fill=col, outline="")
        self.create_text(26, self.h / 2.0, text=text, fill=col, font=font(9, "bold"), anchor="w")


class StepSidebar(Animated):
    """Vertical step list. steps: [(key, label, icon_name)]."""
    ROW = 56

    def __init__(self, parent, steps, width=230, height=500):
        Animated.__init__(self, parent, width=width, height=height, bg=C["panel"])
        self.steps, self.w, self.current, self.done, self._pulse = steps, width, 0, set(), 1.0
        self.bind("<Configure>", lambda e: self._draw())
        self._draw()

    def set_state(self, current, done=()):
        prev = self.current
        self.current, self.done = current, set(done)
        self.animate("pulse", 0.0, 1.0, 0.35, self._set_pulse)
        return prev

    def _set_pulse(self, v):
        self._pulse = v
        self._draw()

    def _draw(self):
        self.delete("all")
        y0 = 110
        icons.draw(self, "hammer", 34, 44, 22, C["accent2"])
        self.create_text(56, 44, text="Windows USB Forge", fill=C["text"], font=font(12, "bold"), anchor="w")
        for i, (key, label, icon) in enumerate(self.steps):
            cy = y0 + i * self.ROW
            state = "active" if i == self.current else "done" if i in self.done else "todo"
            if state == "active":
                rounded(self, 10, cy - 24, self.w - 10, cy + 24, 14,
                        fill=blend(C["panel"], C["card_hover"], self._pulse), outline="")
            if i < len(self.steps) - 1:
                self.create_line(36, cy + 20, 36, cy + self.ROW - 20,
                                 fill=C["ok"] if i in self.done else C["border"], width=2)
            col = {"active": C["accent"], "done": C["ok"], "todo": C["border"]}[state]
            self.create_oval(22, cy - 14, 50, cy + 14, fill=col if state != "todo" else C["panel"],
                             outline=col, width=2)
            if state == "done":
                icons.draw(self, "check", 36, cy, 14, C["bg"])
            else:
                icons.draw(self, icon, 36, cy, 14, C["text"] if state == "active" else C["muted"])
            self.create_text(64, cy, text=label, anchor="w", font=font(11, "bold" if state == "active" else "normal"),
                             fill=C["text"] if state != "todo" else C["muted"])


class DarkModal(tk.Toplevel):
    """Typed confirmation. `validate(text) -> bool` decides when Confirm is enabled."""

    def __init__(self, parent, title, message, prompt, validate, on_confirm, confirm_text="Confirm",
                 cancel_text="Cancel"):
        tk.Toplevel.__init__(self, parent, bg=C["bg"])
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.validate, self.on_confirm = validate, on_confirm
        box = tk.Frame(self, bg=C["card"], highlightbackground=C["bad"], highlightthickness=2)
        box.pack(padx=14, pady=14)
        tk.Label(box, text=title, bg=C["card"], fg=C["bad"], font=font(14, "bold")).pack(padx=24, pady=(18, 6))
        tk.Label(box, text=message, bg=C["card"], fg=C["text"], font=font(11), wraplength=420,
                 justify="left").pack(padx=24, pady=6)
        tk.Label(box, text=prompt, bg=C["card"], fg=C["muted"], font=font(10), wraplength=420).pack(padx=24)
        self.var = tk.StringVar()
        self.entry = tk.Entry(box, textvariable=self.var, bg=C["bg"], fg=C["text"], insertbackground=C["text"],
                              relief="flat", font=font(12), width=34)
        self.entry.pack(padx=24, pady=10, ipady=6)
        row = tk.Frame(box, bg=C["card"])
        row.pack(pady=(4, 18))
        RoundedButton(row, cancel_text, self.destroy, width=120).pack(side="left", padx=6)
        self.ok = RoundedButton(row, confirm_text, self._ok, primary=True, width=120)
        self.ok.pack(side="left", padx=6)
        self.ok.set_enabled(False)
        self.var.trace_add("write", lambda *a: self.ok.set_enabled(bool(self.validate(self.var.get()))))
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self._ok())
        self.entry.focus_set()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _ok(self):
        if self.validate(self.var.get()):
            text = self.var.get()
            self.destroy()
            self.on_confirm(text)


class Toast(object):
    """Short message that fades in at the bottom of `root` and disappears."""

    def __init__(self, root):
        self.root, self.label, self._job, self._fade_job = root, None, None, None

    def show(self, text, kind="ok", ms=2600):
        self.hide()
        col = status_color(kind)
        self.label = tk.Label(self.root, text="  " + text + "  ", bg=blend(C["bg"], col, 0.25), fg=col,
                              font=font(11, "bold"), padx=12, pady=8, highlightbackground=col,
                              highlightthickness=1)
        self.label.place(relx=0.5, rely=1.0, anchor="s", y=-24)
        self._fade(0.0, col)
        self._job = self.root.after(ms, self.hide)

    def _fade(self, f, col):
        if self.label is None:
            return
        self.label.configure(fg=blend(C["bg"], col, f), bg=blend(C["bg"], col, 0.25 * f))
        if f < 1.0:
            self._fade_job = self.root.after(FRAME_MS, lambda: self._fade(min(1.0, f + 0.12), col))

    def hide(self):
        for name in ("_job", "_fade_job"):
            if getattr(self, name):
                try:
                    self.root.after_cancel(getattr(self, name))
                except Exception:
                    pass
                setattr(self, name, None)
        if self.label is not None:
            self.label.destroy()
            self.label = None
