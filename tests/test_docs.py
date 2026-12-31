"""Docs and release tooling: links point at real files, versions agree, the release builder works."""
import os
import re
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import build_release  # noqa: E402
import make_mockups  # noqa: E402

DOCS = ("README.md", "README.es.md", "docs/HOW_IT_WORKS.md", "docs/PACKAGING.md",
        "SECURITY.md", "CONTRIBUTING.md", "CHANGELOG.md")
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)|src=\"([^\"]+)\"")
CODE_PATH = re.compile(r"`((?:docs|tools|ci|assets|src|tests)/[A-Za-z0-9_./<>-]+)`")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class LocalReferences(unittest.TestCase):
    def test_markdown_and_html_links_exist(self):
        for doc in DOCS:
            base = os.path.dirname(os.path.join(ROOT, doc))
            for m in LINK.finditer(read(doc)):
                target = m.group(1) or m.group(2)
                if re.match(r"[a-z]+:", target) or target.startswith("#"):
                    continue
                path = os.path.normpath(os.path.join(base, target.split("#")[0]))
                self.assertTrue(os.path.exists(path), "%s links to missing %s" % (doc, target))

    def test_readme_code_paths_exist(self):
        for doc in ("README.md", "README.es.md", "docs/PACKAGING.md"):
            for m in CODE_PATH.finditer(read(doc)):
                p = m.group(1)
                if any(c in p for c in "<>") or p.endswith("/"):
                    continue
                if p.startswith(("docs/mockups", ".github")):
                    continue  # generated on demand
                self.assertTrue(os.path.exists(os.path.join(ROOT, p)), "%s mentions missing %s" % (doc, p))

    def test_readmes_cross_link_and_cover_all_screenshots(self):
        self.assertIn("(README.es.md)", read("README.md"))
        self.assertIn("(README.md)", read("README.es.md"))
        shots = sorted(n for n in os.listdir(os.path.join(ROOT, "docs", "screenshots")) if n.endswith(".png"))
        for doc in ("README.md", "README.es.md"):
            for n in shots:
                self.assertIn("docs/screenshots/" + n, read(doc))

    def test_no_invented_donation_urls(self):
        for doc in ("README.md", "README.es.md"):
            text = read(doc)
            for host in ("ko-fi.com", "paypal.", "github.com/sponsors"):
                self.assertNotIn(host, text)
            self.assertIn("TODO", text)


class Versions(unittest.TestCase):
    def test_version_consistent(self):
        v = build_release.read_version()
        self.assertIn('version = "%s"' % v, read("pyproject.toml"))
        self.assertIn("## " + v, read("CHANGELOG.md"))


class ReleaseBuilder(unittest.TestCase):
    def test_zip_and_sums(self):
        with tempfile.TemporaryDirectory() as out:
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(build_release.main(["--out", out]), 0)
            name = "windows-usb-forge-%s.zip" % build_release.read_version()
            zpath = os.path.join(out, name)
            with zipfile.ZipFile(zpath) as z:
                names = z.namelist()
            prefix = name[:-4] + "/"
            for need in ("README.md", "README.es.md", "LICENSE", "pyproject.toml",
                         "src/windows_usb_forge/__init__.py", "assets/logo.png"):
                self.assertIn(prefix + need, names)
            self.assertFalse([n for n in names if "__pycache__" in n or n.endswith(".pyc")])
            self.assertFalse([n for n in names if "/dist/" in n or "/.git/" in n])
            with open(os.path.join(out, "SHA256SUMS"), encoding="utf-8") as f:
                line = f.read().strip()
            digest, fname = line.split("  ")
            self.assertEqual(fname, name)
            self.assertEqual(digest, build_release.sha256_file(zpath))

    def test_zip_is_reproducible(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            pa, pb = build_release.build_zip(a), build_release.build_zip(b)
            self.assertEqual(build_release.sha256_file(pa), build_release.sha256_file(pb))

    def test_dist_is_ignored(self):
        self.assertIn("dist/", read(".gitignore").splitlines())


class Mockups(unittest.TestCase):
    @staticmethod
    def _quiet(root):
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            make_mockups.main([], root=root)

    def test_nothing_written_when_all_pages_have_screenshots(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "docs", "screenshots"))
            for name, _, _ in make_mockups.PAGES:
                open(os.path.join(root, "docs", "screenshots", name + ".png"), "wb").close()
            self._quiet(root)
            self.assertFalse(os.path.exists(os.path.join(root, "docs", "mockups")))

    def test_missing_page_gets_labelled_svg(self):
        with tempfile.TemporaryDirectory() as root:
            self._quiet(root)
            svgs = os.listdir(os.path.join(root, "docs", "mockups"))
            self.assertEqual(len(svgs), len(make_mockups.PAGES))
            with open(os.path.join(root, "docs", "mockups", svgs[0]), encoding="utf-8") as f:
                text = f.read()
            self.assertIn("not a screenshot", text)


if __name__ == "__main__":
    unittest.main()
