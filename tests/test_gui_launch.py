import io
import os
import runpy
import sys
import unittest
from unittest import mock

from windows_usb_forge import cli, gui


class TclError(Exception):
    pass


class FakeApp(object):
    instances = []

    def __init__(self, lang="en", simulate=True):
        self.lang, self.simulate, self.ran = lang, simulate, False
        FakeApp.instances.append(self)

    def mainloop(self):
        self.ran = True


class FakeModule(object):
    App = FakeApp


class LaunchTests(unittest.TestCase):
    def test_without_tkinter_exit_2_friendly(self):
        err = io.StringIO()
        with mock.patch.object(gui, "_load_app", side_effect=ImportError("no tkinter")):
            self.assertEqual(gui.launch("en", stderr=err), 2)
        self.assertIn("tkinter", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())

    def test_without_display_exit_2_spanish(self):
        class Broken(object):
            class App(object):
                def __init__(self, **kw):
                    raise TclError("no display name and no $DISPLAY environment variable")
        err = io.StringIO()
        with mock.patch.object(gui, "_load_app", return_value=Broken):
            self.assertEqual(gui.launch("es", stderr=err), 2)
        self.assertIn("pantalla", err.getvalue())

    def test_other_errors_are_not_swallowed(self):
        class Bad(object):
            class App(object):
                def __init__(self, **kw):
                    raise KeyError("bug")
        with mock.patch.object(gui, "_load_app", return_value=Bad):
            with self.assertRaises(KeyError):
                gui.launch("en", stderr=io.StringIO())

    def test_success_runs_mainloop(self):
        FakeApp.instances = []
        with mock.patch.object(gui, "_load_app", return_value=FakeModule):
            self.assertEqual(gui.launch("en"), 0)
        self.assertTrue(FakeApp.instances[0].ran)

    def test_cli_gui_command(self):
        with mock.patch.object(gui, "launch", return_value=2) as m:
            self.assertEqual(cli.main(["gui", "--lang", "es"]), 2)
        m.assert_called_once_with("es")

    def test_python_m_without_args_opens_gui(self):
        with mock.patch.object(gui, "launch", return_value=2) as m, \
                mock.patch.object(sys, "argv", ["windows_usb_forge"]):
            with self.assertRaises(SystemExit) as cm:
                runpy.run_module("windows_usb_forge", run_name="__main__")
        self.assertEqual(cm.exception.code, 2)
        self.assertTrue(m.called)

    def test_python_m_with_args_stays_cli(self):
        with mock.patch.object(gui, "launch") as m, mock.patch.object(sys, "argv", ["x", "version"]), \
                mock.patch("sys.stdout", new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as cm:
                runpy.run_module("windows_usb_forge", run_name="__main__")
        self.assertEqual(cm.exception.code, 0)
        m.assert_not_called()

    def test_importing_gui_package_does_not_import_tkinter(self):
        import subprocess
        code = "import sys, windows_usb_forge.gui, windows_usb_forge.gui.anim, windows_usb_forge.gui.icon;" \
               "sys.exit(1 if 'tkinter' in sys.modules else 0)"
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
        self.assertEqual(subprocess.call([sys.executable, "-c", code], env=env), 0)


if __name__ == "__main__":
    unittest.main()
