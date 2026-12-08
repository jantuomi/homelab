"""Check the dedicated route and fetch a TLS-validated forwarding canary."""
import re
import subprocess
import sys
import urllib.request

address, gateway = sys.argv[1:]
route = subprocess.check_output(['/sbin/route', '-n', 'get', address], text=True, timeout=2)
fields = dict(re.findall(r'^\s*(destination|gateway):\s+(\S+)', route, re.M))
if fields != {'destination': address, 'gateway': gateway}:
    sys.exit(1)
url = f'https://{address}/cdn-cgi/trace'
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with opener.open(url, timeout=4) as response:
    lines = response.read(4096).splitlines()
    if response.geturl() != url or f'h={address}'.encode() not in lines or not any(
        re.fullmatch(rb'colo=[A-Z]{3}', line) for line in lines
    ):
        sys.exit(1)
print('OK')
