import json
import unittest

from windows_usb_forge import devices as dv
from windows_usb_forge.proc import CommandResult

GB = 10 ** 9


def blk(name, size, type="disk", tran=None, rm=False, hotplug=False, mps=(None,), children=None,
        model="M", vendor="V", pkname=None):
    d = {"name": name, "path": "/dev/" + name, "size": size, "model": model, "vendor": vendor,
         "tran": tran, "rm": rm, "hotplug": hotplug, "type": type, "mountpoints": list(mps),
         "pkname": pkname}
    if children:
        d["children"] = children
    return d


def lsblk(*devs):
    return json.dumps({"blockdevices": list(devs)})


SYSTEM = blk("nvme0n1", 512 * GB, tran="nvme", children=[
    blk("nvme0n1p1", GB, "part", mps=["/boot/efi"]),
    blk("nvme0n1p2", 500 * GB, "part", mps=["/"])])
USB = blk("sdb", 32 * GB, tran="usb", rm=True, hotplug=True, children=[
    blk("sdb1", 32 * GB, "part", mps=["/media/u/DATA"])])
USB_SSD = blk("sdc", 500 * GB, tran="usb", hotplug=True)
SD = blk("mmcblk0", 16 * GB, rm=False, hotplug=True, children=[blk("mmcblk0p1", 16 * GB, "part")])
LOOP = blk("loop0", 100 * 1024 ** 2, "loop", mps=["/snap/core"])
SATA = blk("sda", 1000 * GB, tran="sata", children=[blk("sda1", 1000 * GB, "part", mps=["/mnt/data"])])


