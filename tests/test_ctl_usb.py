import unittest

from windows_usb_forge import isoinfo
from windows_usb_forge.devices import Device, MARGIN
from windows_usb_forge.gui import ctl_usb as cu
from windows_usb_forge.gui.jobs import spawn_inline
from windows_usb_forge.wizard import WizardController

GB = 10 ** 9
GIB = 1024 ** 3
USB32 = Device("sdb", "/dev/sdb", 32 * GB, "Cruzer", "SanDisk", "usb", True, True)
USB64 = Device("sdd", "/dev/sdd", 64 * GB, "Extreme", "SanDisk", "usb", True, True)
SMALL = Device("sde", "/dev/sde", 4 * GB, "Tiny", "", "usb", True, True)
SYSTEM = Device("sdf", "/dev/sdf", 64 * GB, "Boot", "", "usb", True, True, ["/"], "/")
NVME = Device("nvme0n1", "/dev/nvme0n1", 512 * GB, "Samsung SSD", "", "nvme", False, False)
SATA = Device("sdg", "/dev/sdg", 1000 * GB, "WD Blue", "", "sata", False, False)
EMPTY = Device("sdh", "/dev/sdh", 0, "Card reader", "", "usb", True, True)
ALL = [USB32, SMALL, SYSTEM, NVME, SATA, EMPTY, USB64]


def make(devs=ALL, iso_size=5 * GIB, **kw):
    w = WizardController(env={})
    w.set_iso("/x/Win11.iso")
    w.index = w.visible_steps().index("usb")
    rep = isoinfo.IsoReport("/x/Win11.iso")
    rep.size = iso_size
    w.set_iso_report(rep)
    c = cu.UsbController(w, lister=kw.pop("lister", lambda platform: list(devs)), platform="linux",
                         spawn=kw.pop("spawn", spawn_inline), **kw)
    return c, w


def loaded(**kw):
    c, w = make(**kw)
    c.refresh()
    c.poll()
    return c, w


class ListingTests(unittest.TestCase):
    def test_only_safe_removable_big_enough_offered(self):
        c, w = loaded()
        self.assertEqual([d.id for d in c.candidates], ["sdb", "sdd"])
        self.assertEqual(c.status, cu.READY)
        reasons = {d.id: why for d, why in c.refused}
        self.assertIn("too_small", reasons["sde"])
        self.assertIn("system:/", reasons["sdf"])
        self.assertIn("fixed_disk", reasons["nvme0n1"])
        self.assertIn("fixed_disk", reasons["sdg"])
        self.assertIn("no_media", reasons["sdh"])

    def test_nothing_preselected_even_with_one_candidate(self):
        c, w = loaded(devs=[USB32])
        self.assertEqual(len(c.cards()), 1)
        self.assertIsNone(c.selected)
        self.assertIsNone(w.state.device)
        self.assertFalse(c.can_confirm())
        self.assertFalse(w.can_next())

    def test_never_allows_fixed_disks(self):
        c, w = loaded(devs=[NVME, SATA])
        self.assertEqual(c.candidates, [])
        self.assertTrue(c.empty())

    def test_size_margin_over_iso(self):
        big_iso = 32 * GB  # 32 GB device holds the ISO but not ISO + margin
        c, _ = loaded(devs=[USB32, USB64], iso_size=big_iso)
        self.assertEqual([d.id for d in c.candidates], ["sdd"])
        self.assertEqual(c.min_size(), big_iso + MARGIN)
        exact = 32 * GB - MARGIN
        c, _ = loaded(devs=[USB32], iso_size=exact)
        self.assertEqual(len(c.candidates), 1)
        c, _ = loaded(devs=[USB32], iso_size=exact + 1)
        self.assertEqual(c.candidates, [])

    def test_iso_size_falls_back_to_file_size(self):
        c, w = make(devs=[USB32], getsize=lambda p: 40 * GB)
        w.set_iso_report(None)
        self.assertEqual(c.iso_size(), 40 * GB)
        c2, w2 = make(getsize=lambda p: (_ for _ in ()).throw(OSError("gone")))
        w2.set_iso_report(None)
        self.assertEqual(c2.iso_size(), 0)

    def test_cards_text(self):
        c, _ = loaded()
        card = c.cards()[0]
        self.assertEqual((card["size"], card["bus"], card["path"], card["title"]),
                         ("32.0 GB", "USB", "/dev/sdb", "SanDisk Cruzer"))
        self.assertFalse(card["selected"])
        self.assertEqual(cu.bus_name(Device("x", "/x", 1, removable=True)), "removable")
        self.assertEqual(cu.bus_name(Device("x", "/x", 1, transport="mmc")), "SD/MMC")

    def test_empty_state_and_error(self):
        c, _ = loaded(devs=[])
        self.assertTrue(c.empty())
        c, w = make(lister=lambda p: (_ for _ in ()).throw(RuntimeError("lsblk failed")))
        c.refresh()
        c.poll()
        self.assertEqual((c.status, c.error), (cu.ERROR, "lsblk failed"))
        self.assertTrue(c.empty())
        self.assertEqual(w.state.devices, [])

    def test_refresh_runs_in_worker_and_not_twice(self):
        jobs = []
        c, w = make(spawn=jobs.append)
        self.assertTrue(c.refresh())
        self.assertFalse(c.refresh())
        self.assertEqual(c.status, cu.WORKING)
        self.assertEqual(c.candidates, [])
        jobs[0]()
        self.assertTrue(c.poll())
        self.assertEqual(len(c.candidates), 2)
        self.assertTrue(c.refresh())

    def test_unplugged_selected_device_is_dropped(self):
        lists = [[USB32, USB64], [USB64]]
        c, w = make(lister=lambda p: lists.pop(0))
        c.refresh()
        c.poll()
        c.select(USB32)
        self.assertTrue(c.confirm("/dev/sdb"))
        c.refresh()
        c.poll()
        self.assertIsNone(c.selected)
        self.assertIsNone(w.state.confirmation)

    def test_stale_listing_ignored(self):
        jobs = []
        c, w = make(spawn=jobs.append)
        c.refresh()
        c._job += 1  # as if a newer listing superseded it
        jobs[0]()
        self.assertFalse(c.poll())
        self.assertEqual(c.candidates, [])


