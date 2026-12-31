import unittest

from windows_usb_forge import verify, wizard
from windows_usb_forge.devices import Device
from windows_usb_forge.isoinfo import IsoReport
from windows_usb_forge.wizard import WizardController

H1 = "a" * 64
H2 = "b" * 64


def iso(windows=True, big=False):
    r = IsoReport("/x/Win11.iso")
    r.is_windows, r.install_image, r.install_size = windows, "wim", 5 * 1024 ** 3 if big else 3 * 1024 ** 3
    r.wim_too_big_for_fat32 = big
    return r


def usb(n=1):
    return Device("sd%s" % n, "/dev/sd%s" % n, 32 * 10 ** 9, model="Stick", transport="usb", removable=True)


def at_iso_step(**kw):
    c = WizardController(env={})
    c.set_version("11")
    assert c.next()
    return c


def ready_iso(c, hash_text=H1, computed=H1, report=None):
    c.set_iso("/x/Win11.iso")
    c.set_computed_hash(computed)
    c.set_hash_text(hash_text)
    c.set_iso_report(report or iso())


class SimulationTests(unittest.TestCase):
    def test_default_on(self):
        self.assertTrue(WizardController(env={}).state.simulate)

    def test_can_turn_off_without_env(self):
        c = WizardController(env={})
        self.assertFalse(c.set_simulate(False))
        self.assertFalse(c.state.simulate)
        self.assertTrue(c.set_simulate(True))

    def test_env_locks_on(self):
        for val in ("1", "true", "YES", "on"):
            c = WizardController(env={"WINDOWS_USB_FORGE_SIMULATE": val})
            self.assertTrue(c.simulation_locked)
            self.assertTrue(c.set_simulate(False), val)
            self.assertTrue(c.state.simulate)

    def test_env_lock_overrides_initial_state(self):
        st = wizard.WizardState(simulate=False)
        c = WizardController(env={"WINDOWS_USB_FORGE_SIMULATE": "1"}, state=st)
        self.assertTrue(c.state.simulate)

    def test_env_zero_does_not_lock(self):
        c = WizardController(env={"WINDOWS_USB_FORGE_SIMULATE": "0"})
        self.assertFalse(c.simulation_locked)
        self.assertFalse(c.set_simulate(False))


class NavigationTests(unittest.TestCase):
    def test_welcome_needs_version(self):
        c = WizardController(env={})
        self.assertEqual(c.step, "welcome")
        self.assertFalse(c.can_next())
        self.assertFalse(c.next())
        with self.assertRaises(ValueError):
            c.set_version("7")
        c.set_version(10)
        self.assertEqual(c.state.version, "10")
        self.assertTrue(c.next())
        self.assertEqual(c.step, "iso")

    def test_readiness_step_optional(self):
        c = WizardController(env={})
        c.set_version("11")
        self.assertEqual(c.visible_steps(), ["welcome", "iso", "usb", "write", "done"])
        c.set_readiness_check(True)
        self.assertEqual(c.visible_steps()[1], "readiness")
        c.next()
        self.assertEqual(c.step, "readiness")
        self.assertTrue(c.can_next())  # informational and skippable: no report needed
        self.assertTrue(c.next())
        self.assertEqual(c.step, "iso")

    def test_turning_readiness_off_clears_report(self):
        c = WizardController(env={})
        c.set_readiness_check(True)
        c.state.readiness = object()
        c.set_readiness_check(False)
        self.assertIsNone(c.state.readiness)

    def test_back_and_done_steps(self):
        c = at_iso_step()
        self.assertEqual(c.done_steps(), ["welcome"])
        self.assertTrue(c.back())
        self.assertEqual(c.step, "welcome")
        self.assertFalse(c.can_back())
        self.assertFalse(c.back())


