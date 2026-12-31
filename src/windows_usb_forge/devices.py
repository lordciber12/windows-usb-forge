"""Find USB targets. SAFETY FIRST: the system disk is never offered.

A disk is refused if it (or anything stacked on it: partitions, LUKS, LVM) mounts
/, /boot, /home, /usr, /var, /etc, swap or the live-boot medium; on Windows if
IsBoot/IsSystem or it holds the system drive. Internal (non-USB/removable)
disks are only offered with allow_fixed_disk (CLI flag; the GUI never sets it).
"""
import json
import re

from .proc import run_readonly

GB = 10 ** 9
MIN_TARGET = 8 * GB
MARGIN = 512 * 1024 ** 2
SYSTEM_MOUNTS = ("/", "/boot", "/home", "/usr", "/var", "/etc", "/opt", "/srv", "/nix")
SYSTEM_PREFIXES = ("/boot/", "/usr/", "/var/", "/etc/", "/home/", "/run/live", "/cdrom",
                   "/run/archiso", "/lib/live", "/rofs")
IGNORED_TYPES = ("loop", "rom", "ram", "zram")


class Device(object):
    def __init__(self, id, path, size, model="", vendor="", transport="", removable=False,
                 hotplug=False, mountpoints=(), system_reason=None, kind="disk", mounted_parts=()):
        self.id, self.path, self.size = id, path, size
        self.model, self.vendor, self.transport = model, vendor, transport
        self.removable, self.hotplug = removable, hotplug
        self.mountpoints = list(mountpoints)
        self.system_reason = system_reason    # None, or why it is the system disk
        self.kind = kind
        self.mounted_parts = list(mounted_parts)  # [(part path, mountpoint)]

    @property
    def external(self):
        return self.transport in ("usb", "mmc", "sd") or self.removable or self.hotplug

    @property
    def label(self):
        return (" ".join(x for x in (self.vendor, self.model) if x) or "disk").strip()

    def to_dict(self):
        return {k: getattr(self, k) for k in ("id", "path", "size", "model", "vendor", "transport",
                                              "removable", "hotplug", "mountpoints",
                                              "system_reason", "external")}


def _bool(v):
    return v in (True, 1, "1", "true", "True")


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _mounts(node):
    mps = node.get("mountpoints")
    if mps is None:
        mps = [node.get("mountpoint")]
    return [m for m in mps if m]


def system_mount_reason(mp):
    if mp == "[SWAP]":
        return "swap"
    if mp in SYSTEM_MOUNTS or mp.startswith(SYSTEM_PREFIXES):
        return mp
    return None


def _walk(node, top, nodes, parent=None):
    nodes.append((node, top, parent))
    for ch in node.get("children") or []:
        _walk(ch, top, nodes, node)


def parse_lsblk(text):
    """Parse `lsblk --json -b -o NAME,PATH,SIZE,MODEL,VENDOR,TRAN,RM,HOTPLUG,TYPE,MOUNTPOINTS,PKNAME`."""
    data = json.loads(text).get("blockdevices", [])
    flat = []
    for top in data:
        _walk(top, top, flat)
    by_name = {n.get("name"): n for n, _, _ in flat}
    tops = {}
    for node, top, _ in flat:
        root = top
        pk = node.get("pkname")
        while pk and pk in by_name and by_name[pk] is not node:  # flat list: follow PKNAME
            root = by_name[pk]
            pk = root.get("pkname")
        tops.setdefault(id(root), (root, []))[1].append(node)
    out = []
    for root, members in tops.values():
        if root.get("type") in IGNORED_TYPES or root.get("type") != "disk":
            continue
        reason, mps, parts = None, [], []
        for n in members:
            for mp in _mounts(n):
                mps.append(mp)
                reason = reason or system_mount_reason(mp)
                if n is not root and n.get("type") == "part":
                    parts.append((n.get("path") or "/dev/" + n["name"], mp))
        name = root["name"]
        out.append(Device(name, root.get("path") or "/dev/" + name, _int(root.get("size")),
                          (root.get("model") or "").strip(), (root.get("vendor") or "").strip(),
                          (root.get("tran") or "").lower(), _bool(root.get("rm")),
                          _bool(root.get("hotplug")), mps, reason, "disk", parts))
    return out


def parse_windows_disks(text):
    data = json.loads(text)
    if isinstance(data, list):
        data = {"disks": data}
    disks = data.get("disks") or []
    if isinstance(disks, dict):
        disks = [disks]
    sysdisk = data.get("system_disk")
    out = []
    for d in disks:
        num = d.get("Number")
        if num is None:
            continue
        bus = str(d.get("BusType") or "").lower()
        reason = None
        if _bool(d.get("IsBoot")) or _bool(d.get("IsSystem")) or (sysdisk is not None and num == sysdisk):
            reason = "C:\\"
        out.append(Device("PhysicalDrive%d" % num, "\\\\.\\PHYSICALDRIVE%d" % num, _int(d.get("Size")),
                          (d.get("FriendlyName") or d.get("Model") or "").strip(), "", bus,
                          bus in ("usb", "sd", "mmc"), False, [], reason))
    return out


LSBLK_CMD = ["lsblk", "--json", "-b", "-o",
             "NAME,PATH,SIZE,MODEL,VENDOR,TRAN,RM,HOTPLUG,TYPE,MOUNTPOINTS,PKNAME"]
WIN_PS = ("$sys=(Get-Partition -DriveLetter $env:SystemDrive[0]).DiskNumber; "
          "[ordered]@{system_disk=$sys; disks=@(Get-Disk | Select-Object Number,FriendlyName,"
          "Size,BusType,IsBoot,IsSystem,PartitionStyle)} | ConvertTo-Json -Depth 3 -Compress")
WIN_CMD = ["powershell", "-NoProfile", "-NonInteractive", "-Command", WIN_PS]


def list_devices(platform, runner=None):
    runner = runner or run_readonly
    win = platform.startswith("win")
    res = runner(WIN_CMD if win else LSBLK_CMD)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "device listing failed")
    return (parse_windows_disks if win else parse_lsblk)(res.stdout)


def min_size(iso_size=0):
    return max(MIN_TARGET, (iso_size or 0) + MARGIN)


def classify(dev, iso_size=0, allow_fixed_disk=False):
    """Return a list of refusal reasons ([] = safe to offer)."""
    why = []
    if dev.system_reason:
        why.append("system:" + dev.system_reason)
    if dev.size < min_size(iso_size):
        why.append("too_small")
    if not dev.external and not allow_fixed_disk:
        why.append("fixed_disk")
    if dev.size <= 0:
        why.append("no_media")
    return why


def split_candidates(devs, iso_size=0, allow_fixed_disk=False):
    ok, refused = [], []
    for d in devs:
        why = classify(d, iso_size, allow_fixed_disk)
        (refused if why else ok).append((d, why))
    return [d for d, _ in ok], refused


def partition_path(dev_path, n=1):
    """/dev/sdb -> /dev/sdb1 ; /dev/nvme0n1, /dev/mmcblk0, /dev/loop0 -> ...p1"""
    return dev_path + ("p%d" if re.search(r"\d$", dev_path) else "%d") % n


def find_device(devs, wanted):
    w = wanted.strip().lower()
    for d in devs:
        if w in (d.id.lower(), d.path.lower()):
            return d
    return None
