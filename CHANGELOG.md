# Changelog

## Unreleased (step 2A: GUI foundation, no real pages yet)

- New `gui` package: dark theme, pure animation helpers (`anim`), vector Canvas icons, custom widgets (rounded buttons with hover animation, glowing cards, smooth progress bar, status chips, step sidebar, typed-confirmation modal, toasts), main window with animated page transitions, Enter = next / Esc = back, ES/EN switch and simulation switch.
- `wizard.WizardController`: pure-Python steps, state and Next gating (hash match or explicit unverified opt-in, ISO inspected as Windows, device typed-confirmed), write progress model. Simulation defaults to ON and `WINDOWS_USB_FORGE_SIMULATE=1` locks it ON.
- Welcome page (Windows 11 / Windows 10 cards, optional PC check). The other pages are placeholders.
- `python -m windows_usb_forge` without arguments and `windows-usb-forge gui` open the GUI; with no tkinter or display they print a message on stderr and exit 2.
- Logo: `assets/logo.svg`, `assets/logo.png` (made by `tools/make_logo.py`, pure Python) and a runtime window icon (`gui/icon.py`). `tools/screenshot.py` renders `docs/screenshots/page-1-welcome.png`.
- EN + ES GUI strings; tests for easing/blend, wizard gating, PNG validity, launch fallbacks and a GUI smoke test (skipped without tkinter or a display).

## 0.1.0 - unreleased (step 1: engine, no GUI)

- ISO inspection (`isoinfo`): pure-Python ISO9660/UDF detection plus file listing through `7z` or `bsdtar`.
- SHA-256 check against the hash the user copies from Microsoft's page (`verify`).
- Windows 11 readiness report on the target PC, EN + ES (`readiness`, `collectors`).
- Safe USB target discovery for Linux (`lsblk`) and Windows (`Get-Disk`) (`devices`).
- Command plan, simulation-first runner and typed device confirmation (`plan`, `runner`, `confirm`).
- CLI: `readiness`, `inspect`, `verify`, `list-devices`, `write`, `open-download`, `version`.
- CI workflow template in `ci/github-workflows/tests.yml` (copy to `.github/workflows/` yourself).
- Not verified yet on real hardware: see README "Status".