class IsoGatingTests(unittest.TestCase):
    def test_nothing_yet(self):
        self.assertFalse(at_iso_step().can_next())

    def test_match_and_windows(self):
        c = at_iso_step()
        ready_iso(c)
        self.assertEqual(c.hash_state(), verify.MATCH)
        self.assertTrue(c.can_next())

    def test_match_formats(self):
        c = at_iso_step()
        ready_iso(c, hash_text="SHA256: " + ":".join([H1[i:i + 2].upper() for i in range(0, 64, 2)]))
        self.assertEqual(c.hash_state(), verify.MATCH)
        self.assertTrue(c.can_next())

    def test_mismatch_blocks_even_with_optin(self):
        c = at_iso_step()
        ready_iso(c, hash_text=H2)
        self.assertEqual(c.hash_state(), verify.MISMATCH)
        self.assertFalse(c.can_next())
        c.set_allow_unverified(True)
        self.assertFalse(c.can_next())

    def test_no_hash_needs_optin(self):
        c = at_iso_step()
        ready_iso(c, hash_text="")
        self.assertEqual(c.hash_state(), verify.NOT_COMPARED)
        self.assertFalse(c.can_next())
        c.set_allow_unverified(True)
        self.assertTrue(c.can_next())
        c.set_allow_unverified(False)
        self.assertFalse(c.can_next())

    def test_invalid_hash_text_is_not_a_match_and_not_unverified_pass(self):
        c = at_iso_step()
        ready_iso(c, hash_text="12345")
        self.assertTrue(c.state.hash_invalid)
        self.assertEqual(c.hash_state(), verify.NOT_COMPARED)
        self.assertFalse(c.can_next())
        c.set_allow_unverified(True)
        self.assertFalse(c.can_next())
        c.set_hash_text(H1)
        self.assertFalse(c.state.hash_invalid)
        self.assertTrue(c.can_next())

    def test_not_windows_blocks(self):
        for rep in (iso(windows=False), iso(windows=None), None):
            c = at_iso_step()
            ready_iso(c, report=rep)
            c.set_iso_report(rep)
            c.set_allow_unverified(True)
            self.assertFalse(c.can_next(), rep and rep.is_windows)

    def test_file_not_hashed_yet_blocks(self):
        c = at_iso_step()
        ready_iso(c, computed=None)
        c.set_computed_hash(None)
        c.set_allow_unverified(True)
        self.assertFalse(c.can_next())

    def test_new_iso_resets_everything(self):
        c = at_iso_step()
        ready_iso(c)
        c.set_allow_unverified(True)
        c.set_iso("/y/other.iso")
        self.assertIsNone(c.state.computed_hash)
        self.assertIsNone(c.state.iso_report)
        self.assertFalse(c.state.allow_unverified)
        self.assertFalse(c.can_next())

    def test_new_iso_drops_device_confirmation(self):
        c = at_iso_step()
        ready_iso(c)
        d = usb()
        c.set_devices([d])
        c.select_device(d)
        self.assertTrue(c.confirm_device("/dev/sd1"))
        c.set_iso("/y/other.iso")
        self.assertIsNone(c.state.confirmation)

    def test_split_notice(self):
        c = at_iso_step()
        self.assertFalse(c.split_notice())
        c.set_iso_report(iso(big=True))
        self.assertTrue(c.split_notice())
        c.set_iso_report(iso(big=False))
        self.assertFalse(c.split_notice())


def at_usb_step():
    c = at_iso_step()
    ready_iso(c)
    assert c.next() and c.step == "usb"
    return c


