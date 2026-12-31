import os
import tempfile
import unittest

from windows_usb_forge import isoinfo as iso
from windows_usb_forge.proc import CommandResult

SEC = 2048


def vd(typ, ident, label=b""):
    b = bytearray(SEC)
    b[0] = typ
    b[1:6] = ident
    b[6] = 1
    if label:
        b[40:72] = label.ljust(32)
    return bytes(b)


def make_iso(path, udf=True, iso9660=True, label=b"CCCOMA_X64FRE"):
    data = bytearray(16 * SEC)
    if iso9660:
        data += vd(1, b"CD001", label)
    if iso9660:
        data += vd(255, b"CD001")  # real layout: terminator, then the UDF area
    if udf:
        data += vd(0, b"BEA01") + vd(0, b"NSR02") + vd(0, b"TEA01")
    with open(path, "wb") as f:
        f.write(data)


def slt(files):
    out = []
    for p, s in files:
        out.append("Path = %s\nFolder = -\nSize = %d\nPacked Size = %d\n" % (p, s, s))
    out.append("Path = sources\nFolder = +\nSize = 0\n")
    return "\n".join(out)


WIN_FILES = [("sources\\install.wim", 5 * 1024 ** 3), ("sources\\boot.wim", 500000),
             ("efi\\boot\\bootx64.efi", 1000), ("bootmgr", 400000), ("setup.exe", 99)]


class FsTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.p = os.path.join(self.d, "a.iso")

    def test_udf_bridge(self):
        make_iso(self.p)
        r = iso.detect_filesystems(self.p)
        self.assertTrue(r["udf"] and r["iso9660"])
        self.assertEqual(r["label"], "CCCOMA_X64FRE")

    def test_iso_only(self):
        make_iso(self.p, udf=False)
        r = iso.detect_filesystems(self.p)
        self.assertFalse(r["udf"])
        self.assertTrue(r["iso9660"])

    def test_not_iso(self):
        with open(self.p, "wb") as f:
            f.write(b"x" * 100000)
        r = iso.detect_filesystems(self.p)
        self.assertEqual((r["udf"], r["iso9660"]), (False, False))

    def test_tiny_file(self):
        with open(self.p, "wb") as f:
            f.write(b"abc")
        self.assertFalse(iso.detect_filesystems(self.p)["iso9660"])

    def test_udf_only(self):
        make_iso(self.p, iso9660=False)
        self.assertTrue(iso.detect_filesystems(self.p)["udf"])


class ParseTests(unittest.TestCase):
    def test_7z(self):
        f = iso.parse_7z_slt(slt(WIN_FILES))
        self.assertEqual(f["sources/install.wim"], 5 * 1024 ** 3)
        self.assertNotIn("sources", f)

    def test_7z_crlf(self):
        f = iso.parse_7z_slt(slt(WIN_FILES).replace("\n", "\r\n"))
        self.assertIn("efi/boot/bootx64.efi", f)

    def test_bsdtar(self):
        txt = ("-rw-r--r--  0 0      0   4294967296 Jan  1  2025 sources/install.wim\n"
               "drwxr-xr-x  0 0      0           0 Jan  1  2025 sources\n"
               "-r--r--r--  0 0      0      400000 Jan  1 12:00 ./bootmgr\n")
        f = iso.parse_bsdtar_tv(txt)
        self.assertEqual(f["sources/install.wim"], 4294967296)
        self.assertIn("bootmgr", f)
        self.assertNotIn("sources", f)

    def test_commands(self):
        self.assertEqual(iso.list_command("7z", "a.iso")[:2], ["7z", "l"])
        self.assertEqual(iso.list_command("bsdtar", "a.iso"), ["bsdtar", "-tvf", "a.iso"])
        with self.assertRaises(ValueError):
            iso.list_command("zip", "a")

    def test_analyze_big_wim(self):
        r = iso.IsoReport("x")
        iso.analyze(r, iso.parse_7z_slt(slt(WIN_FILES)))
        self.assertTrue(r.is_windows)
        self.assertTrue(r.wim_too_big_for_fat32)
        self.assertEqual(r.install_image, "wim")
        self.assertTrue(r.has_boot_wim and r.has_efi_boot and r.has_bootmgr)

    def test_fat32_boundary(self):
        for size, big in ((iso.FAT32_MAX, False), (iso.FAT32_MAX + 1, True)):
            r = iso.IsoReport("x")
            iso.analyze(r, {"sources/install.wim": size, "sources/boot.wim": 1, "bootmgr": 1})
            self.assertEqual(r.wim_too_big_for_fat32, big)

    def test_esd(self):
        r = iso.IsoReport("x")
        iso.analyze(r, {"sources/install.esd": 3 * 1024 ** 3, "sources/boot.wim": 1,
                        "efi/boot/bootx64.efi": 1})
        self.assertEqual(r.install_image, "esd")
        self.assertTrue(r.is_windows)
        self.assertFalse(r.wim_too_big_for_fat32)

    def test_esd_too_big_note(self):
        r = iso.IsoReport("x")
        iso.analyze(r, {"sources/install.esd": 5 * 1024 ** 3, "sources/boot.wim": 1, "bootmgr": 1})
        self.assertTrue(r.notes)

    def test_not_windows(self):
        r = iso.IsoReport("x")
        iso.analyze(r, {"casper/vmlinuz": 5, "boot/grub/grub.cfg": 1})
        self.assertFalse(r.is_windows)
        self.assertIsNone(r.install_image)

    def test_missing_efi_note(self):
        r = iso.IsoReport("x")
        iso.analyze(r, {"sources/install.wim": 1, "sources/boot.wim": 1, "bootmgr": 1})
        self.assertTrue(r.is_windows)
        self.assertTrue(any("UEFI" in n for n in r.notes))


