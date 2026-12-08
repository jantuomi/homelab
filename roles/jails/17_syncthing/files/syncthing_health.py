#!/usr/local/bin/python3
"""Check the Syncthing GUI on its configured address, without authentication."""
import json
import sys
import urllib.request

url = f'http://{sys.argv[1]}:8384/rest/noauth/health'
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with opener.open(url, timeout=4) as response:
    if response.geturl() != url or response.status != 200 or json.loads(response.read(4096)).get('status') != 'OK':
        sys.exit(1)
print('OK')
