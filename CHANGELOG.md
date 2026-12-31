# Changelog

## 0.1.0 - pre-release (docs, packaging, release prep)

First tagged version, once the maintainer decides to release; it contains everything in the entries below (engine, CLI and the six-page GUI).

- Docs: `README.md` (English) and `README.es.md` (Spanish), cross-linked, with safety model, readiness limits, FAT32 / `install.wim` split, "Verified vs NOT verified", prior art, roadmap and support placeholders (no real links yet). New `docs/HOW_IT_WORKS.md`, `docs/PACKAGING.md`, `SECURITY.md`, `CONTRIBUTING.md`, `ci/FUNDING.yml.example`.
- Packaging: `pyproject.toml` metadata (classifiers, URLs); `tools/build_release.py` builds a source zip and `SHA256SUMS` in `dist/` (git-ignored); optional PyInstaller recipe documented only (not built or tested).
- `tools/make_mockups.py`: placeholder SVGs for pages without a screenshot (none needed today).
- `tests/test_docs.py`: README links point at existing files; release builder and version consistency.
- No TPM / Secure Boot bypass in this version.
- Not verified: real USB write, real Windows, real ISO, real DISM / wimlib / 7z, a real boot, Python 3.8, human visual review, CI.

## Unreleased (step 2B-2: USB, Create and Done pages)

- USB page (`gui/pages/usb.py`, logic in `gui/ctl_usb.py`): cards with size, model and bus for the drives `devices.split_candidates()` accepts (never the system disk, never internal disks, never smaller than the ISO plus margin; the GUI never passes `allow_fixed_disk`). Nothing is preselected. Refresh button (listing runs in a worker thread), an illustrated empty state, and a visible Simulation switch that shares its state with the window header (still locked ON by `WINDOWS_USB_FORGE_SIMULATE=1`). Selecting a card and pressing Next opens a `DarkModal` that enables Confirm only when the exact device id is typed; there is no yes / yes-to-all. Every visit to the page clears an earlier confirmation.
- Create page (`gui/pages/write.py`, logic in `gui/ctl_write.py`): builds the plan with `plan.build_plan` and runs it through `runner.Runner` in a worker thread. Animated progress bar and a checklist (prepare disk, copy files, split install.wim, sync) ticking from the plan steps, a log pane and Cancel. Simulation is the default: no subprocess is started, no device is opened, no work folder is created, and the real executor is replaced by one that raises if ever called. A real write needs the switch OFF, no environment lock, a typed confirmation in the wizard state, the required tools and root/administrator rights; missing rights or tools stop it before anything changes, with instructions (never auto-elevates). A typed confirmation is good for one real run. Cancel stops after the current step (cleanup steps still run).
- Done page (`gui/pages/done.py`, `gui/ctl_done.py`): boot-menu keys per vendor plus a generic list, choose the UEFI USB entry, Secure Boot note, and a statement that this tool does not bypass Windows 11 requirements. After a simulation it says in a banner and in the title that nothing was written.
- `Page.next_enabled()` and `Page.intercept_next()` hooks in `gui/app.py` (the USB page needs Next to open the confirmation instead of advancing). `WizardState.write_simulated` records whether the last run was a simulation. Shared `gui/scroll.py`.
- EN + ES strings in `lang_usb.py` with a parity test. Tests: `test_ctl_usb.py`, `test_ctl_write.py` (including assertions that simulation never reaches subprocess / `os.open` / `open`), `test_ctl_done.py`, and `test_gui_pages_walk.py`, which walks every wizard page in simulation with fakes (skipped without tkinter or a display).
- `tools/screenshot.py` renders `docs/screenshots/page-4-usb.png`, `page-5-write.png` and `page-6-done.png` from simulated data (made-up devices; nothing was written or read from a real drive).

## Unreleased (step 2B-1: PC check page and ISO page)

- PC check page (`gui/pages/readiness.py`): runs the readiness collectors in a worker thread and shows pass / warn / fail cards with plain-language fixes (ES + EN). It states that it reports the machine running the tool (run it on the TARGET PC) and that the tool does not bypass any requirement. The page is informational: Next is always enabled (`wizard.can_next` no longer waits for a report on this step).
- ISO page (`gui/pages/iso.py`): button that opens Microsoft's official download page (microsoft.com only, via `webbrowser`, nothing is scraped); local ISO picker; field for the SHA-256 from Microsoft's "Verify your download"; hashing in a worker thread with animated progress and Cancel; chips for matches / MISMATCH / not compared, a red banner with an explicit opt-in checkbox for unverified use; inspection notices (Windows ISO, install image size, FAT32 split, missing `7z` / `wimlib-imagex`). Next follows the existing wizard rules.
- Logic lives in tkinter-free controllers (`gui/ctl_readiness.py`, `gui/ctl_iso.py`, `gui/jobs.py`) with injectable collector / hasher / inspector / browser opener, so tests use fakes (no network, no real tools).
- `App.services` keeps page controllers alive across a language switch. `tools/screenshot.py` now takes a page name; added `docs/screenshots/page-2-readiness.png` and `page-3-iso.png` (simulated data).
- New EN + ES strings (`lang_pages.py`), controller tests and a GUI smoke test over pages 1-3 (skipped without tkinter or a display).

## Step 2A: GUI foundation (no real pages yet)

- New `gui` package: dark theme, pure animation helpers (`anim`), vector Canvas icons, custom widgets (rounded buttons with hover animation, glowing cards, smooth progress bar, status chips, step sidebar, typed-confirmation modal, toasts), main window with animated page transitions, Enter = next / Esc = back, ES/EN switch and simulation switch.
- `wizard.WizardController`: pure-Python steps, state and Next gating (hash match or explicit unverified opt-in, ISO inspected as Windows, device typed-confirmed), write progress model. Simulation defaults to ON and `WINDOWS_USB_FORGE_SIMULATE=1` locks it ON.
- Welcome page (Windows 11 / Windows 10 cards, optional PC check). The other pages are placeholders.
- `python -m windows_usb_forge` without arguments and `windows-usb-forge gui` open the GUI; with no tkinter or display they print a message on stderr and exit 2.
- Logo: `assets/logo.svg`, `assets/logo.png` (made by `tools/make_logo.py`, pure Python) and a runtime window icon (`gui/icon.py`). `tools/screenshot.py` renders `docs/screenshots/page-1-welcome.png`.
- EN + ES GUI strings; tests for easing/blend, wizard gating, PNG validity, launch fallbacks and a GUI smoke test (skipped without tkinter or a display).

## Step 1: engine, no GUI

- ISO inspection (`isoinfo`): pure-Python ISO9660/UDF detection plus file listing through `7z` or `bsdtar`.
- SHA-256 check against the hash the user copies from Microsoft's page (`verify`).
- Windows 11 readiness report on the target PC, EN + ES (`readiness`, `collectors`).
- Safe USB target discovery for Linux (`lsblk`) and Windows (`Get-Disk`) (`devices`).
- Command plan, simulation-first runner and typed device confirmation (`plan`, `runner`, `confirm`).
- CLI: `readiness`, `inspect`, `verify`, `list-devices`, `write`, `open-download`, `version`.
- CI workflow template in `ci/github-workflows/tests.yml` (copy to `.github/workflows/` yourself).
- Not verified yet on real hardware: see README "Status".
