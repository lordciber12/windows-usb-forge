import json
import os
import tempfile
import unittest

from windows_usb_forge import collectors as c
from windows_usb_forge import readiness
from windows_usb_forge.proc import CommandResult

WIN = {"secure_boot": True, "firmware_type": None, "tpm_present": True, "tpm_enabled": True,
       "tpm_spec": "2.0, 0, 1.38", "ram": 17050000000, "cpu_name": "Intel(R) Core(TM) i7-10700 ",
       "cpu_cores": 8, "cpu_mhz": 2904, "cpu_arch": 9, "cpu_width": 64,
       "disks": [{"MediaType": "Fixed hard disk media", "Size": 512105932800, "InterfaceType": "SCSI"},
                 {"MediaType": "Removable Media", "Size": 64000000000, "InterfaceType": "USB"}]}


class WindowsTests(unittest.TestCase):
    def test_parse_good(self):
        f = c.parse_windows_json(json.dumps(WIN))
        self.assertEqual(f["secure_boot"], "enabled")
        self.assertTrue(f["uefi"])
        self.assertEqual(f["tpm_version"], "2.0")
        self.assertEqual(f["disk_bytes"], 512105932800)
        self.assertEqual(f["cpu_name"], "Intel(R) Core(TM) i7-10700")
        self.assertTrue(f["is_64bit"])
        self.assertEqual(readiness.evaluate(f).overall, readiness.PASS)

    def test_legacy_bios(self):
        f = c.parse_windows_json(json.dumps(dict(WIN, secure_boot="unsupported", firmware_type="Legacy")))
        self.assertEqual(f["secure_boot"], "unsupported")
        self.assertFalse(f["uefi"])

    def test_secure_boot_unreadable_is_unknown(self):
        f = c.parse_windows_json(json.dumps(dict(WIN, secure_boot=None)))
        self.assertIsNone(f["secure_boot"])
        self.assertIsNone(f["uefi"])

    def test_secure_boot_off(self):
        f = c.parse_windows_json(json.dumps(dict(WIN, secure_boot=False)))
        self.assertEqual(f["secure_boot"], "disabled")
        self.assertTrue(f["uefi"])

    def test_single_disk_object(self):
        f = c.parse_windows_json(json.dumps(dict(WIN, disks=WIN["disks"][0])))
        self.assertEqual(f["disk_bytes"], 512105932800)

    def test_garbage(self):
        for bad in ("", "not json", "[1,2]", "null"):
            self.assertEqual(c.parse_windows_json(bad), {})

    def test_missing_tpm(self):
        f = c.parse_windows_json(json.dumps(dict(WIN, tpm_present=False, tpm_spec=None)))
        self.assertIsNone(f["tpm_version"])
        self.assertFalse(f["tpm_present"])

    def test_collect_windows_uses_powershell_and_fake_runner(self):
        calls = []

        def runner(argv):
            calls.append(argv)
            return CommandResult(0, json.dumps(WIN), "")

        f = c.collect("win32", runner)
        self.assertTrue(f["uefi"])
        self.assertEqual(calls[0][0], "powershell")
        for needle in ("Get-Tpm", "Confirm-SecureBootUEFI", "Win32_ComputerSystem",
                       "Win32_Processor", "Win32_DiskDrive", "firmware_type", "ConvertTo-Json"):
            self.assertIn(needle, calls[0][-1])

    def test_collect_windows_failure(self):
        self.assertEqual(c.collect("win32", lambda a: CommandResult(1, "", "x")), {})
        self.assertEqual(c.collect("win32", lambda a: CommandResult(127, "", "nf")), {})


CPUINFO = """processor\t: 0
model name\t: AMD Ryzen 5 5600X 6-Core Processor
cpu MHz\t\t: 3700.000
flags\t\t: fpu vme lm sse2

processor\t: 1
model name\t: AMD Ryzen 5 5600X 6-Core Processor
flags\t\t: fpu vme lm sse2
"""
LSBLK = {"blockdevices": [{"name": "nvme0n1", "size": 512110190592, "type": "disk", "rm": False},
                          {"name": "sdb", "size": 64000000000, "type": "disk", "rm": True},
                          {"name": "loop0", "size": 9, "type": "loop", "rm": False},
                          {"name": "zram0", "size": 8 * 10 ** 12, "type": "disk", "rm": False}]}


