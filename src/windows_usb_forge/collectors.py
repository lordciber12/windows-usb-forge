"""Read facts about THIS PC (read-only). Runner and filesystem root are injectable."""
import json
import os
import re
import sys

from .proc import run_readonly

SB_VAR = "SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"

PS_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$sb = $null
try { $sb = [bool](Confirm-SecureBootUEFI) } catch { if ($_.FullyQualifiedErrorId -match 'PlatformNotSupported') { $sb = 'unsupported' } else { $sb = $null } }
$tpm = Get-Tpm
$wt = Get-CimInstance -Namespace root\cimv2\Security\MicrosoftTpm -ClassName Win32_Tpm
$cs = Get-CimInstance Win32_ComputerSystem
$cpu = @(Get-CimInstance Win32_Processor)[0]
$disks = @(Get-CimInstance Win32_DiskDrive | Select-Object MediaType, Size, InterfaceType)
[ordered]@{
  secure_boot = $sb; firmware_type = $env:firmware_type
  tpm_present = $tpm.TpmPresent; tpm_enabled = $tpm.TpmEnabled; tpm_spec = $wt.SpecVersion
  ram = $cs.TotalPhysicalMemory
  cpu_name = $cpu.Name; cpu_cores = $cpu.NumberOfCores; cpu_mhz = $cpu.MaxClockSpeed
  cpu_arch = $cpu.Architecture; cpu_width = $cpu.AddressWidth; disks = $disks
} | ConvertTo-Json -Depth 4 -Compress
"""


def windows_command():
    return ["powershell", "-NoProfile", "-NonInteractive", "-Command", PS_SCRIPT]


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def parse_windows_json(text):
    """Parse the PowerShell JSON into a facts dict (unreadable -> None)."""
    try:
        d = json.loads(text)
    except (ValueError, TypeError):
        return {}
    if not isinstance(d, dict):
        return {}
    f = {}
    sb = d.get("secure_boot")
    f["secure_boot"] = {True: "enabled", False: "disabled", "unsupported": "unsupported"}.get(sb) \
        if sb is not None else None
    fw = (d.get("firmware_type") or "").lower()
    f["uefi"] = True if fw == "uefi" or sb in (True, False) else \
        False if fw == "legacy" or sb == "unsupported" else None
    f["tpm_present"] = d.get("tpm_present")
    f["tpm_enabled"] = d.get("tpm_enabled")
    spec = str(d.get("tpm_spec") or "")
    m = re.match(r"\s*(\d+\.\d+)", spec)
    f["tpm_version"] = m.group(1) if m else None
    if f["tpm_present"] is None and f["tpm_version"]:
        f["tpm_present"] = True
    f["ram_bytes"] = _int(d.get("ram"))
    f["cpu_name"] = (d.get("cpu_name") or "").strip() or None
    f["cpu_cores"], f["cpu_mhz"] = _int(d.get("cpu_cores")), _int(d.get("cpu_mhz"))
    arch, width = _int(d.get("cpu_arch")), _int(d.get("cpu_width"))
    f["is_64bit"] = True if arch in (9, 12) or width == 64 else (False if arch is not None or width else None)
    disks = d.get("disks")
    disks = [disks] if isinstance(disks, dict) else (disks or [])
    sizes = [_int(x.get("Size")) for x in disks if "removable" not in str(x.get("MediaType", "")).lower()
             and str(x.get("InterfaceType", "")).upper() != "USB"]
    sizes = [s for s in sizes if s]
    f["disk_bytes"] = max(sizes) if sizes else None
    return f


def collect_windows(runner=None):
    res = (runner or run_readonly)(windows_command())
    return parse_windows_json(res.stdout) if res.returncode == 0 else {}


def _read(root, rel, binary=False):
    try:
        with open(os.path.join(root, rel), "rb" if binary else "r") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def parse_cpuinfo(text):
    f = {}
    if not text:
        return f
    names = re.findall(r"^model name\s*:\s*(.+)$", text, re.M)
    f["cpu_name"] = names[0].strip() if names else None
    f["cpu_cores"] = len(re.findall(r"^processor\s*:", text, re.M)) or None
    mhz = re.findall(r"^cpu MHz\s*:\s*([\d.]+)", text, re.M)
    f["cpu_mhz"] = int(float(mhz[0])) if mhz else None
    flags = re.search(r"^flags\s*:\s*(.+)$", text, re.M)
    if flags:
        f["is_64bit"] = "lm" in flags.group(1).split()
    return f


def parse_lsblk_sizes(text):
    try:
        devs = json.loads(text).get("blockdevices", [])
    except (ValueError, AttributeError):
        return None
    ok = []
    for d in devs:
        rm = d.get("rm") in (True, 1, "1")
        if d.get("type") == "disk" and not rm and not str(d.get("name", "")).startswith(("zram", "ram")):
            s = _int(d.get("size"))
            if s:
                ok.append(s)
    return max(ok) if ok else None


def collect_linux(runner=None, root="/", machine=None):
    runner = runner or run_readonly
    f = {}
    f["uefi"] = os.path.isdir(os.path.join(root, "sys/firmware/efi"))
    sbv = _read(root, "sys/firmware/efi/efivars/" + SB_VAR, binary=True)
    if not f["uefi"]:
        f["secure_boot"] = "unsupported"
    elif sbv and len(sbv) >= 5:
        f["secure_boot"] = "enabled" if sbv[4] == 1 else "disabled"
    else:
        f["secure_boot"] = None
    tv = _read(root, "sys/class/tpm/tpm0/tpm_version_major")
    if tv and tv.strip().isdigit():
        f["tpm_present"], f["tpm_enabled"] = True, True
        f["tpm_version"] = "2.0" if tv.strip() == "2" else tv.strip() + ".2"
    elif os.path.isdir(os.path.join(root, "sys/class/tpm/tpm0")):
        f.update(tpm_present=True, tpm_enabled=None, tpm_version=None)
    else:
        f.update(tpm_present=False, tpm_enabled=None, tpm_version=None)
    mem = _read(root, "proc/meminfo") or ""
    m = re.search(r"^MemTotal:\s*(\d+)\s*kB", mem, re.M)
    f["ram_bytes"] = int(m.group(1)) * 1024 if m else None
    f.update(parse_cpuinfo(_read(root, "proc/cpuinfo")))
    if f.get("is_64bit") is None:
        mach = (machine if machine is not None else os.uname().machine).lower() if hasattr(os, "uname") else ""
        f["is_64bit"] = True if mach in ("x86_64", "amd64", "aarch64", "arm64") else None
    res = runner(["lsblk", "--json", "-b", "-d", "-o", "NAME,SIZE,TYPE,RM"])
    f["disk_bytes"] = parse_lsblk_sizes(res.stdout) if res.returncode == 0 else None
    return f


def collect(platform=None, runner=None, root="/"):
    platform = platform or sys.platform
    if platform.startswith("win"):
        return collect_windows(runner)
    return collect_linux(runner, root)
