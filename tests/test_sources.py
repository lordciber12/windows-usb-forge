import unittest

from windows_usb_forge import sources as s


class SourcesTests(unittest.TestCase):
    def test_official_urls_allowed(self):
        for ver in ("10", "11"):
            self.assertTrue(s.is_allowed_url(s.official_url(ver)))

    def test_urls_match_spec(self):
        self.assertEqual(s.official_url(11), "https://www.microsoft.com/software-download/windows11")
        self.assertEqual(s.official_url("10"), "https://www.microsoft.com/software-download/windows10")

    def test_rejects_lookalikes(self):
        for u in ("https://evilmicrosoft.com/x", "https://microsoft.com.evil.com/",
                  "https://microsoft.com@evil.com/", "http://www.microsoft.com/x",
                  "ftp://microsoft.com/", "https://www.microsoft.com:8443/",
                  "https://user:pw@www.microsoft.com/", "file:///etc/passwd", "", "garbage",
                  "https://rufus.ie/"):
            self.assertFalse(s.is_allowed_url(u), u)

    def test_accepts_subdomain_and_case(self):
        self.assertTrue(s.is_allowed_url("https://WWW.Microsoft.COM/a"))
        self.assertTrue(s.is_allowed_url("https://microsoft.com/"))

    def test_unknown_version(self):
        with self.assertRaises(KeyError):
            s.official_url("12")


if __name__ == "__main__":
    unittest.main()
