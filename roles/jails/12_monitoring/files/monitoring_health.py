#!/usr/local/bin/python3
"""Private monitoring canaries and cached public health status."""
import argparse
import http.server
import json
import logging
from logging.handlers import RotatingFileHandler
import threading
import time
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def get(url):
    with OPENER.open(url, timeout=4) as response:
        if response.status != 200:
            raise ValueError("unexpected status")
        return response.read(1024 * 1024)


def metric_fresh(base):
    selector = 'up{job="monitoring_health",instance="monitoring"}'
    query = f'timestamp({selector}) and on(instance,job) ({selector} == 1)'
    result = json.loads(get(base + '/api/v1/query?' + urllib.parse.urlencode({'query': query})))
    samples = result['data']['result']
    return result['status'] == 'success' and any(
        0 <= time.time() - float(sample['value'][1]) < 120 for sample in samples
    )


def log_fresh(base):
    query = '_time:5m {service="monitoring-canary"}'
    url = base + '/select/logsql/query?' + urllib.parse.urlencode({'query': query, 'limit': 20})
    for line in get(url).splitlines():
        event = json.loads(line)
        if 0 <= time.time() - float(event['emitted_at']) < 240:
            return float(event['emitted_at'])
    return 0


class State:
    def __init__(self, checks):
        self.checks = checks
        self.results = {}
        self.lock = threading.Lock()

    def update(self, name, result):
        event_time = float(result) if name == 'log_pipeline' else 0
        with self.lock:
            old_event_time = self.results.get(name, (False, 0, 0, 0))[3]
            self.results[name] = (bool(result), time.time(), time.monotonic(), max(event_time, old_event_time))

    def snapshot(self):
        with self.lock:
            return {name: self.results.get(name, (False, 0, 0, 0)) for name in self.checks}


def run_check(state, name, task):
    while True:
        try:
            result = task()
        except (OSError, ValueError, KeyError, TypeError):
            result = False
        state.update(name, result)
        time.sleep(30)


def emit_canary(logger):
    while True:
        logger.info(json.dumps({'emitted_at': time.time(), 'log': 'monitoring pipeline canary'}))
        time.sleep(60)


def handler(state, private):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            results = state.snapshot()
            if self.path == '/healthz' and not private:
                now = time.monotonic()
                healthy = all(ok and now - finished < 120 for ok, _, finished, _ in results.values())
                status, body = (200, 'ok\n') if healthy else (503, 'unavailable\n')
            elif self.path == '/metrics' and private:
                lines = []
                for name, (ok, finished, _, event_time) in results.items():
                    label = '{check=' + json.dumps(name) + '}'
                    lines += [f'jail_health_check_success{label} {int(ok)}',
                              f'jail_health_check_last_completed_timestamp_seconds{label} {finished}']
                    if name == 'log_pipeline':
                        lines.append(f'jail_health_signal_last_success_timestamp_seconds{label} {event_time}')
                status, body = 200, '\n'.join(lines) + '\n'
            else:
                status, body = 404, 'not found\n'
            data = body.encode()
            self.send_response(status)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('config')
    args = parser.parse_args()
    with open(args.config, encoding='utf-8') as config_file:
        config = json.load(config_file)
    checks = {name: (lambda url=url: get(url) is not None) for name, url in config['endpoints'].items()}
    checks['metric_pipeline'] = lambda: metric_fresh(config['victoria_metrics'])
    checks['log_pipeline'] = lambda: log_fresh(config['victoria_logs'])
    for canary in config['canaries']:
        checks[canary['id']] = lambda canary=canary: canary['marker'].encode() in get(canary['url'])
    state = State(checks)
    logger = logging.getLogger('monitoring-canary')
    logger.setLevel(logging.INFO)
    # A separate Fluent Bit tag and tail DB track this file and its rotations.
    log_handler = RotatingFileHandler(config['canary_path'], maxBytes=65536, backupCount=2)
    logger.addHandler(log_handler)
    public = http.server.ThreadingHTTPServer((config['bind'], 9810), handler(state, private=False))
    private = http.server.ThreadingHTTPServer(('127.0.0.1', 9811), handler(state, private=True))
    threading.Thread(target=private.serve_forever, daemon=True).start()
    threading.Thread(target=emit_canary, args=(logger,), daemon=True).start()
    for name, task in checks.items():
        threading.Thread(target=run_check, args=(state, name, task), daemon=True).start()
    public.serve_forever()


if __name__ == '__main__':
    main()
