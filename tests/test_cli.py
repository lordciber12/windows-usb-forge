import contextlib
import hashlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from windows_usb_forge import cli, isoinfo, runner
from windows_usb_forge.devices import Device
from windows_usb_forge.proc import CommandResult
from tests.test_devices import blk, lsblk, GB

DATA = b"iso-bytes" * 100
H = hashlib.sha256(DATA).hexdigest()
USB = blk("sdb", 32 * GB, tran="usb", rm=True, hotplug=True)
SYS = blk("sda", 500 * GB, tran="sata", children=[blk("sda1", 500 * GB, "part", mps=["/"])])


def run(argv, **kw):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv, **kw)
    return code, out.getvalue(), err.getvalue()


def win_report(path="x", wim=5 * 1024 ** 3):
    r = isoinfo.IsoReport(path)
    r.size = 5 * GB
    isoinfo.analyze(r, {"sources/install.wim": wim, "sources/boot.wim": 1, "bootmgr": 1,
                        "efi/boot/bootx64.efi": 1})
    return r


class Base(unittest.TestCase):
    def setUp(self):
        fd, self.iso = tempfile.mkstemp(suffix=".iso")
        os.write(fd, DATA)
        os.close(fd)
        self.addCleanup(os.remove, self.iso)


class SimpleCommands(Base):
    def test_version(self):
        code, out, _ = run(["version"])
        self.assertEqual(code, 0)
        self.assertIn("windows-usb-forge 0.1.0", out)

    def test_usage_errors_exit_2(self):
        self.assertEqual(run([])[0], 2)
        self.assertEqual(run(["bogus"])[0], 2)
        self.assertEqual(run(["verify"])[0], 2)

    def test_help_exit_0(self):
        self.assertEqual(run(["--help"])[0], 0)

    def test_verify_match_mismatch_notcompared_bad(self):
        self.assertEqual(run(["verify", self.iso, "--sha256", H.upper()])[0], cli.EXIT_OK)
        code, out, _ = run(["verify", self.iso, "--sha256", "0" * 64])
        self.assertEqual(code, cli.EXIT_MISMATCH)
        self.assertIn("MISMATCH", out)
        code, out, _ = run(["verify", self.iso])
        self.assertEqual(code, cli.EXIT_NOT_COMPARED)
        self.assertIn(H, out)
        self.assertEqual(run(["verify", self.iso, "--sha256", "zzz"])[0], cli.EXIT_USAGE)
        self.assertEqual(run(["verify", self.iso + ".nope"])[0], cli.EXIT_ERROR)

    def test_verify_spanish(self):
        self.assertIn("NO COINCIDE", run(["--lang", "es", "verify", self.iso, "--sha256", "1" * 64])[1])

    def test_open_download_prints_official_urls(self):
        code, out, _ = run(["open-download", "--windows", "10"])
        self.assertEqual(code, 0)
        self.assertIn("https://www.microsoft.com/software-download/windows10", out)
        self.assertIn("windows11", run(["open-download"])[1])

    def test_open_download_opens_only_with_flag(self):
        with mock.patch("webbrowser.open") as wb:
            run(["open-download"])
            wb.assert_not_called()
            run(["open-download", "--open"])
            wb.assert_called_once_with("https://www.microsoft.com/software-download/windows11")

    def test_open_download_refuses_non_microsoft(self):
        with mock.patch.dict(cli.sources.OFFICIAL_URLS, {"11": "https://evil.example/x"}), \
                mock.patch("webbrowser.open") as wb:
            with self.assertRaises(AssertionError):  # official_url asserts the allow-list
                run(["open-download"])
            wb.assert_not_called()

    def test_inspect(self):
        with mock.patch.object(isoinfo, "inspect_iso", return_value=win_report()):
            code, out, _ = run(["inspect", self.iso])
            self.assertEqual(code, 0)
            self.assertIn("Windows installer", out)
            self.assertIn("split", out)
            code, out, _ = run(["inspect", self.iso, "--json"])
            self.assertEqual(json.loads(out)["install_image"], "wim")

    def test_inspect_not_windows_and_undetermined(self):
        r = isoinfo.IsoReport("x")
        isoinfo.analyze(r, {"a": 1})
        with mock.patch.object(isoinfo, "inspect_iso", return_value=r):
            self.assertEqual(run(["inspect", self.iso])[0], cli.EXIT_ERROR)
        u = isoinfo.IsoReport("x")
        with mock.patch.object(isoinfo, "inspect_iso", return_value=u):
            code, out, _ = run(["inspect", self.iso])
            self.assertEqual(code, 0)
            self.assertIn("7z", out)

    def test_inspect_missing_file(self):
        self.assertEqual(run(["inspect", self.iso + ".nope"])[0], cli.EXIT_ERROR)


