import unittest

from windows_usb_forge import plan as pl
from windows_usb_forge.devices import Device

GIB = 1024 ** 3
USB = Device("sdb", "/dev/sdb", 32 * 10 ** 9, "Cruzer", "SanDisk", "usb", True, True)
NVME = Device("mmcblk0", "/dev/mmcblk0", 16 * 10 ** 9, hotplug=True)
WIN = Device("PhysicalDrive2", "\\\\.\\PHYSICALDRIVE2", 32 * 10 ** 9, "SanDisk", "", "usb", True)
ISO = "/home/u/Win11.iso"


def argvs(plan):
    return [s.argv for s in plan.steps]


def idx(plan, tool, sub=None):
    for i, s in enumerate(plan.steps):
        if s.argv[0] == tool and (sub is None or sub in s.argv):
            return i
    raise AssertionError("missing %s" % tool)


class LinuxPlanTests(unittest.TestCase):
    def plan(self, dev=USB, **kw):
        kw.setdefault("wim_size", 5 * GIB)
        return pl.build_linux_plan(dev, ISO, "/tmp/wuf", **kw)

    def test_core_commands(self):
        p = self.plan()
        a = argvs(p)
        self.assertIn(["wipefs", "--all", "/dev/sdb"], a)
        self.assertIn(["mkfs.vfat", "-F", "32", "-n", "WINUSB", "/dev/sdb1"], a)
        self.assertEqual(p.tools[:2], ["wipefs", "parted"])
        self.assertTrue(any(x[:5] == ["parted", "-s", "/dev/sdb", "mklabel", "gpt"] for x in a))

    def test_order_wipe_before_format_before_copy_before_split_before_umount(self):
        p = self.plan()
        order = [idx(p, "wipefs"), idx(p, "parted"), idx(p, "mkfs.vfat"), idx(p, "rsync"),
                 idx(p, "wimlib-imagex"), idx(p, "sync"), idx(p, "umount", "/tmp/wuf/usb")]
        self.assertEqual(order, sorted(order))

    def test_iso_mounted_as_udf_readonly(self):
        a = argvs(self.plan())
        self.assertIn(["mount", "-t", "udf", "-o", "loop,ro", ISO, "/tmp/wuf/iso"], a)

    def test_split_command_and_exclude(self):
        p = self.plan()
        self.assertTrue(p.split)
        rs = p.steps[idx(p, "rsync")].argv
        self.assertIn("--exclude=/sources/install.wim", rs)
        self.assertIn(["wimlib-imagex", "split", "/tmp/wuf/iso/sources/install.wim",
                       "/tmp/wuf/usb/sources/install.swm", "3800"], argvs(p))

    def test_no_split_when_small(self):
        p = self.plan(wim_size=3 * GIB)
        self.assertFalse(p.split)
        self.assertNotIn("wimlib-imagex", p.tools)
        self.assertNotIn("--exclude=/sources/install.wim", p.steps[idx(p, "rsync")].argv)

    def test_force_split_and_unknown_size_split(self):
        self.assertTrue(self.plan(wim_size=GIB, force_split=True).split)
        self.assertTrue(self.plan(wim_size=None).split)

    def test_fat32_boundary(self):
        self.assertFalse(pl.needs_split("wim", 4 * GIB - 1))
        self.assertTrue(pl.needs_split("wim", 4 * GIB))

    def test_esd_copied_not_split(self):
        p = self.plan(image="esd", wim_size=3 * GIB)
        self.assertFalse(p.split)

    def test_esd_too_big_refused(self):
        with self.assertRaises(pl.PlanError):
            self.plan(image="esd", wim_size=5 * GIB)

    def test_cleanup_steps_flagged(self):
        p = self.plan()
        clean = [s.argv[0] for s in p.steps if s.cleanup]
        self.assertEqual(clean, ["umount", "umount", "rmdir"])

    def test_destructive_flags(self):
        p = self.plan()
        d = [s.argv[0] for s in p.steps if s.destructive]
        self.assertEqual(d, ["wipefs", "parted", "mkfs.vfat"])

    def test_mmc_partition_naming(self):
        p = self.plan(NVME)
        self.assertIn(["mkfs.vfat", "-F", "32", "-n", "WINUSB", "/dev/mmcblk0p1"], argvs(p))

    def test_mounted_partitions_unmounted_first(self):
        dev = Device("sdb", "/dev/sdb", 32 * 10 ** 9, transport="usb", mounted_parts=[("/dev/sdb1", "/media/x")])
        p = self.plan(dev)
        self.assertEqual(p.steps[0].argv, ["umount", "/dev/sdb1"])

    def test_7z_mode(self):
        p = self.plan(use_7z=True)
        a = argvs(p)
        self.assertNotIn("rsync", p.tools)
        self.assertIn(["7z", "x", "-y", "-o/tmp/wuf/usb", ISO, "-x!sources/install.wim"], a)
        self.assertIn(["7z", "e", "-y", "-o/tmp/wuf", ISO, "sources/install.wim"], a)
        self.assertIn(["wimlib-imagex", "split", "/tmp/wuf/install.wim",
                       "/tmp/wuf/usb/sources/install.swm", "3800"], a)
        self.assertLess(idx(p, "mount"), idx(p, "7z"))
        self.assertIn(["rm", "-f", "/tmp/wuf/install.wim"], a)

    def test_only_target_device_is_touched(self):
        p = self.plan()
        for s in p.steps:
            if s.destructive:
                self.assertTrue(any(x.startswith("/dev/sdb") for x in s.argv))

    def test_render_mentions_erase_and_quotes(self):
        p = pl.build_linux_plan(USB, "/home/u/My Win.iso", "/tmp/w", wim_size=GIB)
        txt = p.render()
        self.assertIn("ERASED", txt)
        self.assertIn("'/home/u/My Win.iso'", txt)

    def test_missing_tools_reports_install_hint(self):
        p = self.plan()
        miss = pl.missing_tools(p, which=lambda t: None if t == "wimlib-imagex" else "/bin/" + t)
        self.assertEqual([m[0] for m in miss], ["wimlib-imagex"])
        self.assertIn("wimtools", miss[0][1])
        self.assertEqual(pl.missing_tools(p, which=lambda t: "/x"), [])

    def test_every_tool_has_install_hint(self):
        for kw in ({}, {"use_7z": True}):
            for t in self.plan(**kw).tools:
                self.assertIn(t, pl.INSTALL_TOOLS)


