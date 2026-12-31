import hashlib
import os
import tempfile
import unittest

from windows_usb_forge import verify as v

DATA = b"hello windows" * 1000
H = hashlib.sha256(DATA).hexdigest()


class VerifyTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp()
        os.write(fd, DATA)
        os.close(fd)
        self.addCleanup(os.remove, self.path)

    def test_normalize_formats(self):
        self.assertEqual(v.normalize_hash(H.upper()), H)
        self.assertEqual(v.normalize_hash("  %s\n" % H), H)
        colon = ":".join(H[i:i + 2] for i in range(0, 64, 2))
        self.assertEqual(v.normalize_hash(colon), H)
        self.assertEqual(v.normalize_hash("SHA256: " + H), H)
        self.assertEqual(v.normalize_hash("sha-256=" + H), H)
        spaced = " ".join(H[i:i + 8] for i in range(0, 64, 8))
        self.assertEqual(v.normalize_hash(spaced), H)

    def test_normalize_rejects(self):
        for bad in ("", "abc", H[:-1], H + "0", "g" * 64, None):
            with self.assertRaises(ValueError):
                v.normalize_hash(bad)

    def test_sha256_file(self):
        self.assertEqual(v.sha256_file(self.path), H)

    def test_progress(self):
        calls = []
        v.sha256_file(self.path, progress=lambda d, t: calls.append((d, t)), chunk=4096)
        self.assertEqual(calls[-1], (len(DATA), len(DATA)))
        self.assertGreater(len(calls), 1)

    def test_cancel(self):
        with self.assertRaises(v.Cancelled):
            v.sha256_file(self.path, cancel=lambda: True)

    def test_cancel_midway(self):
        state = {"n": 0}

        def cancel():
            state["n"] += 1
            return state["n"] > 2

        with self.assertRaises(v.Cancelled):
            v.sha256_file(self.path, cancel=cancel, chunk=1024)

    def test_match(self):
        r = v.verify_iso(self.path, H.upper())
        self.assertEqual((r.state, r.computed), (v.MATCH, H))

    def test_mismatch(self):
        r = v.verify_iso(self.path, "0" * 64)
        self.assertEqual(r.state, v.MISMATCH)
        self.assertEqual(r.computed, H)

    def test_not_compared(self):
        for s in (None, "", "   "):
            r = v.verify_iso(self.path, s)
            self.assertEqual(r.state, v.NOT_COMPARED)
            self.assertEqual(r.computed, H)

    def test_invalid_supplied_raises(self):
        with self.assertRaises(ValueError):
            v.verify_iso(self.path, "nothex")

    def test_compare_states(self):
        self.assertEqual(v.compare(H, H), v.MATCH)
        self.assertEqual(v.compare(H, "1" * 64), v.MISMATCH)
        self.assertEqual(v.compare(H, None), v.NOT_COMPARED)

    def test_hashes_equal(self):
        self.assertTrue(v.hashes_equal(H, H))
        self.assertFalse(v.hashes_equal(H, "0" * 64))


if __name__ == "__main__":
    unittest.main()
