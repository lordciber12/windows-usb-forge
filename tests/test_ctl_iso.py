import threading
import time
import unittest

from windows_usb_forge import isoinfo, sources, verify
from windows_usb_forge.gui import ctl_iso as ci
from windows_usb_forge.gui.jobs import spawn_inline
from windows_usb_forge.wizard import WizardController

H1, H2 = "a" * 64, "b" * 64
GIB = 1024 ** 3


def report(windows=True, size=3 * GIB, tool="7z"):
    r = isoinfo.IsoReport("/x/Win11.iso")
    r.is_windows, r.tool = windows, tool
    if windows is not None:
        r.install_image, r.install_size = "wim", size
        r.wim_too_big_for_fat32 = None if size is None else size > isoinfo.FAT32_MAX
    return r


def make(rep=None, h=H1, platform="linux", have=("7z", "wimlib-imagex"), **kw):
    w = WizardController(env={})
    w.set_version("11")
    opened, hashed = [], []

    def hasher(path, progress=None, cancel=None):
        hashed.append(path)
        progress(10, 40)
        progress(40, 40)
        return h

    c = ci.IsoController(w, hasher=kw.pop("hasher", hasher), inspector=lambda p, which=None: rep or report(),
                         opener=opened.append, which=lambda n: n if n in have else None, platform=platform,
                         spawn=kw.pop("spawn", spawn_inline))
    return c, w, opened, hashed


def load(c, path="/x/Win11.iso"):
    c.set_path(path)
    c.poll()


class OpenDownloadTests(unittest.TestCase):
    def test_opens_only_the_microsoft_page_for_the_version(self):
        c, w, opened, _ = make()
        self.assertEqual(c.open_download(), sources.official_url("11"))
        w.set_version("10")
        c.open_download()
        self.assertEqual(opened, [sources.official_url("11"), sources.official_url("10")])
        self.assertTrue(all(sources.is_allowed_url(u) for u in opened))

    def test_refuses_a_non_microsoft_url(self):
        c, w, opened, _ = make()
        old = dict(sources.OFFICIAL_URLS)
        try:
            sources.OFFICIAL_URLS["11"] = "https://evil.example/software-download/windows11"
            self.assertIsNone(c.open_download())
        finally:
            sources.OFFICIAL_URLS.update(old)
        self.assertEqual(opened, [])

    def test_allow_list_rejects_lookalikes(self):
        for bad in ("https://microsoft.com.evil.example/x", "http://www.microsoft.com/x",
                    "https://evilmicrosoft.com/x", "https://www.microsoft.com@evil.example/x"):
            self.assertFalse(sources.is_allowed_url(bad), bad)


class HashAndGatingTests(unittest.TestCase):
    def test_match_mismatch_not_compared_chips(self):
        c, w, _, hashed = make()
        self.assertIsNone(c.chip())
        load(c)
        self.assertEqual(hashed, ["/x/Win11.iso"])
        self.assertEqual(c.status, ci.READY)
        self.assertEqual(c.chip(), ("not_compared", "iso.chip.not_compared"))
        self.assertTrue(c.show_unverified_banner())
        c.set_hash_text(H1.upper())
        self.assertEqual(c.chip(), ("match", "iso.chip.match"))
        self.assertFalse(c.show_unverified_banner())
        c.set_hash_text(H2)
        self.assertEqual(c.chip(), ("mismatch", "iso.chip.mismatch"))
        self.assertFalse(c.show_unverified_banner())

    def test_next_gating(self):
        c, w, _, _ = make()
        self.assertTrue(w.next())
        self.assertEqual(w.step, "iso")
        self.assertFalse(w.can_next())
        load(c)
        self.assertFalse(w.can_next())  # not compared: needs the opt-in
        w.set_allow_unverified(True)
        self.assertTrue(w.can_next())
        c.set_hash_text(H2)
        self.assertFalse(w.can_next())  # a mismatch can never be waved through
        c.set_hash_text(H1)
        self.assertTrue(w.can_next())

    def test_not_a_windows_iso_blocks_even_with_matching_hash(self):
        c, w, _, _ = make(rep=report(windows=False))
        c.set_hash_text(H1)
        load(c)
        self.assertFalse(w.iso_ready())
        self.assertEqual(c.notices()[0][1], "inspect.notwindows")

    def test_bad_hash_text_is_not_compared(self):
        c, w, _, _ = make()
        load(c)
        c.set_hash_text("12345")
        self.assertTrue(w.state.hash_invalid)
        self.assertEqual(c.chip()[0], "not_compared")
        w.set_allow_unverified(True)
        self.assertFalse(w.iso_ready())

    def test_choosing_another_file_resets_everything(self):
        c, w, _, _ = make()
        load(c)
        w.set_allow_unverified(True)
        c.set_path("/x/other.iso")
        self.assertIsNone(w.state.computed_hash)
        self.assertFalse(w.state.allow_unverified)
        self.assertEqual(c.status, ci.WORKING)
        c.set_path("")
        self.assertEqual((c.status, w.state.iso_path), (ci.IDLE, None))

    def test_hash_error_is_reported(self):
        def boom(path, progress=None, cancel=None):
            raise OSError("no such file")
        c, w, _, _ = make(hasher=boom)
        load(c)
        self.assertEqual((c.status, c.error), (ci.ERROR, "no such file"))
        self.assertFalse(w.iso_ready())

    def test_progress_fraction(self):
        c, _, _, _ = make()
        self.assertEqual(c.fraction(), 0.0)
        load(c)
        self.assertEqual((c.progress, c.fraction()), ((40, 40), 1.0))