WIMLIB = """WIM Information:
Image Count: 2
Index:                  1
Name:                   Windows 11 Home
Description:            Windows 11 Home
Index:                  2
Name:                   Windows 11 Pro
"""
DISM = "Index : 1\nName : Windows 10 Home\nDescription : x\n\nIndex : 2\nName : Windows 10 Pro\n"


class InspectTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.p = os.path.join(d, "a.iso")
        make_iso(self.p)
        self.calls = []

    def runner(self, out, rc=0):
        def run(argv):
            self.calls.append(argv)
            return CommandResult(rc, out, "")
        return run

    def test_with_7z(self):
        r = iso.inspect_iso(self.p, self.runner(slt(WIN_FILES)), lambda t: "/bin/" + t)
        self.assertTrue(r.is_windows and r.has_udf)
        self.assertEqual(r.tool, "7z")
        self.assertEqual(self.calls[0][0], "7z")

    def test_falls_back_to_bsdtar(self):
        txt = ("-rw-r--r-- 0 0 0 100 Jan  1  2025 sources/install.wim\n"
               "-rw-r--r-- 0 0 0 100 Jan  1  2025 sources/boot.wim\n"
               "-rw-r--r-- 0 0 0 100 Jan  1  2025 bootmgr\n")
        r = iso.inspect_iso(self.p, self.runner(txt), lambda t: t if t == "bsdtar" else None)
        self.assertEqual(r.tool, "bsdtar")
        self.assertTrue(r.is_windows)

    def test_no_tool_is_undetermined(self):
        r = iso.inspect_iso(self.p, self.runner(""), lambda t: None)
        self.assertIsNone(r.is_windows)
        self.assertIsNone(r.tool)
        self.assertEqual(self.calls, [])
        self.assertTrue(r.notes)

    def test_tool_failure_is_undetermined(self):
        r = iso.inspect_iso(self.p, self.runner("", rc=2), lambda t: t)
        self.assertIsNone(r.is_windows)

    def test_not_an_iso(self):
        with open(self.p, "wb") as f:
            f.write(b"\0" * 40000)
        r = iso.inspect_iso(self.p, self.runner(""), lambda t: t)
        self.assertFalse(r.is_windows)
        self.assertEqual(self.calls, [])

    def test_to_dict(self):
        r = iso.inspect_iso(self.p, self.runner(slt(WIN_FILES)), lambda t: t)
        d = r.to_dict()
        self.assertNotIn("files", d)
        self.assertEqual(d["install_image"], "wim")

    def test_editions_wimlib(self):
        r = iso.inspect_iso(self.p, self._multi(WIMLIB), lambda t: t, wim_path="/m/install.wim")
        self.assertEqual([e["name"] for e in r.editions], ["Windows 11 Home", "Windows 11 Pro"])
        self.assertIn(["wimlib-imagex", "info", "/m/install.wim"], self.calls)

    def _multi(self, wim_out):
        def run(argv):
            self.calls.append(argv)
            return CommandResult(0, slt(WIN_FILES) if argv[0] == "7z" else wim_out, "")
        return run

    def test_editions_dism(self):
        r = iso.inspect_iso(self.p, self._multi(DISM),
                            lambda t: t if t in ("7z", "dism") else None, wim_path="D:\\i.wim")
        self.assertEqual(r.editions[1], {"index": 2, "name": "Windows 10 Pro"})

    def test_no_editions_without_tool(self):
        self.assertEqual(iso.editions_from_wim("x", self.runner(WIMLIB), lambda t: None), [])

    def test_parse_wim_info_empty(self):
        self.assertEqual(iso.parse_wim_info("garbage"), [])


if __name__ == "__main__":
    unittest.main()
