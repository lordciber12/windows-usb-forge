"""SHA-256 of the ISO versus the hash the user copied from Microsoft's page.

The tool never invents or downloads hashes: it only compares with what you supply.
"""
import hashlib
import hmac
import re
from collections import namedtuple

MATCH = "match"
MISMATCH = "mismatch"
NOT_COMPARED = "not_compared"

VerifyResult = namedtuple("VerifyResult", "state computed expected")


class Cancelled(Exception):
    pass


def normalize_hash(text):
    """Accept upper/lower case, spaces, colons, dashes, 'SHA256:' prefix."""
    if text is None:
        raise ValueError("no hash")
    s = re.sub(r"^\s*sha-?256\s*[:=]?", "", text, flags=re.I)
    s = re.sub(r"[\s:\-]", "", s).lower()
    if not re.fullmatch(r"[0-9a-f]{64}", s):
        raise ValueError("not a SHA-256 value (need 64 hex characters)")
    return s


def sha256_file(path, progress=None, cancel=None, chunk=1 << 20):
    import os
    total = os.path.getsize(path)
    h = hashlib.sha256()
    done = 0
    with open(path, "rb") as f:
        while True:
            if cancel is not None and cancel():
                raise Cancelled()
            block = f.read(chunk)
            if not block:
                break
            h.update(block)
            done += len(block)
            if progress is not None:
                progress(done, total)
    return h.hexdigest()


def hashes_equal(a, b):
    return hmac.compare_digest(a.encode("ascii"), b.encode("ascii"))


def compare(computed, supplied):
    """Return MATCH / MISMATCH / NOT_COMPARED. Invalid supplied text -> ValueError."""
    if supplied is None or not str(supplied).strip():
        return NOT_COMPARED
    expected = normalize_hash(supplied)
    return MATCH if hashes_equal(normalize_hash(computed), expected) else MISMATCH


def verify_iso(path, supplied=None, progress=None, cancel=None):
    expected = None
    if supplied is not None and str(supplied).strip():
        expected = normalize_hash(supplied)  # fail early on bad input
    computed = sha256_file(path, progress, cancel)
    return VerifyResult(compare(computed, expected), computed, expected)