class ThreadedTests(unittest.TestCase):
    def wait(self, c, status):
        end = time.time() + 5
        while c.status != status and time.time() < end:
            c.poll()
            time.sleep(0.005)
        self.assertEqual(c.status, status)

    def test_cancel_stops_the_worker(self):
        gate, started, ids = threading.Event(), threading.Event(), []

        def slow(path, progress=None, cancel=None):
            ids.append(threading.current_thread())
            started.set()
            while not cancel():
                gate.wait(0.005)
            raise verify.Cancelled()
        c, w, _, _ = make(hasher=slow, spawn=ci.spawn_thread)
        c.set_path("/x/Win11.iso")
        self.assertTrue(started.wait(5))
        self.assertEqual(c.status, ci.WORKING)
        c.cancel()
        self.wait(c, ci.CANCELLED)
        self.assertIsNot(ids[0], threading.current_thread())
        self.assertIsNone(w.state.computed_hash)
        self.assertFalse(w.iso_ready())

    def test_stale_result_of_replaced_job_is_ignored(self):
        gate = threading.Event()

        def hasher(path, progress=None, cancel=None):
            if path.endswith("old.iso"):
                gate.wait(5)
                return H2
            return H1
        c, w, _, _ = make(hasher=hasher, spawn=ci.spawn_thread)
        c.set_path("/x/old.iso")
        c.set_path("/x/new.iso")
        self.wait(c, ci.READY)
        gate.set()
        time.sleep(0.05)
        c.poll()
        self.assertEqual((w.state.iso_path, w.state.computed_hash), ("/x/new.iso", H1))


class NoticesTests(unittest.TestCase):
    def keys(self, c):
        return [n[1] for n in c.notices()]

    def test_plain_windows_iso(self):
        c, _, _, _ = make()
        load(c)
        self.assertEqual(self.keys(c), ["inspect.windows", "iso.image"])

    def test_big_wim_split_notice_and_missing_wimlib(self):
        c, w, _, _ = make(rep=report(size=5 * GIB), have=("7z",))
        load(c)
        self.assertTrue(w.split_notice())
        ks = self.keys(c)
        self.assertIn("iso.split", ks)
        miss = [n for n in c.notices() if n[1] == "write.missing"]
        self.assertEqual([m[2]["tool"] for m in miss], ["wimlib-imagex"])
        self.assertIn("wimtools", miss[0][2]["hint"])

    def test_missing_7z_is_undetermined(self):
        r = report(windows=None, tool=None)
        c, _, _, _ = make(rep=r, have=())
        load(c)
        self.assertEqual(c.notices()[0][1], "inspect.undetermined")
        self.assertIn("7z", [n[2].get("tool") for n in c.notices()])

    def test_windows_needs_no_wimlib(self):
        c, _, _, _ = make(rep=report(size=5 * GIB), platform="win32", have=("7z",))
        load(c)
        self.assertNotIn("write.missing", self.keys(c))

    def test_unknown_size_notice(self):
        c, _, _, _ = make(rep=report(size=None))
        load(c)
        self.assertIn("iso.split_unknown", self.keys(c))


if __name__ == "__main__":
    unittest.main()
