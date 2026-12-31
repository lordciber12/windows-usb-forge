"""Build a release zip and SHA256SUMS in dist/ (git-ignored). Standard library only.

Usage: python tools/build_release.py [--out DIR] [--wheel]

The zip holds the source tree (src, tests, tools, docs, assets, ci and the top-level docs),
with sorted entries and fixed timestamps, so the same tree gives the same zip.
--wheel also runs `python -m pip wheel . --no-deps` into the output folder (needs pip and
setuptools) and lists the wheel in SHA256SUMS.
Nothing is published or uploaded.
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOP_FILES = ("README.md", "README.es.md", "LICENSE", "CHANGELOG.md", "SECURITY.md",
             "CONTRIBUTING.md", "pyproject.toml", ".gitignore")
TOP_DIRS = ("src", "tests", "tools", "docs", "assets", "ci")
SKIP_DIRS = {"__pycache__", ".git", "dist", "build"}
FIXED_TIME = (2026, 1, 1, 0, 0, 0)


def read_version(root=ROOT):
    with open(os.path.join(root, "src", "windows_usb_forge", "__init__.py"), encoding="utf-8") as f:
        m = re.search(r'__version__\s*=\s*"([^"]+)"', f.read())
    if not m:
        raise SystemExit("cannot find __version__")
    return m.group(1)


def collect_files(root=ROOT):
    """Relative paths (posix style), sorted."""
    found = [f for f in TOP_FILES if os.path.isfile(os.path.join(root, f))]
    for d in TOP_DIRS:
        for dp, dns, fns in os.walk(os.path.join(root, d)):
            dns[:] = sorted(n for n in dns if n not in SKIP_DIRS and not n.endswith(".egg-info"))
            for fn in fns:
                if fn.endswith((".pyc", ".pyo")):
                    continue
                found.append(os.path.relpath(os.path.join(dp, fn), root).replace(os.sep, "/"))
    return sorted(found)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_zip(out_dir, root=ROOT):
    prefix = "windows-usb-forge-%s" % read_version(root)
    path = os.path.join(out_dir, prefix + ".zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in collect_files(root):
            info = zipfile.ZipInfo(prefix + "/" + rel, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(os.path.join(root, rel), "rb") as f:
                z.writestr(info, f.read())
    return path


def build_wheel(out_dir, root=ROOT):
    subprocess.check_call([sys.executable, "-m", "pip", "wheel", root, "--no-deps", "-w", out_dir])
    return sorted(os.path.join(out_dir, n) for n in os.listdir(out_dir) if n.endswith(".whl"))


def write_sums(paths, out_dir):
    sums = os.path.join(out_dir, "SHA256SUMS")
    with open(sums, "w", encoding="utf-8", newline="\n") as f:
        for p in sorted(paths, key=os.path.basename):
            f.write("%s  %s\n" % (sha256_file(p), os.path.basename(p)))
    return sums


def main(argv=None, root=ROOT):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=os.path.join(root, "dist"))
    ap.add_argument("--wheel", action="store_true", help="also build the wheel")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    artifacts = [build_zip(a.out, root)]
    if a.wheel:
        artifacts += build_wheel(a.out, root)
    sums = write_sums(artifacts, a.out)
    for p in artifacts + [sums]:
        print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
