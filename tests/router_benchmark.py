"""Compare two explicit LAN measurements. With no arguments, test only loopback."""
import argparse
import http.client
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time


NETWORKS = tuple(ipaddress.IPv4Network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))
METRICS = ('ping_loss_pct', 'ping_p50_ms', 'ping_p95_ms', 'ping_jitter_ms',
           'http_failure_pct', 'http_p50_ms', 'http_p95_ms',
           'tcp_to_peer_mbps', 'tcp_from_peer_mbps')


def local_address(value):
    try:
        addr = ipaddress.IPv4Address(value)
        if any(addr in net for net in NETWORKS) and addr.packed[-1] not in (0, 255):
            return str(addr)
    except ValueError:
        pass
    raise argparse.ArgumentTypeError('expected a single private LAN IPv4 host (.1 to .254)')


def quantiles(samples):
    if not samples:
        return None, None
    return statistics.median(samples), sorted(samples)[math.ceil(.95 * len(samples)) - 1]


def parse_ping(text, count):
    summary = re.search(r'(\d+) packets transmitted,\s*(\d+) (?:packets )?received', text)
    if not summary or int(summary[1]) != count:
        raise ValueError('missing ping summary')
    replies = {}
    for seq, ms in re.findall(r'icmp_seq[= ](\d+)[^\n]*?time=\s*([0-9.]+)\s*ms', text):
        replies.setdefault(int(seq), float(ms))
    if len(replies) != int(summary[2]) or len(replies) > count:
        raise ValueError('unsupported ping format')
    changes = [abs(ms - replies[i-1]) for i, ms in replies.items() if i-1 in replies]
    p50, p95 = quantiles(list(replies.values()))
    return dict(ping_loss_pct=100*(count-len(replies))/count, ping_p50_ms=p50,
                ping_p95_ms=p95, ping_jitter_ms=statistics.mean(changes) if changes else None)


def ping(host, count):
    # Darwin's -W uses milliseconds, Linux iputils uses seconds. No DNS lookup.
    delay = '1000' if sys.platform == 'darwin' else '1'
    proc = subprocess.run(['ping', '-n', '-c', str(count), '-i', '0.5', '-W', delay, host],
                          capture_output=True, timeout=count+5, env={**os.environ, 'LC_ALL': 'C'})
    return parse_ping(proc.stdout.decode('ascii', 'replace'), count)


def headers(host, port, tls, count):
    samples, codes = [], {}
    client = http.client.HTTPSConnection if tls else http.client.HTTPConnection
    for i in range(count):
        if i:
            time.sleep(.5)
        connection = client(host, port, timeout=2)
        start = time.monotonic()
        try:
            # Direct unauthenticated request. Do not follow redirects, read
            # the body, retain headers, send cookies or use a system proxy.
            connection.request('GET', '/', headers={'Connection': 'close'})
            response = connection.getresponse()
            samples.append((time.monotonic() - start) * 1000)
            code = str(response.status)
            codes[code] = codes.get(code, 0) + 1
            response.close()
        except (OSError, http.client.HTTPException):
            pass
        finally:
            connection.close()
    p50, p95 = quantiles(samples)
    return dict(http_failure_pct=100*(count-len(samples))/count, http_p50_ms=p50,
                http_p95_ms=p95), codes


def throughput(output):
    # iperf3 JSON contains addresses. Only extract the aggregate receive rate.
    value = json.loads(output)['end']['sum_received']['bits_per_second']
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError('invalid throughput')
    return value / 1_000_000


def iperf(peer, reverse):
    command = ['iperf3', '-c', peer, '-J', '-t', '10', '-P', '1', '--connect-timeout', '3000']
    if reverse:
        command.append('-R')
    result = subprocess.run(command, capture_output=True, check=True, timeout=25)
    return throughput(result.stdout)


def measure(host, port, tls, count, peer):
    if peer == host:
        raise ValueError('use a separate controlled endpoint')
    values = ping(host, count)
    web, codes = headers(host, port, tls, count)
    values.update(web)
    values['tcp_to_peer_mbps'] = iperf(peer, False) if peer else None
    values['tcp_from_peer_mbps'] = iperf(peer, True) if peer else None
    return {'schema': 1, 'profile': {'samples': count, 'port': port, 'tls': tls,
                                    'iperf3': bool(peer)}, 'http_codes': codes,
            'metrics': {k: round(v, 4) if v is not None else None for k, v in values.items()}}