class SelectionConfirmTests(unittest.TestCase):
    def test_select_only_offered(self):
        c, w = loaded()
        for dev in (NVME, SYSTEM, SMALL):
            with self.assertRaises(ValueError):
                c.select(dev)
        self.assertIsNone(c.selected)
        c.select(USB32)
        self.assertIs(c.selected, USB32)
        self.assertTrue(c.can_confirm())
        self.assertTrue(c.cards()[0]["selected"])

    def test_confirmation_exact_only(self):
        c, w = loaded()
        c.select(USB32)
        self.assertEqual(c.token(), "/dev/sdb")
        for bad in ("", "yes", "y", "Y", "all", "yes to all", "sdb", "/dev/sdd", "/DEV/SDB", "/dev/sdb1", None):
            self.assertFalse(c.check_typed(bad), repr(bad))
            self.assertFalse(c.confirm(bad), repr(bad))
            self.assertIsNone(w.state.confirmation)
            self.assertFalse(w.can_next())
        self.assertTrue(c.check_typed("/dev/sdb"))
        self.assertIsNone(w.state.confirmation)  # check_typed stores nothing
        self.assertTrue(c.confirm("/dev/sdb"))
        self.assertEqual(w.state.confirmation.token, "/dev/sdb")
        self.assertTrue(w.can_next())

    def test_confirmation_does_not_carry_to_another_device(self):
        c, w = loaded()
        c.select(USB32)
        c.confirm("/dev/sdb")
        c.select(USB64)
        self.assertIsNone(w.state.confirmation)
        self.assertFalse(c.confirm("/dev/sdb"))
        self.assertFalse(w.can_next())

    def test_windows_token(self):
        win = Device("PhysicalDrive2", "\\\\.\\PHYSICALDRIVE2", 32 * GB, "USB DISK", "", "usb", True)
        c, w = loaded(devs=[win])
        c.select(win)
        self.assertEqual(c.token(), "PhysicalDrive2")
        self.assertFalse(c.check_typed("\\\\.\\PHYSICALDRIVE2"))
        self.assertFalse(c.check_typed("physicaldrive2"))
        self.assertTrue(c.confirm("PhysicalDrive2"))

    def test_modal_texts(self):
        c, _ = loaded()
        c.select(USB32)
        self.assertEqual(c.modal_texts(), ("SanDisk Cruzer", "32.0", "/dev/sdb", "/dev/sdb"))

    def test_no_selection_means_nothing_to_confirm(self):
        c, w = loaded()
        self.assertFalse(c.check_typed("/dev/sdb"))
        self.assertFalse(c.confirm("/dev/sdb"))
        self.assertIsNone(c.token())


if __name__ == "__main__":
    unittest.main()
