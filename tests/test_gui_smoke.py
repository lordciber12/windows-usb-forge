"""Real-window smoke tests. Skipped when tkinter or a display is missing (try: xvfb-run -a ...)."""
import os
import time
import unittest

try:
    import tkinter as tk
except ImportError:  # pragma: no cover
    tk = None


def _can_open():
    if tk is None:
        return False
    try:
        r = tk.Tk()
        r.destroy()
        return True
    except tk.TclError:
        return False


HAVE_GUI = _can_open()


def pump(app, seconds=0.0, until=None):
    end = time.time() + seconds
    while True:
        app.update()
        if until is not None and until():
            return True
        if time.time() >= end:
            return until is None
        time.sleep(0.01)


@unittest.skipUnless(HAVE_GUI, "tkinter or a display is not available")
class GuiSmokeTests(unittest.TestCase):
    def setUp(self):
        from windows_usb_forge.gui.app import App
        from windows_usb_forge.wizard import WizardController
        self.app = App(lang="en", simulate=True, controller=WizardController(env={}))
        pump(self.app, 0.05)

    def tearDown(self):
        self.app.destroy()

    def test_window_basics(self):
        self.assertEqual(self.app.minsize(), (900, 600))
        self.assertEqual(self.app.controller.step, "welcome")
        self.assertFalse(self.app.next_btn.enabled)
        self.assertFalse(self.app.back_btn.enabled)
        self.assertTrue(self.app.state.simulate)

    def test_select_version_and_navigate_with_keys(self):
        page = self.app.pages["welcome"]
        page.choose("11")
        self.assertTrue(page.cards["11"].selected)
        self.assertFalse(page.cards["10"].selected)
        self.assertTrue(self.app.next_btn.enabled)
        self.app.go_next()
        self.assertTrue(pump(self.app, 3, until=lambda: not self.app._moving))
        self.assertEqual(self.app.controller.step, "iso")
        self.assertTrue(self.app.back_btn.enabled)
        self.app.go_back()
        pump(self.app, 3, until=lambda: not self.app._moving)
        self.assertEqual(self.app.controller.step, "welcome")

    def test_return_and_escape_bindings(self):
        self.app.pages["welcome"].choose("10")
        self.app.event_generate("<Return>")
        pump(self.app, 3, until=lambda: self.app.controller.index == 1 and not self.app._moving)
        self.assertEqual(self.app.controller.step, "iso")
        self.app.event_generate("<Escape>")
        pump(self.app, 3, until=lambda: self.app.controller.index == 0 and not self.app._moving)
        self.assertEqual(self.app.controller.step, "welcome")

    def test_readiness_checkbox_adds_step(self):
        page = self.app.pages["welcome"]
        page.check_var.set(True)
        page.toggle()
        self.assertEqual(len(self.app.sidebar.steps), 6)
        page.check_var.set(False)
        page.toggle()
        self.assertEqual(len(self.app.sidebar.steps), 5)

    def test_language_switch(self):
        self.app.set_lang("es")
        pump(self.app, 0.05)
        self.assertEqual(self.app.state.lang, "es")
        self.assertEqual(self.app.next_btn.text, "Siguiente")
        self.assertEqual(self.app.sidebar.steps[0][1], "Bienvenida")

    def test_simulation_switch(self):
        self.app.sim_var.set(False)
        self.app._sim_toggled()
        self.assertFalse(self.app.state.simulate)
        self.app.sim_var.set(True)
        self.app._sim_toggled()
        self.assertTrue(self.app.state.simulate)

    def test_simulation_locked_by_env(self):
        from windows_usb_forge.wizard import WizardController
        from windows_usb_forge.gui.app import App
        app = App(lang="en", simulate=False, controller=WizardController(env={"WINDOWS_USB_FORGE_SIMULATE": "1"}))
        try:
            self.assertTrue(app.state.simulate)
            app.sim_var.set(False)
            app._sim_toggled()
            self.assertTrue(app.state.simulate)
            self.assertTrue(app.sim_var.get())
        finally:
            app.destroy()

    def test_widgets(self):
        from windows_usb_forge.gui import icons
        from windows_usb_forge.gui.widgets import AnimatedProgressBar, DarkModal, StatusChip, Toast
        calls = []
        host = tk.Frame(self.app)
        bar = AnimatedProgressBar(host)
        bar.set(0.8)
        pump(self.app, 3, until=lambda: bar.shown == 0.8)
        self.assertEqual(bar.shown, 0.8)
        bar.set(5)
        self.assertEqual(bar.target, 1.0)
        chip = StatusChip(host, "ok", "pass")
        chip.set("bad", "fail")
        cv = tk.Canvas(host)
        for name in icons.NAMES:
            self.assertTrue(icons.draw(cv, name, 20, 20, 24, "#fff"), name)
        with self.assertRaises(ValueError):
            icons.draw(cv, "nope", 1, 1)
        done = []
        modal = DarkModal(self.app, "T", "msg", "type x", lambda s: s == "x", done.append)
        pump(self.app, 0.05)
        self.assertFalse(modal.ok.enabled)
        modal.var.set("y")
        self.assertFalse(modal.ok.enabled)
        modal._ok()
        self.assertEqual(done, [])
        modal.var.set("x")
        self.assertTrue(modal.ok.enabled)
        modal._ok()
        self.assertEqual(done, ["x"])
        toast = Toast(self.app)
        toast.show("hi", "ok", ms=50)
        pump(self.app, 0.3)
        self.assertIsNone(toast.label)
        _ = calls


if __name__ == "__main__":
    unittest.main()
