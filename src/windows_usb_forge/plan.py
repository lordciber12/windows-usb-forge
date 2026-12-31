"""Build the command plan (pure; nothing is executed here).

FAT32 is used because it boots on any UEFI PC. install.wim over 4 GiB-1 does not
fit on FAT32, so it is split into .swm parts of 3800 MiB. (Alternative: NTFS plus
a UEFI:NTFS loader - described in the docs only, not implemented.)
"""
import posixpath
import shutil

from .devices import partition_path
from .isoinfo import FAT32_MAX

LABEL = "WINUSB"
SPLIT_MB = 3800
INSTALL_TOOLS = {
    "wimlib-imagex": "Debian/Ubuntu: apt install wimtools | Fedora: dnf install wimlib-utils | "
                     "Arch: pacman -S wimlib",
    "parted": "apt install parted | dnf install parted | pacman -S parted",
    "mkfs.vfat": "apt install dosfstools | dnf install dosfstools | pacman -S dosfstools",
    "rsync": "apt install rsync | dnf install rsync | pacman -S rsync",
    "wipefs": "part of util-linux", "mount": "part of util-linux", "umount": "part of util-linux",
    "7z": "apt install p7zip-full | dnf install p7zip-plugins | pacman -S p7zip",
    "partprobe": "part of parted", "sync": "part of coreutils", "mkdir": "part of coreutils",
    "rmdir": "part of coreutils", "rm": "part of coreutils", "powershell": "Windows PowerShell 5.1+", "dism": "ships with Windows",
}


class PlanError(Exception):
    pass


class Step(object):
    def __init__(self, text, argv, destructive=False, cleanup=False):
        self.text, self.argv = text, list(argv)
        self.destructive, self.cleanup = destructive, cleanup

    def to_dict(self):
        return dict(self.__dict__)


class Plan(object):
    def __init__(self, platform, device, iso, steps, split):
        self.platform, self.device, self.iso = platform, device, iso
        self.steps, self.split = steps, split

    @property
    def tools(self):
        seen = []
        for s in self.steps:
            if s.argv[0] not in seen:
                seen.append(s.argv[0])
        return seen

    def render(self):
        lines = ["Target: %s (%s, %.1f GB)" % (self.device.path, self.device.label,
                                                self.device.size / 1e9),
                 "Everything on the target will be ERASED.", ""]
        for i, s in enumerate(self.steps, 1):
            lines.append("%2d. %s%s" % (i, s.text, "  [DESTRUCTIVE]" if s.destructive else ""))
            lines.append("      " + " ".join(_q(a) for a in s.argv))
        return "\n".join(lines)


def _q(a):
    return a if a and not any(c in a for c in " \t\"'$;&|<>`") else "'%s'" % a.replace("'", "'\\''")


def needs_split(image, size, force=False):
    """Split when forced, size unknown, or over the FAT32 file limit."""
    return image == "wim" and (force or size is None or size > FAT32_MAX)


def check_image(image, size):
    if image == "esd" and size is not None and size > FAT32_MAX:
        raise PlanError("install.esd is larger than FAT32 allows and cannot be split")


