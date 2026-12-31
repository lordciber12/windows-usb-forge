"""Tiny wrapper for READ-ONLY queries (collectors). Writing goes through runner.py."""
import subprocess
from collections import namedtuple

CommandResult = namedtuple("CommandResult", "returncode stdout stderr")


def run_readonly(argv, timeout=60):
    try:
        p = subprocess.run(list(argv), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, errors="replace", timeout=timeout)
        return CommandResult(p.returncode, p.stdout, p.stderr)
    except FileNotFoundError:
        return CommandResult(127, "", "command not found: %s" % argv[0])
    except (OSError, subprocess.SubprocessError) as exc:
        return CommandResult(126, "", str(exc))
