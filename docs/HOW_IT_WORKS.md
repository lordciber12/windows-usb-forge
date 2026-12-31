# How it works

Standard library only. Everything below describes what the code does today (v0.1.0); see the README for what has and has not been verified on real hardware.

## Modules (`src/windows_usb_forge/`)

| Module | Role |
|---|---|
| `sources.py` | The two official Microsoft download URLs and an allow-list (https, `microsoft.com` hosts only). |
| `verify.py` | Streams the ISO through SHA-256 and compares it with the hash the user pastes (case, spaces and colons ignored). States: match, mismatch, not compared. |
| `isoinfo.py` | Detects ISO9660/UDF, lists files via `7z` (preferred) or `bsdtar`, finds `sources/install.wim` or `.esd` and its size; editions via `--wim` (`wimlib-imagex info` or `dism`). Says "undetermined" if no lister is available. |
| `collectors.py`, `readiness.py` | Read facts about the PC running the tool (Linux: `/proc`, `/sys` and `lsblk`; Windows: one read-only PowerShell query), then evaluate them purely into pass/warn/fail items. |
| `devices.py` | Lists disks (`lsblk` JSON on Linux, `Get-Disk` on Windows) and classifies each one (system disk, too small, internal, no media). |
| `plan.py` | Builds the ordered list of commands (pure, nothing runs). |
| `confirm.py` | Typed confirmation: the user must type the exact device id. |
| `runner.py` | Executes a plan. Simulation is the default; see below. |
| `wizard.py`, `gui/` | The wizard state machine and the Tkinter pages. Logic sits in tkinter-free controllers (`gui/ctl_*.py`) so tests can use fakes. |
| `cli.py`, `cli_write.py` | Argparse CLI. |
| `lang_*.py`, `i18n.py` | English and Spanish strings (a test checks both languages have the same keys). |

## The write pipeline

1. **Hash.** `write` hashes the ISO and stops (exit 3) on a mismatch. Without `--sha256` it refuses unless `--i-know-unverified` is given.
2. **Inspect.** A non-Windows ISO is refused. If the content cannot be listed, the tool warns and continues.
3. **Select.** The device must exist in the list and pass `devices.classify`. Otherwise exit 8.
4. **Plan.** `plan.build_plan` produces the steps and prints them. Without `--write` the command ends here (dry run).
5. **Preconditions.** For a real run: required tools present (exit 7), admin/root (exit 5).
6. **Confirm.** The user types the exact device id (exit 6 if wrong).
7. **Run.** Steps run one by one; after a failure the remaining non-cleanup steps are skipped, cleanup steps (unmount, remove work folders) still run.

### Linux plan

Unmount partitions of the target; `wipefs --all`; GPT with one FAT32 partition (`parted`); `partprobe`; `mkfs.vfat -F 32 -n WINUSB`; create work folders; mount the ISO read-only as UDF and copy with `rsync` (or `7z x` with `--use-7z`), excluding `install.wim` when splitting; `wimlib-imagex split` into 3800 MiB `install.swm` parts; `sync`; unmount and remove work folders.

### Windows plan

Two PowerShell steps: `Clear-Disk`, `Initialize-Disk` (GPT), `New-Partition`, `Format-Volume` (FAT32, label `WINUSB`); then `Mount-DiskImage`, `robocopy` (excluding `install.wim` when splitting), `dism /Split-Image` into 3800 MiB parts, `Dismount-DiskImage`.

## Why FAT32 and the split

A FAT32 stick boots on any UEFI PC (including with Secure Boot), but a file must be under 4 GiB. Recent `install.wim` files are often larger, so the tool splits them into `install.swm` parts, which Windows Setup reads natively. If the size is unknown it splits to be safe. `install.esd` cannot be split, so an oversized one is refused. NTFS + UEFI:NTFS would avoid the split but is not implemented.

## Simulation

`Runner` is simulated unless it was created with `execute=True` **and** `WINDOWS_USB_FORGE_SIMULATE` is not set. A simulated run records each command and runs nothing. The GUI uses a Simulation switch that starts ON, and its Create page swaps the executor for one that raises if called while simulating.

## Readiness items

TPM 2.0, Secure Boot, UEFI, RAM (reported value at least about 3.6 GiB), storage (largest internal disk, at least 64 GB), 64-bit, CPU hint (at least 2 cores and 1 GHz, plus an Intel generation / Ryzen series heuristic). The CPU line cannot replace Microsoft's supported-CPU list.

## Exit codes

0 ok · 1 error · 2 usage · 3 hash mismatch · 4 not compared · 5 needs admin/root · 6 confirmation failed · 7 missing tool · 8 device refused · 9 PC not ready.