class ReadinessCmd(unittest.TestCase):
    GOOD = {"is_64bit": True, "uefi": True, "secure_boot": "enabled", "tpm_present": True,
            "tpm_enabled": True, "tpm_version": "2.0", "ram_bytes": 16 * 1024 ** 3,
            "disk_bytes": 512 * 10 ** 9, "cpu_name": "Intel(R) Core(TM) i7-10700", "cpu_cores": 8,
            "cpu_mhz": 2900}

    def test_text_and_json_ok(self):
        with mock.patch.object(cli.collectors, "collect", return_value=self.GOOD):
            code, out, _ = run(["readiness"])
            self.assertEqual(code, 0)
            self.assertIn("TPM", out)
            code, out, _ = run(["readiness", "--json", "--lang", "es"])
            self.assertEqual(json.loads(out)["overall"], "pass")

    def test_fail_exit_9(self):
        with mock.patch.object(cli.collectors, "collect", return_value=dict(self.GOOD, ram_bytes=1)):
            self.assertEqual(run(["readiness"])[0], cli.EXIT_NOT_READY)

    def test_unreadable_is_warn_exit_0(self):
        with mock.patch.object(cli.collectors, "collect", return_value={}):
            self.assertEqual(run(["readiness"])[0], 0)


class ListDevicesCmd(Base):
    def devs(self):
        from windows_usb_forge import devices
        return devices.parse_lsblk(lsblk(USB, SYS))

    def test_lists_only_safe(self):
        with mock.patch.object(cli.devices, "list_devices", return_value=self.devs()):
            code, out, _ = run(["list-devices"], platform="linux")
            self.assertEqual(code, 0)
            self.assertIn("/dev/sdb", out)
            self.assertNotIn("/dev/sda", out)
            code, out, _ = run(["list-devices", "--all", "--allow-fixed-disk"], platform="linux")
            self.assertIn("REFUSED /dev/sda", out)
            self.assertIn("system:/", out)

    def test_json(self):
        with mock.patch.object(cli.devices, "list_devices", return_value=self.devs()):
            data = json.loads(run(["list-devices", "--json", "--all"], platform="linux")[1])
            self.assertEqual([d["id"] for d in data["offered"]], ["sdb"])
            self.assertEqual(data["refused"][0]["id"], "sda")

    def test_error_and_none(self):
        with mock.patch.object(cli.devices, "list_devices", side_effect=RuntimeError("x")):
            self.assertEqual(run(["list-devices"])[0], cli.EXIT_ERROR)
        with mock.patch.object(cli.devices, "list_devices", return_value=[]):
            self.assertIn("No safe", run(["list-devices"])[1])