def build_linux_plan(device, iso, workdir, image="wim", wim_size=None, force_split=False,
                     use_7z=False):
    check_image(image, wim_size)
    split = needs_split(image, wim_size, force_split)
    d, part = device.path, partition_path(device.path)
    isom, usb = posixpath.join(workdir, "iso"), posixpath.join(workdir, "usb")
    wim_src = posixpath.join(workdir, "install.wim") if use_7z else isom + "/sources/install.wim"
    S = Step
    st = [S("Unmount anything mounted from the target", ["umount", p], cleanup=False)
          for p, _ in device.mounted_parts]
    st += [
        S("Wipe old signatures", ["wipefs", "--all", d], True),
        S("Create GPT with one data partition", ["parted", "-s", d, "mklabel", "gpt", "mkpart",
                                                  LABEL, "fat32", "1MiB", "100%"], True),
        S("Re-read partition table", ["partprobe", d]),
        S("Format FAT32 (label %s)" % LABEL, ["mkfs.vfat", "-F", "32", "-n", LABEL, part], True),
        S("Create work folders", ["mkdir", "-p", isom, usb]),
    ]
    mount_usb = S("Mount the USB partition", ["mount", part, usb])
    if use_7z:
        st.append(mount_usb)
        st.append(S("Extract ISO files%s with 7z" % (" (except install.wim)" if split else ""),
                    ["7z", "x", "-y", "-o" + usb, iso] + (["-x!sources/install.wim"] if split else [])))
        if split:
            st.append(S("Extract install.wim to the work folder",
                        ["7z", "e", "-y", "-o" + workdir, iso, "sources/install.wim"]))
    else:
        excl = ["--exclude=/sources/install.wim"] if split else []
        st += [S("Mount the ISO read-only as UDF (Windows ISOs are UDF)",
                 ["mount", "-t", "udf", "-o", "loop,ro", iso, isom]),
               mount_usb,
               S("Copy files%s" % (" except install.wim" if split else ""),
                 ["rsync", "-r", "--no-perms", "--no-owner", "--no-group"] + excl
                 + [isom + "/", usb + "/"])]
    if split:
        st.append(S("Split install.wim into <4 GiB .swm parts (%d MiB)" % SPLIT_MB,
                    ["wimlib-imagex", "split", wim_src, usb + "/sources/install.swm", str(SPLIT_MB)]))
    st.append(S("Flush writes", ["sync"]))
    if not use_7z:
        st.append(S("Unmount the ISO", ["umount", isom], cleanup=True))
    elif split:
        st.append(S("Remove extracted install.wim", ["rm", "-f", wim_src], cleanup=True))
    st += [S("Unmount the USB partition", ["umount", usb], cleanup=True),
           S("Remove work folders", ["rmdir", isom, usb], cleanup=True)]
    return Plan("linux", device, iso, st, split)


def ps_quote(s):
    return "'" + s.replace("'", "''") + "'"


def _ps(script):
    return ["powershell", "-NoProfile", "-NonInteractive", "-Command", script]


def build_windows_plan(device, iso, image="wim", wim_size=None, force_split=False):
    check_image(image, wim_size)
    split = needs_split(image, wim_size, force_split)
    num = int(device.id.replace("PhysicalDrive", ""))
    prep = ("$ErrorActionPreference='Stop'; Clear-Disk -Number %d -RemoveData -RemoveOEM -Confirm:$false; "
            "Initialize-Disk -Number %d -PartitionStyle GPT; "
            "New-Partition -DiskNumber %d -UseMaximumSize -AssignDriveLetter | "
            "Format-Volume -FileSystem FAT32 -NewFileSystemLabel %s -Confirm:$false" % (num, num, num, LABEL))
    xf = " /XF install.wim" if split else ""
    copy = ("$ErrorActionPreference='Stop'; $img=Mount-DiskImage -ImagePath %s -PassThru; "
            "try { $src=($img | Get-Volume).DriveLetter + ':\\'; "
            "$dst=(Get-Partition -DiskNumber %d | Where-Object DriveLetter | Select-Object -First 1).DriveLetter + ':\\'; "
            "robocopy $src $dst /E%s; if ($LASTEXITCODE -ge 8) { throw 'robocopy failed' }"
            % (ps_quote(iso), num, xf))
    if split:
        copy += ("; dism /Split-Image /ImageFile:\"${src}sources\\install.wim\" "
                 "/SWMFile:\"${dst}sources\\install.swm\" /FileSize:%d; "
                 "if ($LASTEXITCODE -ne 0) { throw 'dism split failed' }" % SPLIT_MB)
    copy += " } finally { Dismount-DiskImage -ImagePath %s }" % ps_quote(iso)
    steps = [Step("Erase the disk, create GPT, format FAT32 (label %s)" % LABEL, _ps(prep), True),
             Step("Mount ISO, copy files%s, split install.wim, dismount" %
                  (" except install.wim" if split else ""), _ps(copy))]
    return Plan("windows", device, iso, steps, split)


def build_plan(platform, device, iso, workdir=None, **kw):
    if platform.startswith("win"):
        kw.pop("use_7z", None)
        return build_windows_plan(device, iso, **kw)
    if not workdir:
        raise PlanError("a work folder is required on Linux")
    return build_linux_plan(device, iso, workdir, **kw)


def missing_tools(plan, which=None):
    which = which or shutil.which
    return [(t, INSTALL_TOOLS.get(t, "")) for t in plan.tools if not which(t)]