def make_root(efi=True, sb=1, tpm="2", mem=16 * 1024 * 1024):
    root = tempfile.mkdtemp()

    def w(rel, data, mode="w"):
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, mode) as fh:
            fh.write(data)

    if efi:
        w("sys/firmware/efi/efivars/" + c.SB_VAR, bytes([6, 0, 0, 0, sb]) if sb is not None else b"", "wb")
        os.makedirs(os.path.join(root, "sys/firmware/efi"), exist_ok=True)
    if tpm:
        w("sys/class/tpm/tpm0/tpm_version_major", tpm + "\n")
    w("proc/meminfo", "MemTotal:       %d kB\nMemFree: 1 kB\n" % mem)
    w("proc/cpuinfo", CPUINFO)
    return root


def lsblk(argv):
    return CommandResult(0, json.dumps(LSBLK), "")


class LinuxTests(unittest.TestCase):
    def test_good(self):
        f = c.collect_linux(lsblk, make_root(), machine="x86_64")
        self.assertTrue(f["uefi"])
        self.assertEqual(f["secure_boot"], "enabled")
        self.assertEqual(f["tpm_version"], "2.0")
        self.assertEqual(f["ram_bytes"], 16 * 1024 ** 3)
        self.assertEqual(f["disk_bytes"], 512110190592)
        self.assertEqual(f["cpu_cores"], 2)
        self.assertEqual(f["cpu_mhz"], 3700)
        self.assertTrue(f["is_64bit"])
        self.assertEqual(readiness.evaluate(f).overall, readiness.PASS)

    def test_secure_boot_off(self):
        f = c.collect_linux(lsblk, make_root(sb=0))
        self.assertEqual(f["secure_boot"], "disabled")

    def test_secure_boot_unreadable(self):
        f = c.collect_linux(lsblk, make_root(sb=None))
        self.assertIsNone(f["secure_boot"])

    def test_legacy_bios(self):
        f = c.collect_linux(lsblk, make_root(efi=False))
        self.assertFalse(f["uefi"])
        self.assertEqual(f["secure_boot"], "unsupported")

    def test_tpm1(self):
        self.assertEqual(c.collect_linux(lsblk, make_root(tpm="1"))["tpm_version"], "1.2")

    def test_no_tpm(self):
        f = c.collect_linux(lsblk, make_root(tpm=None))
        self.assertFalse(f["tpm_present"])
        self.assertEqual(readiness.evaluate(f).items[0].status, readiness.FAIL)

    def test_tpm_dir_without_version(self):
        root = make_root(tpm=None)
        os.makedirs(os.path.join(root, "sys/class/tpm/tpm0"))
        f = c.collect_linux(lsblk, root)
        self.assertTrue(f["tpm_present"])
        self.assertIsNone(f["tpm_version"])

    def test_lsblk_failure(self):
        f = c.collect_linux(lambda a: CommandResult(127, "", "nf"), make_root())
        self.assertIsNone(f["disk_bytes"])

    def test_missing_proc(self):
        f = c.collect_linux(lsblk, tempfile.mkdtemp(), machine="aarch64")
        self.assertIsNone(f["ram_bytes"])
        self.assertTrue(f["is_64bit"])

    def test_lsblk_sizes_ignores_removable_loop_zram(self):
        self.assertEqual(c.parse_lsblk_sizes(json.dumps(LSBLK)), 512110190592)
        self.assertIsNone(c.parse_lsblk_sizes("nope"))

    def test_runner_command(self):
        seen = []
        c.collect_linux(lambda a: seen.append(a) or CommandResult(0, "{}", ""), make_root())
        self.assertEqual(seen[0][0], "lsblk")

    def test_32bit_cpuinfo(self):
        f = c.parse_cpuinfo("processor : 0\nmodel name : x\nflags : fpu vme\n")
        self.assertFalse(f["is_64bit"])

    def test_dispatch_linux(self):
        f = c.collect("linux", lsblk, make_root())
        self.assertIn("uefi", f)


if __name__ == "__main__":
    unittest.main()