class UsbGatingTests(unittest.TestCase):
    def test_needs_device_and_confirmation(self):
        c = at_usb_step()
        d = usb()
        c.set_devices([d])
        self.assertFalse(c.can_next())
        c.select_device(d)
        self.assertFalse(c.can_next())
        self.assertTrue(c.confirm_device("/dev/sd1"))
        self.assertTrue(c.can_next())

    def test_wrong_or_empty_typing(self):
        c = at_usb_step()
        d = usb()
        c.set_devices([d])
        c.select_device(d)
        for typed in ("", "sd1", "/dev/sd2", "yes", None, "/dev/sd1x"):
            self.assertFalse(c.confirm_device(typed), typed)
            self.assertFalse(c.can_next())

    def test_whitespace_tolerated_only(self):
        c = at_usb_step()
        d = usb()
        c.set_devices([d])
        c.select_device(d)
        self.assertTrue(c.confirm_device("  /dev/sd1 \n"))

    def test_confirm_without_device(self):
        self.assertFalse(at_usb_step().confirm_device("/dev/sd1"))

    def test_cannot_select_unlisted_device(self):
        c = at_usb_step()
        c.set_devices([usb(1)])
        with self.assertRaises(ValueError):
            c.select_device(usb(2))

    def test_changing_device_drops_confirmation(self):
        c = at_usb_step()
        a, b = usb(1), usb(2)
        c.set_devices([a, b])
        c.select_device(a)
        c.confirm_device("/dev/sd1")
        c.select_device(b)
        self.assertIsNone(c.state.confirmation)
        self.assertFalse(c.can_next())
        self.assertFalse(c.confirm_device("/dev/sd1"))
        self.assertTrue(c.confirm_device("/dev/sd2"))

    def test_reselecting_same_device_keeps_confirmation(self):
        c = at_usb_step()
        a = usb(1)
        c.set_devices([a])
        c.select_device(a)
        c.confirm_device("/dev/sd1")
        c.select_device(a)
        self.assertTrue(c.can_next())

    def test_device_unplugged_clears_selection(self):
        c = at_usb_step()
        a = usb(1)
        c.set_devices([a])
        c.select_device(a)
        c.confirm_device("/dev/sd1")
        c.set_devices([])
        self.assertIsNone(c.state.device)
        self.assertFalse(c.can_next())

    def test_windows_style_id(self):
        c = at_usb_step()
        d = Device("PhysicalDrive3", "\\\\.\\PhysicalDrive3", 16 * 10 ** 9, transport="usb")
        c.set_devices([d])
        c.select_device(d)
        self.assertFalse(c.confirm_device("\\\\.\\PhysicalDrive3"))
        self.assertTrue(c.confirm_device("PhysicalDrive3"))


class WriteProgressTests(unittest.TestCase):
    def at_write(self):
        c = at_usb_step()
        d = usb()
        c.set_devices([d])
        c.select_device(d)
        c.confirm_device("/dev/sd1")
        self.assertTrue(c.next())
        self.assertEqual(c.step, "write")
        return c

    def test_progress_fraction(self):
        c = self.at_write()
        self.assertEqual(c.progress_fraction(), 0.0)
        c.begin_write(4)
        self.assertFalse(c.can_next())
        c.step_progress("partition", 0.5)
        self.assertAlmostEqual(c.progress_fraction(), 0.125)
        c.step_done()
        self.assertAlmostEqual(c.progress_fraction(), 0.25)
        c.step_progress("copy", 2.0)  # clamped
        self.assertAlmostEqual(c.progress_fraction(), 0.5)
        for _ in range(3):
            c.step_done()
        self.assertEqual(c.progress_fraction(), 1.0)
        self.assertEqual(c.state.write_state, wizard.FINISHED)
        self.assertTrue(c.can_next())
        c.step_done()  # extra calls never exceed the total
        self.assertEqual(c.progress_fraction(), 1.0)

    def test_no_back_while_running(self):
        c = self.at_write()
        c.begin_write(2)
        self.assertFalse(c.can_back())
        self.assertFalse(c.back())
        c.fail_write("boom")
        self.assertEqual(c.state.write_state, wizard.FAILED)
        self.assertFalse(c.can_next())
        self.assertTrue(c.back())
        self.assertEqual(c.state.write_state, wizard.IDLE)
        self.assertEqual(c.progress_fraction(), 0.0)

    def test_begin_requires_confirmation_and_steps(self):
        c = self.at_write()
        with self.assertRaises(ValueError):
            c.begin_write(0)
        c.state.confirmation = None
        with self.assertRaises(ValueError):
            c.begin_write(3)

    def test_done_step_is_final(self):
        c = self.at_write()
        c.begin_write(1)
        c.step_done()
        self.assertTrue(c.next())
        self.assertEqual(c.step, "done")
        self.assertFalse(c.can_next())
        self.assertFalse(c.can_back())
        self.assertFalse(c.next())


if __name__ == "__main__":
    unittest.main()
