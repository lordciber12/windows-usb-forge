"""Controller of the Done page (no tkinter): what to tell the user after the Create step."""

# Common boot-menu keys per vendor. They vary by model and firmware version: the page says so.
BOOT_KEYS = (
    ("Dell", "F12"),
    ("HP", "Esc, then F9"),
    ("Lenovo", "F12 (or Fn+F12; some models have a Novo button)"),
    ("ASUS", "F8 (or Esc)"),
    ("Acer", "F12"),
    ("MSI", "F11"),
    ("Gigabyte", "F12"),
    ("Samsung", "Esc (or F10)"),
    ("Microsoft Surface", "hold Volume Down while pressing power"),
)
GENERIC_KEYS = "F12, F11, F10, F9, F8, Esc"


class DoneController(object):
    def __init__(self, wizard):
        self.wizard = wizard

    def simulated(self):
        """True when the run that led here was only a simulation (or no real run is recorded)."""
        return bool(self.wizard.state.write_simulated)

    def title_key(self):
        return "done.sim_title" if self.simulated() else "done.title"

    def banner_key(self):
        """Text shown in a banner when nothing was written; None for a real write."""
        return "done.sim_banner" if self.simulated() else None

    def sections(self):
        """[(heading key, body key)] in display order."""
        out = [("done.h.boot_menu", "done.boot_menu"),
               ("done.h.uefi", "done.uefi"),
               ("done.h.secure_boot", "done.secure_boot"),
               ("done.h.requirements", "done.no_bypass")]
        if not self.simulated():
            out.insert(0, ("done.h.eject", "write.done"))
        return out

    def vendor_keys(self):
        return list(BOOT_KEYS)

    def generic_keys(self):
        return GENERIC_KEYS