class WindowsPlanTests(unittest.TestCase):
    def plan(self, **kw):
        kw.setdefault("wim_size", 5 * GIB)
        return pl.build_windows_plan(WIN, "C:\\ISO\\Win11's.iso", **kw)

    def test_prep_script(self):
        s = self.plan().steps[0]
        script = s.argv[-1]
        self.assertTrue(s.destructive)
        for needle in ("Clear-Disk -Number 2", "Initialize-Disk -Number 2 -PartitionStyle GPT",
                       "New-Partition -DiskNumber 2", "Format-Volume -FileSystem FAT32",
                       "WINUSB"):
            self.assertIn(needle, script)
        self.assertEqual(s.argv[0], "powershell")

    def test_copy_script_split(self):
        script = self.plan().steps[1].argv[-1]
        for needle in ("Mount-DiskImage", "robocopy", "/XF install.wim", "/Split-Image",
                       "/FileSize:3800", "install.swm", "Dismount-DiskImage", "finally"):
            self.assertIn(needle, script)
        self.assertIn("'C:\\ISO\\Win11''s.iso'", script)

    def test_no_split_when_small(self):
        script = self.plan(wim_size=GIB).steps[1].argv[-1]
        self.assertNotIn("Split-Image", script)
        self.assertNotIn("/XF", script)

    def test_tools(self):
        self.assertEqual(self.plan().tools, ["powershell"])

    def test_only_target_disk_number_used(self):
        for s in self.plan().steps:
            self.assertNotIn("Number 0", s.argv[-1])

    def test_build_plan_dispatch(self):
        self.assertEqual(pl.build_plan("win32", WIN, ISO).platform, "windows")
        self.assertEqual(pl.build_plan("linux", USB, ISO, "/t").platform, "linux")
        with self.assertRaises(pl.PlanError):
            pl.build_plan("linux", USB, ISO)

    def test_ps_quote(self):
        self.assertEqual(pl.ps_quote("a'b"), "'a''b'")


if __name__ == "__main__":
    unittest.main()
