#!/usr/local/bin/python3
"""Serve cached, deadline-bound jail-local command check results."""
import http.server
import json
import os
import subprocess
import sys
import threading
import time


def main():
    with open(sys.argv[1], encoding='utf-8') as source:
        config = json.load(source)
    checks = config['checks']
    if not checks or len({c['id'] for c in checks}) != len(checks):
        raise ValueError('expected unique check IDs')
    state = {c['id']: (False, 0, 0) for c in checks}
    lock = threading.Lock()

    def run(check):
        while True:
            ok = False
            try:
                env = {**os.environ, **check.get('env', {})}
                for name, path in check.get('env_files', {}).items():
                    with open(path, encoding='utf-8') as secret:
                        env[name] = secret.read().rstrip('\n')
                result = subprocess.run(check['argv'], env=env, timeout=8, capture_output=True)
                ok = result.returncode == 0 and result.stdout.strip() == check['expect'].encode()
            except (OSError, subprocess.TimeoutExpired):
                pass
            with lock:
                state[check['id']] = (ok, time.time(), time.monotonic())
            time.sleep(30)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            with lock:
                snapshot = state.copy()
            code, body = 404, 'not found\n'
            if self.path == '/metrics':
                lines = []
                for name, (ok, done, _) in snapshot.items():
                    label = '{check=' + json.dumps(name) + '}'
                    lines.extend((f'jail_health_check_success{label} {int(ok)}',
                                  f'jail_health_check_last_completed_timestamp_seconds{label} {done}'))
                code, body = 200, '\n'.join(lines) + '\n'
            elif self.path == '/healthz':
                now = time.monotonic()
                code, body = ((200, 'ok\n') if all(ok and now - mono < 120 for ok, _, mono in snapshot.values())
                              else (503, 'unavailable\n'))
            data = body.encode()
            self.send_response(code)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args):
            pass

    server = http.server.ThreadingHTTPServer((config['bind'], config.get('port', 9810)), Handler)
    for check in checks:
        threading.Thread(target=run, args=(check,), daemon=True).start()
    server.serve_forever()


if __name__ == '__main__':
    main()
