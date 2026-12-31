"""Command line interface (argparse)."""
import argparse
import json
import sys

from . import __version__, collectors, devices, isoinfo, readiness, sources, verify
from .i18n import detect_lang, t

EXIT_OK, EXIT_ERROR, EXIT_USAGE, EXIT_MISMATCH, EXIT_NOT_COMPARED = 0, 1, 2, 3, 4
EXIT_NEEDS_ADMIN, EXIT_ABORTED, EXIT_MISSING_TOOLS, EXIT_DEVICE, EXIT_NOT_READY = 5, 6, 7, 8, 9


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--lang", choices=("en", "es"), default=argparse.SUPPRESS,
                        help="language / idioma")
    p = argparse.ArgumentParser(prog="windows-usb-forge", description=t("cli.description"),
                                parents=[common])
    sub = p.add_subparsers(dest="cmd", metavar="COMMAND")
    sub.required = True
    r = sub.add_parser("readiness", parents=[common], help=t("cli.help.readiness"))
    r.add_argument("--json", action="store_true")
    i = sub.add_parser("inspect", parents=[common], help=t("cli.help.inspect"))
    i.add_argument("iso")
    i.add_argument("--wim", help="install.wim/esd path (e.g. from a mounted ISO) to list editions")
    i.add_argument("--json", action="store_true")
    v = sub.add_parser("verify", parents=[common], help=t("cli.help.verify"))
    v.add_argument("iso")
    v.add_argument("--sha256", metavar="HASH", help=t("cli.help.sha256"))
    d = sub.add_parser("list-devices", parents=[common], help=t("cli.help.devices"))
    d.add_argument("--iso", help="size the ISO to filter targets that are too small")
    d.add_argument("--allow-fixed-disk", action="store_true")
    d.add_argument("--all", action="store_true", help="also show refused disks and why")
    d.add_argument("--json", action="store_true")
    w = sub.add_parser("write", parents=[common], help=t("cli.help.write"))
    w.add_argument("iso")
    w.add_argument("device", help="/dev/sdX or PhysicalDriveN")
    w.add_argument("--sha256", metavar="HASH", help=t("cli.help.sha256"))
    w.add_argument("--i-know-unverified", action="store_true", help=t("cli.help.unverified"))
    w.add_argument("--write", action="store_true", help=t("cli.help.dowrite"))
    w.add_argument("--allow-fixed-disk", action="store_true")
    w.add_argument("--force-split", action="store_true")
    w.add_argument("--use-7z", action="store_true", help="Linux: extract with 7z instead of mounting")
    w.add_argument("--workdir", help="Linux work folder (default: a new temporary folder)")
    o = sub.add_parser("open-download", parents=[common], help=t("cli.help.open"))
    o.add_argument("--windows", choices=("10", "11"), default="11")
    o.add_argument("--open", action="store_true", help="open in your browser")
    sub.add_parser("gui", parents=[common], help=t("cli.help.gui"))
    sub.add_parser("version", parents=[common])
    return p


def cmd_readiness(a, lang, platform):
    rep = readiness.evaluate(collectors.collect(platform))
    print(json.dumps(rep.to_dict(lang), indent=2, ensure_ascii=False) if a.json else rep.render(lang))
    return EXIT_NOT_READY if rep.overall == readiness.FAIL else EXIT_OK


def cmd_inspect(a, lang, platform):
    try:
        rep = isoinfo.inspect_iso(a.iso, wim_path=a.wim)
    except OSError as e:
        print(t("err.file", lang, err=e), file=sys.stderr)
        return EXIT_ERROR
    if a.json:
        print(json.dumps(rep.to_dict(), indent=2))
    else:
        key = {True: "inspect.windows", False: "inspect.notwindows", None: "inspect.undetermined"}
        print(t(key[rep.is_windows], lang))
        if rep.install_image:
            print(t("inspect.image", lang, img=rep.install_image, size=rep.install_size))
        if rep.wim_too_big_for_fat32:
            print(t("inspect.big", lang))
        for e in rep.editions:
            print("  %s: %s" % (e["index"], e["name"]))
        for n in rep.notes:
            print("  - " + n)
    return EXIT_OK if rep.is_windows is not False else EXIT_ERROR


def _progress(done, total):
    sys.stderr.write("\rSHA-256: %3d%%" % (100 * done // max(total, 1)))
    if done >= total:
        sys.stderr.write("\n")


def cmd_verify(a, lang, platform):
    try:
        res = verify.verify_iso(a.iso, a.sha256, progress=_progress)
    except ValueError:
        print(t("verify.badhash", lang), file=sys.stderr)
        return EXIT_USAGE
    except OSError as e:
        print(t("err.file", lang, err=e), file=sys.stderr)
        return EXIT_ERROR
    print(t("verify." + res.state, lang, h=res.computed))
    return {verify.MATCH: EXIT_OK, verify.MISMATCH: EXIT_MISMATCH}.get(res.state, EXIT_NOT_COMPARED)


def cmd_devices(a, lang, platform):
    import os
    iso_size = os.path.getsize(a.iso) if a.iso and os.path.exists(a.iso) else 0
    try:
        devs = devices.list_devices(platform)
    except (RuntimeError, ValueError) as e:
        print(t("err.devices", lang, err=e), file=sys.stderr)
        return EXIT_ERROR
    ok, refused = devices.split_candidates(devs, iso_size, a.allow_fixed_disk)
    if a.json:
        print(json.dumps({"offered": [d.to_dict() for d in ok],
                          "refused": [dict(d.to_dict(), reasons=w) for d, w in refused] if a.all else []},
                         indent=2))
        return EXIT_OK
    for d in ok:
        print("%-16s %7.1f GB  %s" % (d.path, d.size / 1e9, d.label))
    if not ok:
        print(t("devices.none", lang))
    if a.all:
        for d, why in refused:
            print("REFUSED %-10s %7.1f GB  %s  (%s)" % (d.path, d.size / 1e9, d.label, ", ".join(why)))
    return EXIT_OK


def cmd_open(a, lang, platform):
    url = sources.official_url(a.windows)
    if not sources.is_allowed_url(url):  # defensive; constants are allow-listed
        print(t("open.refused", lang), file=sys.stderr)
        return EXIT_ERROR
    print(url)
    print(t("open.hint", lang))
    if a.open:
        import webbrowser
        webbrowser.open(url)
    return EXIT_OK


def main(argv=None, platform=None, input_fn=input):
    try:
        a = build_parser().parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else EXIT_USAGE
    lang, platform = getattr(a, "lang", None) or detect_lang(), platform or sys.platform
    if a.cmd == "version":
        print("windows-usb-forge " + __version__)
        return EXIT_OK
    if a.cmd == "gui":
        from . import gui
        return gui.launch(lang)
    if a.cmd == "write":
        from .cli_write import cmd_write
        return cmd_write(a, lang, platform, input_fn)
    fn = {"readiness": cmd_readiness, "inspect": cmd_inspect, "verify": cmd_verify,
          "list-devices": cmd_devices, "open-download": cmd_open}[a.cmd]
    return fn(a, lang, platform)
