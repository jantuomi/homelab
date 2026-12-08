"""Read-only local RPC and Mullvad egress checks."""
import base64
import http.client
import json
import re
import sys
import urllib.request


def rpc(port, path, payload, headers):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
    try:
        conn.request('POST', path, json.dumps(payload), headers)
        response = conn.getresponse()
        return response.status, response.headers, response.read(131072)
    finally:
        conn.close()


def transmission():
    headers = {'Content-Type': 'application/json'}
    request = {'method': 'session-get'}
    for _ in range(2):
        code, response_headers, body = rpc(9091, '/transmission/rpc', request, headers)
        if code == 200:
            result = json.loads(body)
            return result.get('result') == 'success' and bool(result['arguments'].get('version'))
        if code != 409 or not response_headers.get('X-Transmission-Session-Id'):
            return False
        headers['X-Transmission-Session-Id'] = response_headers['X-Transmission-Session-Id']
    return False


def nzbget():
    with open('/usr/local/etc/jail-health/nzbget-password', encoding='utf-8') as secret:
        password = secret.read().rstrip('\n')
    auth = base64.b64encode(f'nzbget:{password}'.encode()).decode()
    code, _, body = rpc(6789, '/jsonrpc', {'method': 'version', 'params': [], 'id': 1},
                        {'Content-Type': 'application/json', 'Authorization': 'Basic ' + auth})
    if code != 200:
        return False
    result = json.loads(body)
    return result.get('id') == 1 and not result.get('error') and bool(re.match(r'^\d+\.', result.get('result', '')))


def mullvad():
    # Check the observed exit, not simply whether a public HTTPS site responds.
    url = 'https://am.i.mullvad.net/json'
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=4) as response:
        return response.geturl() == url and json.loads(response.read(32768)).get('mullvad_exit_ip') is True


if not {'transmission': transmission, 'nzbget': nzbget, 'mullvad': mullvad}[sys.argv[1]]():
    sys.exit(1)
print('OK')
