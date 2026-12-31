"""Windows 11 readiness: pure evaluator over a facts dict.

Facts (None = could not be read): is_64bit, uefi, secure_boot ('enabled' |
'disabled' | 'unsupported'), tpm_present, tpm_enabled, tpm_version ('2.0'...),
ram_bytes, disk_bytes (largest internal disk), cpu_name, cpu_cores, cpu_mhz.
The report only states what was read; the full CPU support list is NOT checked.
"""
import re

from .i18n import t

PASS, WARN, FAIL = "pass", "warn", "fail"
GIB = 1024 ** 3
# Reported RAM is lower than the installed amount (firmware/GPU reserve), so a
# nominal 4 GB machine reports ~3.7 GiB. Threshold chosen to allow for that.
RAM_MIN_REPORTED = int(3.6 * GIB)
DISK_MIN = 64 * 10 ** 9  # vendors sell decimal GB
CPU_MIN_MHZ = 1000
ORDER = ("tpm", "secure_boot", "uefi", "ram", "storage", "arch64", "cpu")


class Item(object):
    def __init__(self, id, status, detail, args=None, fix=None):
        self.id, self.status, self.detail = id, status, detail
        self.args, self.fix = args or {}, fix

    def to_dict(self, lang="en"):
        return {"id": self.id, "status": self.status,
                "label": t("ready.%s.label" % self.id, lang),
                "detail": t(self.detail, lang, **self.args),
                "fix": t(self.fix, lang) if self.fix else None}


class Report(object):
    def __init__(self, items):
        self.items = items

    @property
    def overall(self):
        sts = [i.status for i in self.items]
        return FAIL if FAIL in sts else WARN if WARN in sts else PASS

    def to_dict(self, lang="en"):
        return {"overall": self.overall, "summary": t("ready.summary." + self.overall, lang),
                "items": [i.to_dict(lang) for i in self.items],
                "disclaimer": t("ready.disclaimer", lang)}

    def render(self, lang="en"):
        d = self.to_dict(lang)
        mark = {PASS: "[ OK ]", WARN: "[WARN]", FAIL: "[FAIL]"}
        lines = []
        for i in d["items"]:
            lines.append("%s %s: %s" % (mark[i["status"]], i["label"], i["detail"]))
            if i["fix"]:
                lines.append("       -> " + i["fix"])
        lines += ["", d["summary"], d["disclaimer"]]
        return "\n".join(lines)


def _tpm(f):
    ver, present, en = f.get("tpm_version"), f.get("tpm_present"), f.get("tpm_enabled")
    if present is None and ver is None:
        return Item("tpm", WARN, "ready.tpm.unknown", fix="ready.tpm.fix_unknown")
    if present is False and not ver:
        return Item("tpm", FAIL, "ready.tpm.absent", fix="ready.tpm.fix_absent")
    if ver and not str(ver).startswith("2"):
        return Item("tpm", FAIL, "ready.tpm.old", {"v": ver}, "ready.tpm.fix_old")
    if en is False:
        return Item("tpm", WARN, "ready.tpm.disabled", fix="ready.tpm.fix_absent")
    if ver:
        return Item("tpm", PASS, "ready.tpm.ok", {"v": ver})
    return Item("tpm", WARN, "ready.tpm.noversion", fix="ready.tpm.fix_unknown")


def _secure_boot(f):
    sb = f.get("secure_boot")
    if sb == "enabled":
        return Item("secure_boot", PASS, "ready.sb.enabled")
    if sb == "disabled":
        return Item("secure_boot", WARN, "ready.sb.disabled", fix="ready.sb.fix_disabled")
    if sb == "unsupported":
        return Item("secure_boot", FAIL, "ready.sb.unsupported", fix="ready.sb.fix_unsupported")
    return Item("secure_boot", WARN, "ready.sb.unknown", fix="ready.sb.fix_unknown")


def _uefi(f):
    u = f.get("uefi")
    if u is True:
        return Item("uefi", PASS, "ready.uefi.yes")
    if u is False:
        return Item("uefi", FAIL, "ready.uefi.no", fix="ready.uefi.fix_no")
    return Item("uefi", WARN, "ready.uefi.unknown", fix="ready.sb.fix_unknown")


def _ram(f):
    r = f.get("ram_bytes")
    if r is None:
        return Item("ram", WARN, "ready.ram.unknown")
    args = {"gib": "%.1f" % (r / GIB)}
    if r >= RAM_MIN_REPORTED:
        return Item("ram", PASS, "ready.ram.ok", args)
    return Item("ram", FAIL, "ready.ram.low", args, "ready.ram.fix")


def _storage(f):
    d = f.get("disk_bytes")
    if d is None:
        return Item("storage", WARN, "ready.disk.unknown")
    args = {"gb": "%.0f" % (d / 10 ** 9)}
    if d >= DISK_MIN:
        return Item("storage", PASS, "ready.disk.ok", args)
    return Item("storage", FAIL, "ready.disk.low", args, "ready.disk.fix")


def _arch(f):
    a = f.get("is_64bit")
    if a is None:
        return Item("arch64", WARN, "ready.arch.unknown")
    if a:
        return Item("arch64", PASS, "ready.arch.ok")
    return Item("arch64", FAIL, "ready.arch.no", fix="ready.arch.fix")


def intel_generation(name):
    """Core iX-NNNN[N] -> generation (heuristic; None if not recognised)."""
    m = re.search(r"i[3579]-(\d{4,5})", name or "")
    if not m:
        return None
    num = m.group(1)
    return int(num[:2]) if len(num) == 5 else int(num[0])


def amd_ryzen_series(name):
    m = re.search(r"ryzen\s+[3579]\s+(?:pro\s+)?(\d)\d{3}", (name or "").lower())
    return int(m.group(1)) if m else None


def _cpu(f):
    name, cores, mhz = f.get("cpu_name"), f.get("cpu_cores"), f.get("cpu_mhz")
    args = {"name": name or "?"}
    if name is None and cores is None and mhz is None:
        return Item("cpu", WARN, "ready.cpu.unknown", fix="ready.cpu.fix")
    if (cores is not None and cores < 2) or (mhz and mhz < CPU_MIN_MHZ):
        return Item("cpu", FAIL, "ready.cpu.weak", args, "ready.cpu.fix")
    gen, ryzen = intel_generation(name), amd_ryzen_series(name)
    if gen is not None and gen < 8 or ryzen is not None and ryzen < 2:
        return Item("cpu", WARN, "ready.cpu.old", args, "ready.cpu.fix")
    if gen is not None or ryzen is not None:
        return Item("cpu", PASS, "ready.cpu.hint_ok", args, "ready.cpu.fix")
    return Item("cpu", WARN, "ready.cpu.unrecognised", args, "ready.cpu.fix")


def evaluate(facts):
    facts = facts or {}
    fns = {"tpm": _tpm, "secure_boot": _secure_boot, "uefi": _uefi, "ram": _ram,
           "storage": _storage, "arch64": _arch, "cpu": _cpu}
    return Report([fns[k](facts) for k in ORDER])