class LsblkTests(unittest.TestCase):
    def parse(self, *devs):
        return {d.id: d for d in dv.parse_lsblk(lsblk(*devs))}

    def test_basic_fields(self):
        d = self.parse(USB)["sdb"]
        self.assertEqual((d.path, d.size, d.transport, d.removable, d.hotplug),
                         ("/dev/sdb", 32 * GB, "usb", True, True))
        self.assertTrue(d.external)
        self.assertIsNone(d.system_reason)
        self.assertEqual(d.mounted_parts, [("/dev/sdb1", "/media/u/DATA")])

    def test_loop_ignored(self):
        self.assertNotIn("loop0", self.parse(LOOP, USB))

    def test_system_disk_marked(self):
        d = self.parse(SYSTEM)["nvme0n1"]
        self.assertTrue(d.system_reason)
        self.assertFalse(d.external)

    def test_luks_lvm_children_mounting_root(self):
        crypt = blk("cryptroot", 400 * GB, "crypt", mps=["/"],
                    children=[blk("vg-root", 300 * GB, "lvm", mps=["/"])])
        sda = blk("sda", 500 * GB, tran="sata", children=[
            blk("sda1", 500 * GB, "part", children=[crypt])])
        self.assertEqual(self.parse(sda)["sda"].system_reason, "/")

    def test_swap_on_disk_is_system(self):
        d = blk("sdd", 100 * GB, tran="sata", children=[blk("sdd1", GB, "part", mps=["[SWAP]"])])
        self.assertEqual(self.parse(d)["sdd"].system_reason, "swap")

    def test_home_and_boot_are_system(self):
        for mp in ("/home", "/boot", "/boot/efi", "/var/lib", "/usr"):
            d = blk("sde", 100 * GB, tran="usb", children=[blk("sde1", GB, "part", mps=[mp])])
            self.assertTrue(self.parse(d)["sde"].system_reason, mp)

    def test_live_medium_is_system(self):
        d = blk("sdb", 16 * GB, tran="usb", children=[blk("sdb1", GB, "part", mps=["/run/live/medium"])])
        self.assertTrue(self.parse(d)["sdb"].system_reason)

    def test_flat_list_with_pkname(self):
        flat = [blk("sda", 100 * GB, tran="sata"),
                blk("sda1", GB, "part", mps=["/"], pkname="sda"),
                blk("sdb", 32 * GB, tran="usb"),
                blk("sdb1", 32 * GB, "part", pkname="sdb")]
        d = self.parse(*flat)
        self.assertEqual(d["sda"].system_reason, "/")
        self.assertIsNone(d["sdb"].system_reason)

    def test_old_mountpoint_key_and_string_flags(self):
        node = {"name": "sdb", "size": "32000000000", "type": "disk", "tran": "usb", "rm": "1",
                "hotplug": "0", "mountpoint": None,
                "children": [{"name": "sdb1", "type": "part", "mountpoint": "/", "size": "1"}]}
        d = dv.parse_lsblk(json.dumps({"blockdevices": [node]}))[0]
        self.assertTrue(d.removable)
        self.assertEqual(d.size, 32 * GB)
        self.assertEqual(d.system_reason, "/")

    def test_nvme_partition_path(self):
        self.assertEqual(dv.partition_path("/dev/nvme0n1"), "/dev/nvme0n1p1")
        self.assertEqual(dv.partition_path("/dev/mmcblk0", 2), "/dev/mmcblk0p2")
        self.assertEqual(dv.partition_path("/dev/sdb"), "/dev/sdb1")

    def test_empty(self):
        self.assertEqual(dv.parse_lsblk(lsblk()), [])


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.devs = dv.parse_lsblk(lsblk(SYSTEM, USB, USB_SSD, SD, SATA, LOOP))

    def ids(self, **kw):
        ok, bad = dv.split_candidates(self.devs, **kw)
        return sorted(d.id for d in ok), {d.id: w for d, w in bad}

    def test_default_offers_only_external(self):
        ok, bad = self.ids(iso_size=5 * GB)
        self.assertEqual(ok, ["mmcblk0", "sdb", "sdc"])  # SD reader, USB stick, USB-attached SSD
        self.assertIn("fixed_disk", bad["sda"])
        self.assertIn("fixed_disk", bad["nvme0n1"])

    def test_system_never_offered_even_with_allow_fixed(self):
        ok, bad = self.ids(iso_size=5 * GB, allow_fixed_disk=True)
        self.assertNotIn("nvme0n1", ok)
        self.assertTrue(any(w.startswith("system:") for w in bad["nvme0n1"]))
        self.assertIn("sda", ok)

    def test_allow_fixed_offers_data_disk(self):
        self.assertIn("sda", self.ids(allow_fixed_disk=True)[0])

    def test_too_small(self):
        small = dv.parse_lsblk(lsblk(blk("sdz", 4 * GB, tran="usb", hotplug=True)))
        self.assertEqual(dv.classify(small[0]), ["too_small"])

    def test_min_size_is_iso_plus_margin_and_at_least_8gb(self):
        self.assertEqual(dv.min_size(0), 8 * GB)
        self.assertEqual(dv.min_size(1 * GB), 8 * GB)
        self.assertEqual(dv.min_size(10 * GB), 10 * GB + dv.MARGIN)

    def test_iso_size_excludes_small_stick(self):
        sticks = dv.parse_lsblk(lsblk(blk("sdz", 8 * GB, tran="usb", hotplug=True)))
        self.assertEqual(dv.classify(sticks[0], 7 * GB + 600 * 1024 ** 2), ["too_small"])
        self.assertEqual(dv.classify(sticks[0], 5 * GB), [])

    def test_zero_size_reader(self):
        d = dv.parse_lsblk(lsblk(blk("sdq", 0, tran="usb", hotplug=True)))[0]
        self.assertIn("no_media", dv.classify(d))

    def test_find_device(self):
        self.assertEqual(dv.find_device(self.devs, "/dev/sdb").id, "sdb")
        self.assertEqual(dv.find_device(self.devs, " SDB ").id, "sdb")
        self.assertIsNone(dv.find_device(self.devs, "/dev/sdx"))
        self.assertIsNone(dv.find_device(self.devs, ""))

    def test_to_dict_json(self):
        json.dumps([d.to_dict() for d in self.devs])


