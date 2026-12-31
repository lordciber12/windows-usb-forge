"""Controller of the ISO page (no tkinter): official page, hashing, inspection, notices."""
import os
import shutil
import sys

from .. import isoinfo, plan, sources, verify
from .jobs import Mailbox, spawn_thread

IDLE, WORKING, READY, CANCELLED, ERROR = "idle", "working", "ready", "cancelled", "error"
SPLIT_TOOL = {"linux": "wimlib-imagex"}  # Windows splits with the built-in dism


class IsoController(object):
    def __init__(self, wizard, hasher=None, inspector=None, opener=None, which=None, platform=None,
                 spawn=None):
        """All side effects are injectable; defaults are the real engine functions."""
        self.wizard = wizard
        self.hasher = hasher or verify.sha256_file
        self.inspector = inspector or isoinfo.inspect_iso
        self.opener = opener
        self.which = which or shutil.which
        self.platform = platform or sys.platform
        self.spawn = spawn or spawn_thread
        self.status, self.error, self.progress = IDLE, "", (0, 0)
        self.inspecting = False
        self._cancel, self._job, self._mail = False, 0, Mailbox()

    # -- official page -----------------------------------------------------
    def open_download(self):
        """Open Microsoft's page for the chosen Windows version. Returns the URL, or None if refused."""
        try:
            url = sources.official_url(self.wizard.state.version or "11")
        except AssertionError:  # official_url asserts the allow-list
            return None
        if not sources.is_allowed_url(url):
            return None
        if self.opener is None:
            import webbrowser
            self.opener = webbrowser.open
        self.opener(url)
        return url

    # -- file + hash --------------------------------------------------------
    def set_hash_text(self, text):
        self.wizard.set_hash_text(text)

    def set_path(self, path):
        """Choose an ISO: inspect it, then hash it, both in one worker thread."""
        self.cancel()
        self.wizard.set_iso(path)
        self.error, self.progress, self._cancel = "", (0, 0), False
        if not path:
            self.status, self.inspecting = IDLE, False
            return
        self.status, self.inspecting = WORKING, True
        self._job += 1
        job = self._job

        def run():
            def cancelled():
                return self._cancel or job != self._job
            try:
                self._mail.put("inspect", job, self.inspector(path, which=self.which))
                if cancelled():
                    raise verify.Cancelled()

                def prog(done, total):
                    if job == self._job:
                        self.progress = (done, total)
                self._mail.put("hash", job, self.hasher(path, prog, cancelled))
            except verify.Cancelled:
                self._mail.put("cancelled", job, None)
            except Exception as exc:
                self._mail.put("error", job, str(exc) or exc.__class__.__name__)
        self.spawn(run)

    def cancel(self):
        if self.status == WORKING:
            self._cancel = True

    def poll(self):
        """UI thread: apply worker events (stale jobs are ignored). True if something changed."""
        changed = False
        for kind, job, payload in self._mail.drain():
            if job != self._job:
                continue
            changed = True
            if kind == "inspect":
                self.wizard.set_iso_report(payload)
                self.inspecting = False
            elif kind == "hash":
                self.wizard.set_computed_hash(payload)
                self.status = READY
            elif kind == "cancelled":
                self.status, self.inspecting = CANCELLED, False
            else:
                self.status, self.inspecting, self.error = ERROR, False, payload
        return changed

    # -- what the page shows -------------------------------------------------
    def fraction(self):
        done, total = self.progress
        return min(1.0, done / float(total)) if total else 0.0

    def chip(self):
        """(status, text key) of the hash chip, or None until the file has been hashed."""
        if self.wizard.state.computed_hash is None:
            return None
        h = self.wizard.hash_state()
        return {verify.MATCH: ("match", "iso.chip.match"), verify.MISMATCH: ("mismatch", "iso.chip.mismatch"),
                }.get(h, ("not_compared", "iso.chip.not_compared"))

    def show_unverified_banner(self):
        return self.chip() is not None and self.chip()[0] == "not_compared"

    def notices(self):
        """[(status, key, args)] about the inspected ISO and missing tools (translated by the page)."""
        r = self.wizard.state.iso_report
        if r is None:
            return []
        out = []
        if r.is_windows is True:
            out.append(("pass", "inspect.windows", {}))
        elif r.is_windows is False:
            out.append(("fail", "inspect.notwindows", {}))
        else:
            out.append(("warn", "inspect.undetermined", {}))
        if r.install_image:
            size = "?" if r.install_size is None else "%.2f" % (r.install_size / 1024.0 ** 3)
            out.append(("pass", "iso.image", {"img": r.install_image, "size": size}))
        if r.wim_too_big_for_fat32 is True:
            out.append(("warn", "iso.split", {}))
        elif r.install_image and r.wim_too_big_for_fat32 is None:
            out.append(("warn", "iso.split_unknown", {}))
        need = []
        if r.tool is None:
            need.append("7z")
        if r.wim_too_big_for_fat32 is not False and r.is_windows is not False:
            tool = SPLIT_TOOL.get("windows" if self.platform.startswith("win") else "linux")
            if tool:
                need.append(tool)
        for tool in need:
            if not self.which(tool):
                out.append(("warn", "write.missing", {"tool": tool, "hint": plan.INSTALL_TOOLS.get(tool, "")}))
        return out

    def file_name(self):
        p = self.wizard.state.iso_path
        return os.path.basename(p) if p else ""
