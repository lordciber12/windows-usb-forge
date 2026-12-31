# Packaging

## pip (supported)

```
pip install .
python -m pip wheel . --no-deps -w dist     # builds a wheel
```

Needs `setuptools>=61` (pulled in automatically by pip's build isolation, which needs network access). The package has no runtime dependencies. The GUI needs Tkinter, which is part of most Python installers but a separate package on some Linux distributions (for example `python3-tk` on Debian/Ubuntu).

## Release zip and checksums

```
python tools/build_release.py            # dist/windows-usb-forge-<version>.zip + dist/SHA256SUMS
python tools/build_release.py --wheel    # also builds the wheel and lists it in SHA256SUMS
```

`dist/` is git-ignored. The zip is a source archive (sorted entries, fixed timestamps). Nothing is uploaded or published; creating a GitHub release is a manual decision. Check a download with `sha256sum -c SHA256SUMS` (Linux) or `Get-FileHash -Algorithm SHA256 <file>` (Windows PowerShell).

Checksums next to the files they protect only detect corruption, not a compromised download location. Signing is not set up.

## Optional: single executable with PyInstaller (recipe only)

**Not built or tested by this project.** A standalone Windows `.exe` may help people without Python. Rough recipe, run on the target OS (PyInstaller does not cross-compile):

```
pip install pyinstaller
pip install .
pyinstaller --onefile --windowed --name windows-usb-forge --icon assets/logo.png src/windows_usb_forge/__main__.py
```

Notes: the `.ico` format is preferred for `--icon` on Windows (convert `assets/logo.png` first); `--windowed` hides the console, so drop it if you want CLI output. The program needs administrator rights to write a drive: it never elevates itself, so start the executable from an elevated prompt. Unsigned executables commonly trigger SmartScreen and antivirus warnings. If you publish one, publish its SHA-256 too.
