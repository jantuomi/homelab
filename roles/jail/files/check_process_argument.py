#!/usr/local/bin/python3
"""Liveness fallback for services without HTTP health endpoints."""
import subprocess
import sys

processes = subprocess.check_output(['/bin/ps', '-axww', '-o', 'command='], text=True, timeout=3)
# Exclude the reporter/check command itself by matching the executable as well.
if not any(len(args := line.split()) > 1 and args[0].startswith(sys.argv[1])
           and sys.argv[2] in args[1:] for line in processes.splitlines()):
    sys.exit(1)
print('OK')
