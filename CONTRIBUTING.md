# Contributing

Thanks for helping. This is a small, safety-focused project.

## Setup and tests

Python 3.8+ compatible code, standard library only (no new runtime dependencies without discussion).

```
PYTHONPATH=src python -m unittest discover -s tests -t . -v
xvfb-run -a env PYTHONPATH=src python -m unittest discover -s tests -t . -v   # headless Linux: runs the GUI tests too
```

GUI tests are skipped when Tkinter or a display is missing. Set `WINDOWS_USB_FORGE_SIMULATE=1` when experimenting so nothing real runs.

## Ground rules

- **Never weaken the safety model**: typed device id, never the system disk, simulation by default, hash check. Tests must cover changes here, using fakes (no test may touch a real device).
- No telemetry, no network calls, no bundled ISOs, no activation or key tooling.
- Do not add a TPM / Secure Boot bypass without an explicit owner decision (see roadmap in the README).
- Every user-facing string needs English and Spanish (`lang_*.py`); a test checks parity.
- Be honest in docs: say what was and was not verified on real hardware.
- Keep Python 3.8 compatibility (no `match`, no `X | Y` type unions, no 3.9+ stdlib APIs).

## Pull requests

Keep them small, describe what you ran, and update `CHANGELOG.md`. Regenerate screenshots with `tools/screenshot.py` (see its docstring) only if the GUI changed. Workflow files live in `ci/github-workflows/` and are copied to `.github/workflows/` by the maintainer.

By contributing you agree your work is released under the MIT License.
