"""Graphical interface. Importing this package never imports tkinter."""
import sys

EXIT_NO_GUI = 2


def _load_app():
    """Import the tkinter main window. Separate so tests can replace it."""
    from . import app
    return app


def launch(lang=None, simulate=True, stderr=None):
    """Open the GUI. Returns an exit code; 2 (with a friendly stderr message) if it cannot open."""
    from ..i18n import detect_lang, t
    lang = lang or detect_lang()
    err = stderr or sys.stderr
    try:
        app = _load_app()
    except ImportError:
        print(t("gui.no_tkinter", lang), file=err)
        return EXIT_NO_GUI
    try:
        window = app.App(lang=lang, simulate=simulate)
    except Exception as e:  # tkinter.TclError when there is no display
        if e.__class__.__name__ != "TclError":
            raise
        print(t("gui.no_display", lang), file=err)
        return EXIT_NO_GUI
    window.mainloop()
    return 0
