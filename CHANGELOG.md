# Changelog

## 0.1.0 - unreleased (step 1: engine, no GUI)

- ISO inspection (`isoinfo`): pure-Python ISO9660/UDF detection plus file listing through `7z` or `bsdtar`.
- SHA-256 check against the hash the user copies from Microsoft's page (`verify`).
- Windows 11 readiness report on the target PC, EN + ES (`readiness`, `collectors`).
- Safe USB target discovery for Linux (`lsblk`) and Windows (`Get-Disk`) (`devices`).
- Command plan, simulation-first runner and typed device confirmation (`plan`, `runner`, `confirm`).
- CLI: `readiness`, `inspect`, `verify`, `list-devices`, `write`, `open-download`, `version`.
- CI workflow template in `ci/github-workflows/tests.yml` (copy to `.github/workflows/` yourself).
- Not verified yet on real hardware: see README "Status".