def compare(before, after):
    if before['schema'] != 1 or after['schema'] != 1 or before['profile'] != after['profile']:
        raise ValueError('incompatible profiles')
    rows = []
    for key in METRICS:
        a, b = before['metrics'][key], after['metrics'][key]
        for n in (a, b):
            if n is not None and (type(n) not in (float, int) or not math.isfinite(n) or n < 0):
                raise ValueError('invalid metric')
        delta = b-a if a is not None and b is not None else None
        fmt = lambda n: f'{n:.4f}' if n is not None else 'n/a'
        rows.append(f'{key:22} {fmt(a):>12} {fmt(b):>12} {fmt(delta):>12}')
    if before['http_codes'].keys() != after['http_codes'].keys():
        rows.append('WARNING: HTTP status set changed. Check comparability before interpreting latency.')
    return f'{"metric":22} {"before":>12} {"after":>12} {"after-before":>12}\n' + '\n'.join(rows)


def save(path, result):
    with path.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write('\n')


def self_test():
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread

    paths = []

    class Fixture(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            paths.append(self.path)
            self.send_response(302 if self.path == '/' else 500)
            self.send_header('Location', '/must-not-follow')
            self.send_header('Set-Cookie', 'fixture=secret')
            self.end_headers()

    synthetic = parse_ping('icmp_seq=1 time=2 ms\nicmp_seq=2 time=6 ms\n'
                           'icmp_seq=4 time=12 ms\n4 packets transmitted, 3 received', 4)
    assert synthetic == {'ping_loss_pct': 25, 'ping_p50_ms': 6, 'ping_p95_ms': 12, 'ping_jitter_ms': 4}
    assert parse_ping('2 packets transmitted, 0 packets received', 2)['ping_p95_ms'] is None
    assert throughput('{"end":{"sum_received":{"bits_per_second":123400000}}}') == 123.4
    for value in ('example.invalid', '192.0.2.1', '10.0.0.255', '10.0.0.0/24', 'user@10.0.0.1'):
        try:
            local_address(value)
        except argparse.ArgumentTypeError:
            continue
        raise AssertionError('unsafe input accepted')
    with HTTPServer(('127.0.0.1', 0), Fixture) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            result = measure('127.0.0.1', server.server_port, False, 3, None)
        finally:
            server.shutdown()
            thread.join()
    assert paths == ['/'] * 3
    assert result['http_codes'] == {'302': 3} and result['metrics']['ping_loss_pct'] == 0
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'sample.json'
        save(path, result)
        try:
            save(path, result)
        except FileExistsError:
            pass
        else:
            raise AssertionError('overwrote existing result')
        text = path.read_text()
        assert '127.0.0.1' not in text and 'secret' not in text
        after = json.loads(text)
        after['metrics']['ping_loss_pct'] = 25
        assert compare(result, after).splitlines()[1].endswith('25.0000')
        after['profile']['samples'] += 1
        try:
            compare(result, after)
        except ValueError:
            pass
        else:
            raise AssertionError('incompatible results accepted')
    print('PASS loopback HTTP and ping, synthetic loss, jitter, throughput, privacy and comparison')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cmds = cli.add_subparsers(dest='action')
    cmds.add_parser('self-test', help='synthetic and loopback tests only')
    run = cmds.add_parser('measure', help='measure one authorized private IPv4 host')
    run.add_argument('--router', type=local_address, required=True)
    run.add_argument('--samples', type=int, default=20)
    run.add_argument('--https', action='store_true')
    run.add_argument('--port', type=int)
    run.add_argument('--iperf-peer', type=local_address, help='optional controlled iperf3 server on port 5201')
    run.add_argument('--output', type=Path, required=True)
    diff = cmds.add_parser('compare', help='compare two local reports')
    diff.add_argument('before', type=Path)
    diff.add_argument('after', type=Path)
    args = cli.parse_args()
    try:
        if args.action == 'measure':
            port = args.port if args.port is not None else (443 if args.https else 80)
            if not 3 <= args.samples <= 60 or not 1 <= port <= 65535:
                cli.error('expected 3-60 samples and a valid TCP port')
            if args.output.exists() or args.output.is_symlink():
                cli.error('choose a new report file')
            if args.iperf_peer == args.router:
                cli.error('choose a separate controlled iperf3 endpoint')
            result = measure(args.router, port, args.https, args.samples, args.iperf_peer)
            save(args.output, result)
            print(json.dumps(result, allow_nan=False))
        elif args.action == 'compare':
            print(compare(json.loads(args.before.read_bytes()), json.loads(args.after.read_bytes())))
        else:
            self_test()
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError,
            AttributeError, OverflowError, RecursionError):
        cli.error('check report format and profile, file permissions, ping and optional iperf3 availability')


if __name__ == '__main__':
    main()
