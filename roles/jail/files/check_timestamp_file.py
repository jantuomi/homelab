#!/usr/local/bin/python3
"""Return OK only for an atomic success marker within the specified age."""
import sys
import time

with open(sys.argv[1], encoding='ascii') as marker:
    stamp = int(marker.read(32))
if not -5 <= time.time() - stamp <= int(sys.argv[2]):
    sys.exit(1)
print('OK')
