"""Detect whether an ISO is a Windows installer.

HONEST SCOPE: Windows ISOs are UDF images with only a stub ISO9660 view, so a
plain ISO9660 reader sees almost nothing. This module has NO full UDF reader.
It (1) reads the volume descriptors in pure Python to tell ISO9660/UDF apart,
and (2) lists files by running `7z` (preferred) or `bsdtar` (best-effort; libarchive
does not read UDF). If neither exists, the result is "undetermined", never a guess.
"""
import os
import re

from .proc import run_readonly

FAT32_MAX = 4 * 1024 ** 3 - 1
SECTOR = 2048


class IsoReport(object):
    def __init__(self, path):
        self.path = path
        self.size = None
        self.has_udf = False
        self.iso9660_label = None
        self.tool = None            # "7z" / "bsdtar" / None
        self.files = {}             # lowercase posix path -> size or None
        self.is_windows = None      # True / False / None (undetermined)
        self.install_image = None   # "wim" / "esd" / None
        self.install_size = None
        self.wim_too_big_for_fat32 = None
        self.has_boot_wim = False
        self.has_efi_boot = False
        self.has_bootmgr = False
        self.editions = []
        self.notes = []

    def to_dict(self):
        d = dict(self.__dict__)
        d.pop("files")
        d["file_count"] = len(self.files)
        return d


def detect_filesystems(path):
    """Pure-Python scan of the volume descriptor area (sector 16 onwards)."""
    res = {"iso9660": False, "udf": False, "label": None}
    with open(path, "rb") as f:
        f.seek(16 * SECTOR)
        for _ in range(64):
            blk = f.read(SECTOR)
            if len(blk) < 7:
                break
            ident, typ = blk[1:6], blk[0]
            if ident == b"CD001":
                res["iso9660"] = True
                if typ == 1:
                    res["label"] = blk[40:72].decode("ascii", "replace").strip() or None
            elif ident in (b"NSR02", b"NSR03"):
                res["udf"] = True
            elif ident not in (b"BEA01", b"TEA01"):
                break
    return res


def list_command(tool, iso):
    if tool == "7z":
        return ["7z", "l", "-slt", "-ba", iso]
    if tool == "bsdtar":
        return ["bsdtar", "-tvf", iso]
    raise ValueError(tool)


def _norm(p):
    p = p.replace("\\", "/").strip()
    while p.startswith("./") or p.startswith("/"):
        p = p[2:] if p.startswith("./") else p[1:]
    return p.rstrip("/").lower()


def parse_7z_slt(text):
    files = {}
    for block in re.split(r"\r?\n\r?\n", text):
        kv = dict(m.groups() for m in re.finditer(r"^(\w[\w ]*?) = (.*)$", block, re.M))
        if "Path" not in kv or kv.get("Folder", "-").strip() == "+":
            continue
        size = kv.get("Size", "").strip()
        files[_norm(kv["Path"])] = int(size) if size.isdigit() else None
    return files


_BSD = re.compile(r"^(\S)\S*\s+\d+\s+\S+\s+\S+\s+(\d+)\s+\w{3}\s+\d+\s+[\d:]+\s+(.*)$")


def parse_bsdtar_tv(text):
    files = {}
    for line in text.splitlines():
        m = _BSD.match(line.rstrip())
        if m and m.group(1) != "d":
            files[_norm(m.group(3).split(" -> ")[0])] = int(m.group(2))
    return files


def analyze(report, files):
    """Fill the report from {lowercase path: size}."""
    report.files = files
    for ext in ("wim", "esd"):
        key = "sources/install." + ext
        if key in files:
            report.install_image, report.install_size = ext, files[key]
            break
    report.has_boot_wim = "sources/boot.wim" in files
    report.has_efi_boot = "efi/boot/bootx64.efi" in files
    report.has_bootmgr = "bootmgr" in files
    report.is_windows = bool(report.install_image and report.has_boot_wim
                             and (report.has_efi_boot or report.has_bootmgr))
    if report.install_size is not None:
        report.wim_too_big_for_fat32 = report.install_size > FAT32_MAX
    if report.install_image == "esd" and report.wim_too_big_for_fat32:
        report.notes.append("install.esd is too big for FAT32 and cannot be split")
    if report.is_windows and not report.has_efi_boot:
        report.notes.append("no efi/boot/bootx64.efi: UEFI boot may not work")


def inspect_iso(path, runner=None, which=None, wim_path=None):
    import shutil
    runner = runner or run_readonly
    which = which or shutil.which
    rep = IsoReport(path)
    rep.size = os.path.getsize(path)
    fs = detect_filesystems(path)
    rep.has_udf, rep.iso9660_label = fs["udf"], fs["label"]
    if not (fs["udf"] or fs["iso9660"]):
        rep.is_windows = False
        rep.notes.append("not an ISO9660/UDF image")
        return rep
    for tool in ("7z", "bsdtar"):
        if not which(tool):
            continue
        res = runner(list_command(tool, path))
        if res.returncode != 0 or not res.stdout.strip():
            continue
        parse = parse_7z_slt if tool == "7z" else parse_bsdtar_tv
        files = parse(res.stdout)
        if files:
            rep.tool = tool
            analyze(rep, files)
            break
    if rep.tool is None:
        rep.notes.append("no usable 7z/bsdtar: contents could not be listed (undetermined)")
    if wim_path:
        rep.editions = editions_from_wim(wim_path, runner, which)
    return rep


def wim_info_command(wim):
    return ["wimlib-imagex", "info", wim]


def dism_info_command(wim):
    return ["dism", "/English", "/Get-WimInfo", "/WimFile:" + wim]


def parse_wim_info(text):
    """Parse wimlib 'Index:/Name:' or DISM 'Index :/Name :' output."""
    out, cur = [], None
    for line in text.splitlines():
        m = re.match(r"^\s*(Index|Name)\s*:\s*(.*?)\s*$", line)
        if not m:
            continue
        if m.group(1) == "Index":
            cur = {"index": int(m.group(2)) if m.group(2).isdigit() else m.group(2), "name": ""}
            out.append(cur)
        elif cur is not None and not cur["name"]:
            cur["name"] = m.group(2)
    return out


def editions_from_wim(wim, runner, which):
    for tool, cmd in (("wimlib-imagex", wim_info_command), ("dism", dism_info_command)):
        if which(tool):
            res = runner(cmd(wim))
            if res.returncode == 0:
                return parse_wim_info(res.stdout)
    return []