class WriteCmd(Base):
    def setUp(self):
        super().setUp()
        from windows_usb_forge import devices
        self.devs = devices.parse_lsblk(lsblk(USB, SYS))
        self.env = mock.patch.dict(os.environ, {runner.ENV_VAR: "1"})
        self.env.start()
        self.addCleanup(self.env.stop)
        for target, kw in (("windows_usb_forge.cli_write.isoinfo.inspect_iso", {"return_value": win_report()}),
                           ("windows_usb_forge.cli_write.devices.list_devices", {"return_value": self.devs})):
            m = mock.patch(target, **kw)
            m.start()
            self.addCleanup(m.stop)
        sp = mock.patch("subprocess.call", side_effect=AssertionError("subprocess used"))
        sp.start()
        self.addCleanup(sp.stop)

    def w(self, *extra, **kw):
        return run(["write", self.iso, "/dev/sdb", "--sha256", H] + list(extra), platform="linux", **kw)

    def test_dry_run_default(self):
        code, out, _ = self.w()
        self.assertEqual(code, 0)
        self.assertIn("wimlib-imagex split", out)
        self.assertIn("Dry run", out)

    def test_needs_hash_or_flag(self):
        code, _, err = run(["write", self.iso, "/dev/sdb"], platform="linux")
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("--i-know-unverified", err)

    def test_unverified_flag_allows_with_warning(self):
        code, out, err = run(["write", self.iso, "/dev/sdb", "--i-know-unverified"], platform="linux")
        self.assertEqual(code, 0)
        self.assertIn("not verified", err)

    def test_hash_mismatch_blocks_even_with_unverified_flag(self):
        code, _, _ = run(["write", self.iso, "/dev/sdb", "--sha256", "0" * 64, "--i-know-unverified"],
                         platform="linux")
        self.assertEqual(code, cli.EXIT_MISMATCH)

    def test_bad_hash(self):
        self.assertEqual(run(["write", self.iso, "/dev/sdb", "--sha256", "xx"], platform="linux")[0],
                         cli.EXIT_USAGE)

    def test_system_disk_refused_even_with_allow_fixed(self):
        for extra in ([], ["--allow-fixed-disk"]):
            code, _, err = run(["write", self.iso, "/dev/sda", "--sha256", H, "--write"] + extra,
                               platform="linux", input_fn=lambda q: "/dev/sda")
            self.assertEqual(code, cli.EXIT_DEVICE)
            self.assertIn("system", err)

    def test_unknown_device(self):
        code, _, _ = run(["write", self.iso, "/dev/sdx", "--sha256", H], platform="linux")
        self.assertEqual(code, cli.EXIT_DEVICE)

    def test_not_windows_iso(self):
        r = isoinfo.IsoReport("x")
        isoinfo.analyze(r, {"casper/x": 1})
        with mock.patch("windows_usb_forge.cli_write.isoinfo.inspect_iso", return_value=r):
            self.assertEqual(self.w()[0], cli.EXIT_ERROR)

    def test_wrong_confirmation_aborts(self):
        for typed in ("yes", "", "/dev/sdc"):
            code, _, err = self.w("--write", input_fn=lambda q, t=typed: t)
            self.assertEqual(code, cli.EXIT_ABORTED)
            self.assertIn("Nothing was changed", err)

    def test_correct_confirmation_simulates_only(self):
        code, out, _ = self.w("--write", input_fn=lambda q: "/dev/sdb")
        self.assertEqual(code, 0)
        self.assertIn("[simulated] wipefs --all /dev/sdb", out)
        self.assertIn("no command was run", out)

    def test_real_mode_needs_admin(self):
        with mock.patch.dict(os.environ, {runner.ENV_VAR: "0"}), \
                mock.patch("windows_usb_forge.cli_write.planmod.missing_tools", return_value=[]), \
                mock.patch("windows_usb_forge.runner.is_admin", return_value=False):
            code, _, err = self.w("--write", input_fn=lambda q: "/dev/sdb",)
        self.assertEqual(code, cli.EXIT_NEEDS_ADMIN)
        self.assertIn("never elevates", err)

    def test_real_mode_missing_tools(self):
        with mock.patch.dict(os.environ, {runner.ENV_VAR: "0"}), \
                mock.patch("windows_usb_forge.cli_write.planmod.missing_tools",
                           return_value=[("wimlib-imagex", "apt install wimtools")]):
            code, _, err = self.w("--write", input_fn=lambda q: "/dev/sdb")
        self.assertEqual(code, cli.EXIT_MISSING_TOOLS)
        self.assertIn("wimtools", err)

    def test_real_mode_runs_with_fake_executor(self):
        calls = []
        orig = runner.Runner.__init__

        def init(self_, execute=False, env=None, executor=None, platform=None, admin_check=None):
            orig(self_, execute, {}, (lambda a: calls.append(a) or 0), platform,
                 lambda: True)

        with mock.patch.dict(os.environ, {runner.ENV_VAR: "0"}), \
                mock.patch("windows_usb_forge.cli_write.planmod.missing_tools", return_value=[]), \
                mock.patch.object(runner.Runner, "__init__", init):
            code, out, _ = self.w("--write", input_fn=lambda q: "/dev/sdb")
        self.assertEqual(code, 0)
        self.assertEqual(calls[0][:2], ["wipefs", "--all"])
        self.assertIn("Done", out)

    def test_windows_dry_run(self):
        from windows_usb_forge import devices
        wd = devices.parse_windows_disks(json.dumps({"system_disk": 0, "disks": [
            {"Number": 0, "FriendlyName": "S", "Size": 500 * GB, "BusType": "NVMe", "IsBoot": True},
            {"Number": 2, "FriendlyName": "U", "Size": 32 * GB, "BusType": "USB"}]}))
        with mock.patch("windows_usb_forge.cli_write.devices.list_devices", return_value=wd):
            code, out, _ = run(["write", self.iso, "PhysicalDrive2", "--sha256", H], platform="win32")
            self.assertEqual(code, 0)
            self.assertIn("Clear-Disk -Number 2", out)
            code, _, _ = run(["write", self.iso, "PhysicalDrive0", "--sha256", H], platform="win32")
            self.assertEqual(code, cli.EXIT_DEVICE)

    def test_esd_too_big_exit_1(self):
        r = isoinfo.IsoReport("x")
        isoinfo.analyze(r, {"sources/install.esd": 6 * GB, "sources/boot.wim": 1, "bootmgr": 1})
        with mock.patch("windows_usb_forge.cli_write.isoinfo.inspect_iso", return_value=r):
            self.assertEqual(self.w()[0], cli.EXIT_ERROR)


class ExitCodeTable(unittest.TestCase):
    def test_codes_distinct(self):
        codes = [cli.EXIT_OK, cli.EXIT_ERROR, cli.EXIT_USAGE, cli.EXIT_MISMATCH, cli.EXIT_NOT_COMPARED,
                 cli.EXIT_NEEDS_ADMIN, cli.EXIT_ABORTED, cli.EXIT_MISSING_TOOLS, cli.EXIT_DEVICE,
                 cli.EXIT_NOT_READY]
        self.assertEqual(len(set(codes)), len(codes))

    def test_no_dangerous_defaults_in_parser(self):
        a = cli.build_parser().parse_args(["write", "x.iso", "/dev/sdb"])
        self.assertFalse(a.write or a.allow_fixed_disk or a.i_know_unverified)


if __name__ == "__main__":
    unittest.main()


class LangOption(unittest.TestCase):
    def test_lang_before_or_after_subcommand(self):
        with mock.patch.object(cli.collectors, "collect", return_value=ReadinessCmd.GOOD):
            a = run(["--lang", "es", "readiness"])[1]
            b = run(["readiness", "--lang", "es"])[1]
        self.assertEqual(a, b)
        self.assertIn("Este informe", a)
