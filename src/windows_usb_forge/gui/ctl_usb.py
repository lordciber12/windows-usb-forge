"""Controller of the USB page (no tkinter): safe-device cards, selection, typed confirmation.

Only devices that devices.split_candidates() accepts are offered: never the system disk, never an
internal disk (the GUI does not pass allow_fixed_disk), never one smaller than the ISO plus margin.
Nothing is preselected. Listing is read-only (lsblk / Get-Disk); nothing is written here.
"""
import os
import sys

from .. import confirm, devices
from .jobs import Mailbox, spawn_thread

IDLE, WORKING, READY, ERROR = "idle", "working", "ready", "error"
GB = 10 ** 9


class UsbController(object):
    def __init__(self, wizard, lister=None, platform=None, spawn=None, getsize=None):
        """`lister(platform) -> [Device]` is injectable; the default is devices.list_devices (read-only)."""
        self.wizard = wizard
        self.platform = platform or sys.platform
        self.lister = lister or devices.list_devices
        self.spawn = spawn or spawn_thread
        self.getsize = getsize or os.path.getsize
        self.status, self.error = IDLE, ""
        self.refused = []          # [(Device, [reasons])] not offered
        self._job, self._mail = 0, Mailbox()

    # -- listing ------------------------------------------------------------
    def iso_size(self):
        """Size of the chosen ISO in bytes (0 when unknown)."""
        s = self.wizard.state
        size = getattr(s.iso_report, "size", None)
        if not size and s.iso_path:
            try:
                size = self.getsize(s.iso_path)
            except OSError:
                size = 0
        return int(size or 0)

    def refresh(self):
        """Re-list drives in a worker thread. Returns False when a listing is already running."""
        if self.status == WORKING:
            return False
        self.status, self.error = WORKING, ""
        self._job += 1
        job = self._job

        def run():
            try:
                self._mail.put("devices", job, self.lister(self.platform))
            except Exception as exc:  # lsblk / PowerShell missing or failing: show it, never crash the UI
                self._mail.put("error", job, str(exc) or exc.__class__.__name__)
        self.spawn(run)
        return True

    def poll(self):
        """UI thread: apply finished listings. True if something changed."""
        changed = False
        for kind, job, payload in self._mail.drain():
            if job != self._job:
                continue
            changed = True
            if kind == "devices":
                self.apply(payload)
            else:
                self.status, self.error = ERROR, payload
                self.refused = []
                self.wizard.set_devices([])
        return changed

    def apply(self, devs):
        ok, self.refused = devices.split_candidates(devs, self.iso_size(), allow_fixed_disk=False)
        self.wizard.set_devices(ok)   # drops the selection and confirmation if the device vanished
        self.status = READY

    # -- what the page shows --------------------------------------------------
    @property
    def candidates(self):
        return list(self.wizard.state.devices)

    @property
    def selected(self):
        return self.wizard.state.device

    def min_size(self):
        return devices.min_size(self.iso_size())

    def cards(self):
        """[{device,id,title,size,bus,path,selected}] in listing order."""
        out = []
        for d in self.candidates:
            out.append({"device": d, "id": d.id, "path": d.path, "title": d.label,
                        "size": "%.1f GB" % (d.size / float(GB)), "bus": bus_name(d),
                        "selected": d is self.selected})
        return out

    def empty(self):
        return self.status in (READY, ERROR) and not self.candidates

    # -- selection and typed confirmation ---------------------------------------
    def select(self, dev):
        """Select one offered device (a different one drops any earlier confirmation)."""
        self.wizard.select_device(dev)

    def can_confirm(self):
        return self.selected is not None

    def token(self):
        return confirm.expected_token(self.selected) if self.selected is not None else None

    def modal_texts(self):
        """(label, size in GB, path, token) for the warning in the confirmation window."""
        d = self.selected
        return d.label, "%.1f" % (d.size / float(GB)), d.path, confirm.expected_token(d)

    def check_typed(self, typed):
        """Pure check used to enable the modal's Confirm button; stores nothing."""
        d = self.selected
        try:
            return d is not None and confirm.confirm_typed(d, typed) is not None
        except confirm.ConfirmError:
            return False

    def confirm(self, typed):
        return self.wizard.confirm_device(typed)


def bus_name(dev):
    t = (dev.transport or "").lower()
    if t:
        return {"usb": "USB", "mmc": "SD/MMC", "sd": "SD"}.get(t, t.upper())
    return "removable" if dev.removable or dev.hotplug else "?"
