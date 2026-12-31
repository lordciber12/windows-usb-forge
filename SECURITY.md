# Security policy

## Reporting a vulnerability

Please do **not** open a public issue for a security problem. Use GitHub's private vulnerability reporting on this repository (Security tab, "Report a vulnerability") if it is enabled. If it is not, open a public issue that only asks for a private contact, with no details, and the maintainer will respond there. (TODO: the maintainer should enable private reporting or add a contact address.)

This is a volunteer project with no guaranteed response time.

## Scope

The most serious issues would be anything that could erase a disk the user did not choose: wrong device classification (system disk offered), a confirmation that can be bypassed, a plan that touches another device, or a way to make the tool open a non-Microsoft URL.

## Design points relevant to security

- The tool erases a drive only after the exact device id is typed; there is no "yes to all".
- The system/boot disk is never offered. Internal disks are refused by default.
- Simulation is the default; a real write needs admin/root, which the tool never obtains by itself.
- No telemetry; the tool makes no network requests of its own. It only opens Microsoft's page in a browser on request, restricted to `https://*.microsoft.com`.
- Hashes are never fetched or invented: the user supplies Microsoft's value.
- Subprocesses are started with argument lists, not through a shell (PowerShell commands are quoted).
- No Windows ISO, key or activation tool is distributed.

## Known limits

The write path has **not** been exercised on real hardware (see README, "Verified vs NOT verified"). Treat v0.1.0 as pre-release, and check the dry-run plan before using `--write`.
