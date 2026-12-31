# Windows USB Forge

Free, open-source (MIT) tool for Windows and Linux that makes a bootable **Windows 10/11 installer USB from an official Microsoft ISO**, and tells you **before you install** whether the target PC is ready for Windows 11.

No telemetry, no accounts, no credentials, no payments. No Windows ISO or key is bundled; there is no activation tooling.

> **Status: v0.1 step 2B-2 – engine, CLI and a GUI with all pages: Welcome, PC check, ISO, USB, Create and Done.** Open it with `python -m windows_usb_forge` (needs tkinter and a display) or `windows-usb-forge gui`; the GUI starts in simulation mode. Everything is unit-tested with fake command runners and simulated device lists. **Not yet verified:** a real USB write from the GUI (the Create page is only tested with a simulated plan and a fake executor), a real Windows ISO, readiness collection on a real Windows PC, a real DISM / wimlib split, or an actual boot. The screenshots in `docs/screenshots/` are rendered with simulated data (`tools/screenshot.py`), not from a real PC or ISO. Treat it as pre-release. Writing a USB erases it: use the dry run first.

## What it does

1. **Official ISO only.** `open-download` prints (or, with `--open`, opens) Microsoft's page: <https://www.microsoft.com/software-download/windows11> or `/windows10`. You choose edition and language and download the ISO. Microsoft's direct links are generated per session and expire, so the tool does not scrape or emulate them. Only `microsoft.com` addresses are ever opened.
2. **Hash check.** You paste the SHA-256 from the page's "Verify your download" section; `verify` compares it with the file (case, spaces and colons are ignored). The tool never invents or fetches hashes. States: matches / MISMATCH / not compared.
3. **PC readiness report** (`readiness`, run it on the target PC; `--json` available, English and Spanish): TPM 2.0, Secure Boot, UEFI, RAM ≥ 4 GB, storage ≥ 64 GB, 64-bit, CPU hint, each pass/warn/fail with a plain-language fix. It reports only what it could read. Microsoft's full list of supported CPUs is **not** checked (the CPU line is a hint), and a good report is not a guarantee that Windows 11 installs.
4. **install.wim handling.** FAT32 is used because it boots on any UEFI PC, but files must be under 4 GiB. If `install.wim` is larger (or its size is unknown), it is split into `install.swm` parts of 3800 MiB with `wimlib-imagex split` (Linux) or `dism /Split-Image` (Windows). The tool reports missing prerequisites (for example `wimlib-imagex`) with install hints. (An NTFS + UEFI:NTFS layout is an alternative; it is not implemented.)
5. **Safe write.** The system/boot disk is never offered (anything mounting `/`, `/boot`, `/home`, swap, the live medium, LUKS/LVM stacks on it; on Windows IsBoot/IsSystem or the disk holding the system drive). Internal disks are refused unless you pass `--allow-fixed-disk`. You must type the exact device id (`/dev/sdb` or `PhysicalDrive2`); there is no default and no "yes to all". The tool never elevates itself; if root/administrator rights are missing it says so.

## Install and use

Python ≥ 3.8, standard library only.

```
pip install .            # or run from a checkout: PYTHONPATH=src python -m windows_usb_forge
windows-usb-forge open-download --windows 11
windows-usb-forge verify Win11.iso --sha256 <hash from Microsoft>
windows-usb-forge inspect Win11.iso
windows-usb-forge readiness            # on the target PC
windows-usb-forge list-devices --iso Win11.iso
windows-usb-forge write Win11.iso /dev/sdb --sha256 <hash>          # dry run: prints the plan
windows-usb-forge write Win11.iso /dev/sdb --sha256 <hash> --write  # asks you to type /dev/sdb
```

`write` needs `--sha256` or the explicit `--i-know-unverified`. A hash that is supplied and does not match always stops the write.
Set `WINDOWS_USB_FORGE_SIMULATE=1` to force simulation (commands are recorded, never run).

Exit codes: 0 ok · 1 error · 2 usage · 3 hash mismatch · 4 not compared · 5 needs admin/root · 6 confirmation failed · 7 missing tool · 8 device refused · 9 PC not ready (readiness).

Linux tools used by `write`: `parted`, `wipefs`, `mkfs.vfat` (dosfstools), `mount`/`umount`, `rsync`, `wimlib-imagex` (package `wimtools`), optionally `7z`.

## Honest limits

- **ISO inspection:** Windows ISOs are UDF images; there is no full pure-Python UDF reader here. The tool detects ISO9660/UDF itself and lists files by running `7z` (preferred) or `bsdtar` (best effort; libarchive does not read UDF). Without either, `inspect` says "undetermined" instead of guessing. Editions are listed only with `--wim PATH` (via `wimlib-imagex info` or `dism`).
- Linux mounts the ISO with `-t udf` explicitly (the default ISO9660 view of a Windows ISO is a stub); `--use-7z` extracts instead.
- RAM is compared against what the OS reports (≈3.6 GiB counts as a 4 GB machine).

## No bypass in v0.1

The tool **only reports** readiness. It does not patch `boot.wim`, edit the registry or bypass the TPM / Secure Boot / CPU requirements, and that is out of scope for now. Roadmap: a documented, opt-in option with explicit warnings, only after an owner decision.

## How it compares (checked 30 Dec 2026)

- **Rufus** (GPL, Windows only): creates Windows USBs, downloads official ISOs through the Fido script, and offers an "Extended Windows 11 installation (no TPM / no Secure Boot)" option that modifies `boot.wim`. It does not tell you whether the machine you will install on is Windows 11 ready, and its checksum feature is not tied to Microsoft's published hash.
- **Ventoy**: keeps many ISOs on one stick.
- **Microsoft Media Creation Tool**: first-party, Windows only, no bypass.
- **balenaEtcher**: weak for Windows images.

Windows USB Forge aims at the gap: cross-platform (including Linux and the >4 GiB `install.wim` vs FAT32 problem), a hash check against the value Microsoft shows, a readiness report for the target PC, automatic WIM splitting, and a safe, confirmed USB write.

## Development

```
PYTHONPATH=src python -m unittest discover -s tests -t . -v
```

A CI template is in `ci/github-workflows/tests.yml` (Ubuntu + Windows, Python 3.8 and 3.12); copy it to `.github/workflows/` to enable it.

Copyright © 2026 Anthony Atencio / ElementX Corporation. MIT License.
