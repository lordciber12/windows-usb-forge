"""Typed confirmation: the user must type the exact device id. No default, no yes-to-all."""
from .i18n import t


class ConfirmError(Exception):
    pass


class Confirmation(object):
    """Proof that the exact device id was typed. Create only via confirm_typed()."""

    def __init__(self, token):
        self.token = token


def expected_token(device):
    return device.id if device.id.startswith("PhysicalDrive") else device.path


def confirm_typed(device, typed):
    token = expected_token(device)
    if typed is None or typed.strip() != token:
        raise ConfirmError("typed text does not match %s" % token)
    return Confirmation(token)


def prompt(device, input_fn=input, out=print, lang="en"):
    token = expected_token(device)
    out(t("confirm.warn", lang, label=device.label, size="%.1f" % (device.size / 1e9), path=device.path))
    try:
        typed = input_fn(t("confirm.ask", lang, token=token) + " ")
    except (EOFError, KeyboardInterrupt):
        raise ConfirmError("no answer")
    return confirm_typed(device, typed)
