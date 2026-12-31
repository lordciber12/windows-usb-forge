"""English / Spanish text. Keys must exist in both languages (see tests)."""
import os

from .lang_en import EN
from .lang_es import ES

STRINGS = {"en": EN, "es": ES}
DEFAULT = "en"


def detect_lang(env=None):
    env = os.environ if env is None else env
    for var in ("WINDOWS_USB_FORGE_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        val = (env.get(var) or "").lower()
        if val[:2] in STRINGS:
            return val[:2]
    return DEFAULT


def t(key, lang=DEFAULT, **kw):
    table = STRINGS.get(lang) or STRINGS[DEFAULT]
    text = table.get(key)
    if text is None:
        text = STRINGS[DEFAULT].get(key, key)
    try:
        return text.format(**kw) if kw else text
    except (KeyError, IndexError):
        return text