def win_json(disks, sysdisk=0):
    return json.dumps({"system_disk": sysdisk, "disks": disks})


class WindowsTests(unittest.TestCase):
    DISKS = [
        {"Number": 0, "FriendlyName": "Samsung SSD", "Size": 512 * GB, "BusType": "NVMe",
         "IsBoot": True, "IsSystem": True},
        {"Number": 1, "FriendlyName": "Data HDD", "Size": 2000 * GB, "BusType": "SATA",
         "IsBoot": False, "IsSystem": False},
        {"Number": 2, "FriendlyName": "SanDisk Ultra", "Size": 32 * GB, "BusType": "USB",
         "IsBoot": False, "IsSystem": False},
        {"Number": 3, "FriendlyName": "SD Card", "Size": 16 * GB, "BusType": "SD"},
    ]

    def test_parse_and_ids(self):
        devs = dv.parse_windows_disks(win_json(self.DISKS))
        self.assertEqual([d.id for d in devs], ["PhysicalDrive0", "PhysicalDrive1", "PhysicalDrive2",
                                                "PhysicalDrive3"])
        self.assertEqual(devs[2].path, "\\\\.\\PHYSICALDRIVE2")

    def test_selection(self):
        devs = dv.parse_windows_disks(win_json(self.DISKS))
        ok, bad = dv.split_candidates(devs, 5 * GB)
        self.assertEqual([d.id for d in ok], ["PhysicalDrive2", "PhysicalDrive3"])
        ok2, _ = dv.split_candidates(devs, 5 * GB, allow_fixed_disk=True)
        self.assertEqual([d.id for d in ok2], ["PhysicalDrive1", "PhysicalDrive2", "PhysicalDrive3"])

    def test_system_disk_number_wins_even_if_flags_missing(self):
        disks = [{"Number": 4, "FriendlyName": "X", "Size": 100 * GB, "BusType": "USB"}]
        d = dv.parse_windows_disks(win_json(disks, sysdisk=4))[0]
        self.assertTrue(d.system_reason)
        self.assertTrue(dv.classify(d))

    def test_bare_list_and_single_object(self):
        self.assertEqual(len(dv.parse_windows_disks(json.dumps(self.DISKS))), 4)
        one = json.dumps({"system_disk": 0, "disks": self.DISKS[2]})
        self.assertEqual(dv.parse_windows_disks(one)[0].id, "PhysicalDrive2")

    def test_find_by_either_name(self):
        devs = dv.parse_windows_disks(win_json(self.DISKS))
        self.assertEqual(dv.find_device(devs, "physicaldrive2").id, "PhysicalDrive2")
        self.assertEqual(dv.find_device(devs, "\\\\.\\PHYSICALDRIVE2").id, "PhysicalDrive2")


class ListTests(unittest.TestCase):
    def test_list_linux_calls_lsblk(self):
        seen = []

        def runner(argv):
            seen.append(argv)
            return CommandResult(0, lsblk(USB), "")

        devs = dv.list_devices("linux", runner)
        self.assertEqual(seen[0][:2], ["lsblk", "--json"])
        self.assertIn("MOUNTPOINTS", seen[0][-1])
        self.assertEqual(devs[0].id, "sdb")

    def test_list_windows_uses_powershell(self):
        seen = []

        def runner(argv):
            seen.append(argv)
            return CommandResult(0, win_json(WindowsTests.DISKS), "")

        dv.list_devices("win32", runner)
        self.assertEqual(seen[0][0], "powershell")
        self.assertIn("Get-Disk", seen[0][-1])

    def test_list_failure(self):
        with self.assertRaises(RuntimeError):
            dv.list_devices("linux", lambda a: CommandResult(1, "", "boom"))


if __name__ == "__main__":
    unittest.main()
