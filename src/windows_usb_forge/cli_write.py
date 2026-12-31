"""`write` command: dry-run by default; needs --write AND a typed device id."""
import os
import sys
import tempfile

from . import confirm, devices, isoinfo, plan as planmod, runner, verify
from .i18n import t


def _codes():
    from . import cli
    return cli


def cmd_write(a, lang, platform, input_fn):
    X = _codes()
    err = lambda key, **kw: print(t(key, lang, **kw), file=sys.stderr)  # noqa: E731
    if not os.path.isfile(a.iso):
        err("err.file", err=a.iso)
        return X.EXIT_ERROR
    if not a.sha256 and not a.i_know_unverified:
        err("write.need_hash")
        return X.EXIT_USAGE
    if a.sha256:
        try:
            res = verify.verify_iso(a.iso, a.sha256, progress=X._progress)
        except ValueError:
            err("verify.badhash")
            return X.EXIT_USAGE
        if res.state != verify.MATCH:
            print(t("verify.mismatch", lang, h=res.computed), file=sys.stderr)
            return X.EXIT_MISMATCH
        print(t("verify.match", lang))
    else:
        print(t("write.unverified", lang), file=sys.stderr)
    rep = isoinfo.inspect_iso(a.iso)
    if rep.is_windows is False:
        err("write.notwindows")
        return X.EXIT_ERROR
    if rep.is_windows is None:
        print(t("write.undetermined", lang), file=sys.stderr)
    try:
        devs = devices.list_devices(platform)
    except (RuntimeError, ValueError) as e:
        err("err.devices", err=e)
        return X.EXIT_ERROR
    dev = devices.find_device(devs, a.device)
    if dev is None:
        err("write.notfound", dev=a.device)
        return X.EXIT_DEVICE
    why = devices.classify(dev, rep.size or 0, a.allow_fixed_disk)
    if why:
        err("write.refused", dev=a.device, why=", ".join(why))
        return X.EXIT_DEVICE
    simulated_env = runner.env_forces_simulation()
    workdir = a.workdir or "/tmp/windows-usb-forge-work"
    if a.write and not simulated_env and not platform.startswith("win") and not a.workdir:
        workdir = tempfile.mkdtemp(prefix="windows-usb-forge-")
    try:
        p = planmod.build_plan(platform, dev, a.iso, workdir, image=rep.install_image or "wim",
                               wim_size=rep.install_size, force_split=a.force_split,
                               use_7z=a.use_7z)
    except planmod.PlanError as e:
        print(str(e), file=sys.stderr)
        return X.EXIT_ERROR
    print(p.render())
    if not a.write:
        print("\n" + t("write.dry_run", lang))
        return X.EXIT_OK
    run = runner.Runner(execute=True, platform=platform)
    if not run.simulated:
        miss = planmod.missing_tools(p)
        if miss:
            for tool, hint in miss:
                print(t("write.missing", lang, tool=tool, hint=hint), file=sys.stderr)
            return X.EXIT_MISSING_TOOLS
        if not run.admin_check():
            err("write.need_admin")
            return X.EXIT_NEEDS_ADMIN
    try:
        conf = confirm.prompt(dev, input_fn, print, lang)
    except confirm.ConfirmError:
        err("write.aborted")
        return X.EXIT_ABORTED
    result = run.run(p, conf, log=print)
    if result.simulated:
        print(t("write.simulated", lang))
        return X.EXIT_OK
    print(t("write.done" if result.ok else "write.failed", lang))
    return X.EXIT_OK if result.ok else X.EXIT_ERROR
