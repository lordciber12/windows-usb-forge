<p align="center"><img src="assets/logo.png" alt="Windows USB Forge logo" width="128"></p>

# Windows USB Forge

**English** · [Español](README.es.md)

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue)
![Platform: Windows | Linux](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey)

Free, open-source (MIT) tool for Windows and Linux that makes a bootable **Windows 10/11 installer USB from an official Microsoft ISO**, and tells you **before you install** whether the PC is ready for Windows 11.

No telemetry, no accounts, no credentials, no payments. No Windows ISO is bundled and there is no activation or key tooling.

> **Pre-release (v0.1.0).** Everything is covered by unit tests that use fake command runners and simulated device lists, plus a GUI smoke test under a virtual display. It has **not** been tried on a real USB stick, a real Windows PC or a real Microsoft ISO. See [Verified vs NOT verified](#verified-vs-not-verified). Writing a USB erases it: use the dry run first.

## Features

- Graphical wizard (Tkinter, English/Spanish) with six pages: Welcome, PC check, ISO, USB, Create, Done. Command line for every step.
- Opens Microsoft's official download page (microsoft.com only); you download the ISO yourself.
- SHA-256 check against the hash you paste from Microsoft's "Verify your download" section.
- PC readiness report for Windows 11: TPM 2.0, Secure Boot, UEFI, RAM, storage, 64-bit, CPU hint.
- Splits an `install.wim` larger than 4 GiB so it fits on a FAT32 stick that boots on any UEFI PC.
- Safe USB selection and typed-id confirmation; dry run / simulation by default.
- Standard library only. No network calls of its own.

## How it works

1. **Get the ISO** from Microsoft (`open-download` or the ISO page of the GUI).
2. **Verify it** by pasting Microsoft's SHA-256.
3. **Check the PC** you will install on (`readiness`).
4. **Pick the USB** from the safe list and type its exact id.
5. **Create**: partition GPT, format FAT32, copy the ISO contents, split `install.wim` if needed. Details: [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

## Screenshots

These are real renderings of the actual GUI (label: **screenshot**) taken under a virtual display by `tools/screenshot.py`. They use **simulated data** (made-up PC facts, ISO and USB drives); nothing was read from a real PC or ISO. No human has reviewed them visually yet.

| | |
|---|---|
| ![screenshot: Welcome](docs/screenshots/page-1-welcome.png) <br> screenshot: 1 Welcome | ![screenshot: PC check](docs/screenshots/page-2-readiness.png) <br> screenshot: 2 PC check |
| ![screenshot: ISO](docs/screenshots/page-3-iso.png) <br> screenshot: 3 ISO and hash | ![screenshot: USB](docs/screenshots/page-4-usb.png) <br> screenshot: 4 USB |
| ![screenshot: Create](docs/screenshots/page-5-write.png) <br> screenshot: 5 Create | ![screenshot: Done](docs/screenshots/page-6-done.png) <br> screenshot: 6 Done |

All six pages have a screenshot, so no mockups are shipped. `tools/make_mockups.py` can generate a labelled placeholder SVG ("mockup / illustration, not a screenshot") into `docs/mockups/` for any page that lacks a screenshot.

## Install

Python 3.8 or newer. No third-party packages. The GUI needs Tkinter and a display; the CLI does not.

```
pip install .
python -m windows_usb_forge          # opens the GUI (same as: windows-usb-forge gui)
```

You can also run from a checkout without installing: `PYTHONPATH=src python -m windows_usb_forge`.

Writing a drive needs **administrator rights (Windows) or root (Linux)**. The tool never elevates itself: start it from an elevated terminal / with `sudo` (on Linux, `sudo` may drop your display variables; the CLI does not need them). The GUI starts in simulation mode.

## Command line

Every command accepts `--lang en|es`.

```
windows-usb-forge version
windows-usb-forge open-download --windows 11 [--open]     # prints (or opens) Microsoft's page
windows-usb-forge verify Win11.iso --sha256 <hash from Microsoft>
windows-usb-forge inspect Win11.iso [--wim PATH] [--json]
windows-usb-forge readiness [--json]                      # run it ON the target PC
windows-usb-forge list-devices --iso Win11.iso [--all] [--json]
windows-usb-forge write Win11.iso /dev/sdb --sha256 <hash>          # dry run: prints the plan only
windows-usb-forge write Win11.iso /dev/sdb --sha256 <hash> --write  # asks you to type /dev/sdb
windows-usb-forge write Win11.iso PhysicalDrive2 --sha256 <hash>    # Windows device id
windows-usb-forge gui
```

`write` needs `--sha256` or the explicit `--i-know-unverified`; a supplied hash that does not match always stops the write. Other `write` options: `--force-split`, `--use-7z` (Linux: extract instead of mounting), `--workdir`, `--allow-fixed-disk` (also on `list-devices`).

Exit codes: 0 ok · 1 error · 2 usage · 3 hash mismatch · 4 not compared · 5 needs admin/root · 6 confirmation failed · 7 missing tool · 8 device refused · 9 PC not ready (`readiness`).

`WINDOWS_USB_FORGE_SIMULATE=1` forces simulation: commands are recorded, never run.

## Safety model

- **Typed device id.** Before anything is erased you type the exact id (`/dev/sdb` or `PhysicalDrive2`). No default, no "yes to all". A confirmation is for that one device.
- **Never the system disk.** Anything mounting `/`, `/boot`, `/home`, swap or the live medium, or stacked on them (LUKS/LVM); on Windows the boot/system disk and the disk holding the system drive. These are never offered.
- **Internal disks and too-small drives are refused** (minimum 8 GB, or ISO size plus 512 MiB). Only the CLI's `--allow-fixed-disk` overrides the internal-disk rule; the GUI never does.
- **Simulation first.** `write` is a dry run unless you add `--write`. The GUI starts with Simulation ON; in that mode no subprocess is started and no device is opened. A real run needs all of: simulation off, no `WINDOWS_USB_FORGE_SIMULATE`, typed confirmation, required tools, admin/root.
- **Hash check against Microsoft's hash.** You paste the value from Microsoft's page; the tool never invents or downloads hashes. Without one, you must opt in explicitly.
- **No telemetry, no network of its own.** The only external action is opening Microsoft's page in your browser when you ask, and only `https://*.microsoft.com` is allowed.
- **No ISO bundled, no activation, no keys.**

Report security problems as described in [SECURITY.md](SECURITY.md).

## PC readiness and its limits

`readiness` evaluates the **PC that is running the tool**, so run it on the PC you plan to install on (not on the one you are using to make the stick, unless it is the same). Each item is pass / warn / fail with a plain-language fix. It reports only what it could read; unknown values are warnings, not guesses.

Limits: Microsoft's full list of supported CPUs **cannot be fully checked**. The CPU line is a hint (core count, clock, Intel generation, Ryzen series) and may be wrong for newer or unusual models. RAM is compared with what the OS reports (about 3.6 GiB counts as 4 GB). A good report does not guarantee Windows 11 will install. Readiness collection is untested on a real Windows PC.

## install.wim larger than 4 GiB (FAT32)

FAT32 boots on any UEFI PC but cannot hold a file of 4 GiB or more. If `sources/install.wim` is larger (or its size is unknown), the tool splits it into `install.swm` parts of 3800 MiB:

- **Linux:** `wimlib-imagex split` (package `wimtools` on Debian/Ubuntu, `wimlib-utils` on Fedora, `wimlib` on Arch). Other tools used by `write`: `parted`, `wipefs`, `mkfs.vfat` (dosfstools), `mount`/`umount`, `rsync`, optionally `7z` (`--use-7z`, and for `inspect`).
- **Windows:** `dism /Split-Image` (ships with Windows) plus PowerShell (`Mount-DiskImage`, `robocopy`).

Missing prerequisites are reported with install hints before anything is changed. `install.esd` over the limit cannot be split and is refused. An NTFS + UEFI:NTFS layout would avoid splitting but is not implemented.

## No TPM / Secure Boot bypass in v0.1

The tool only **reports** readiness. It does not patch `boot.wim`, edit the registry, or bypass the TPM, Secure Boot or CPU requirements. That is out of scope for v0.1. Roadmap: a documented, opt-in option with explicit warnings, only if and when the owner decides so.

## Verified vs NOT verified

**Verified** (recorded test runs): the unit test suite, which runs in simulation with fake command runners and simulated device lists, and a GUI smoke test (walks every wizard page) under `xvfb-run`.

**NOT verified:**

- a write to a real USB drive
- a real Windows PC (readiness collection, Windows write path)
- a real Microsoft ISO
- real DISM, wimlib or 7z runs
- an actual boot from the created stick
- Python 3.8 (tests were run on a newer Python)
- human visual review of the GUI
- CI (the workflow template has not been run on GitHub)

## Prior art / why this exists

Checked 30 Dec 2026. Others are good at what they do; this project aims at a gap, not at replacing them.

- **Rufus** (GPL, Windows only) is excellent on Windows. It writes Windows USBs, can download official ISOs through its Fido script, and has an "Extended Windows 11 installation" option that bypasses some requirements. It does not run on Linux.
- **Ventoy** keeps many ISOs on one stick and boots them.
- **Microsoft Media Creation Tool** is first-party, Windows only, and has no bypass.
- **balenaEtcher** works poorly for Windows images.

Windows USB Forge is MIT-licensed and cross-platform (Linux included, with the >4 GiB `install.wim` handling), checks the ISO against the hash Microsoft shows, and reports readiness of the target PC.

## Roadmap

- Opt-in, documented TPM / Secure Boot bypass (only on owner decision).
- NTFS + UEFI:NTFS mode (no WIM split).
- Windows Server images.
- ChromeOS Flex Maker.
- Linux Distro Burner.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Run the tests with `PYTHONPATH=src python -m unittest discover -s tests -t . -v` (add `xvfb-run -a` on a headless Linux to run the GUI tests). Changes: [CHANGELOG.md](CHANGELOG.md). Packaging: [docs/PACKAGING.md](docs/PACKAGING.md).

CI: a workflow template is in `ci/github-workflows/tests.yml`; copy it to `.github/workflows/tests.yml` to enable it (this repository's tooling cannot write to `.github`).

## Support the project

Free and MIT. If it helps you, you can support it. Links are not set up yet:

- GitHub Sponsors: TODO
- Ko-fi: TODO
- PayPal: TODO

(`ci/FUNDING.yml.example` is a template; copy it to `.github/FUNDING.yml` once there are real handles.)

## License

MIT. Copyright © 2026 Anthony Atencio / ElementX Corporation. See [LICENSE](LICENSE).
