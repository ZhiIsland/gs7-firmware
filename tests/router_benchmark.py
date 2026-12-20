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


def plain_report(groups, count, codes):
    rounds = len(groups[0])
    rows = [f'局域网测试 · 每组 {rounds} 轮，每轮 {count} 次',
            '取各轮结果的中位数。' + ('左边为变更前，右边为变更后。' if len(groups) == 2 else '只有变更前的记录，尚未对比。')]
    if any(hits != codes[0] for hits in codes):
        rows.append('各轮后台响应情况不同，请核对返回内容类别和失败次数后再比较。')
    if any(int(code) >= 400 for hits in codes for code in hits):
        rows.append('后台返回过错误，响应时间也包含错误请求。')
    labels = ('网络丢包率', '通常的网络延迟', '较慢时的网络延迟', '网络延迟波动',
              '后台连接失败率', '通常的后台响应时间', '较慢时的后台响应时间',
              '发往测试机的速度', '从测试机接收的速度')
    for key, label in zip(METRICS, labels):
        speed = key.endswith('_mbps')
        if speed and not groups[0][0]['profile']['iperf3']:
            continue
        unit = ' Mbps' if speed else '%' if key.endswith('_pct') else ' 毫秒'
        cells = []
        for group in groups:
            values = [r['metrics'][key] for r in group]
            if None in values:
                cells.append('数据不足')
            else:
                cells.append(f'{statistics.median(values):.2f}{unit}')
        rows.append(label + '　' + ' → '.join(cells))
    if not groups[0][0]['profile']['iperf3']:
        rows.append('没有测量局域网传输速度。')
    rows.extend(['“较慢时”取每轮第 95 百分位。延迟、波动和失败率越低越好。',
                 '后台响应只计到收到响应头，不含网页加载。这些结果不能证明宽带提速。'])
    return '\n'.join(rows)


def series(paths, other=(), *, plain=False):
    """Compare distributions of per-round measurements, never pool percentiles."""
    if len(paths) < 3 or (other and len(other) != len(paths)):
        raise ValueError('need at least three rounds in each matched group')
    files = [*paths, *other]
    if len({(s.st_dev, s.st_ino) for s in map(Path.stat, files)}) != len(files):
        raise ValueError('a report was used twice')
    reports = [json.loads(path.read_bytes()) for path in files]
    profile = reports[0]['profile']
    count = profile['samples']
    if (type(count) is not int or not 3 <= count <= 60 or
            type(profile['port']) is not int or not 1 <= profile['port'] <= 65535 or
            type(profile['iperf3']) is not bool or type(profile['tls']) is not bool):
        raise ValueError('invalid sampling profile')
    codes = []
    for report in reports:
        compare(reports[0], report)
        hits = report['http_codes']
        if any(not re.fullmatch('[1-5][0-9]{2}', code) or type(n) is not int or n <= 0
               for code, n in hits.items()):
            raise ValueError('invalid HTTP counts')
        total = sum(hits.values())
        metrics = report['metrics']
        if (total > count or metrics['http_failure_pct'] != round(100*(count-total)/count, 4)
                or metrics['ping_loss_pct'] is None or metrics['ping_loss_pct'] > 100):
            raise ValueError('invalid failure rate')
        for prefix, received in [('http', bool(total)), ('ping', metrics['ping_loss_pct'] < 100)]:
            if any((metrics[prefix+suffix] is not None) != received for suffix in ('_p50_ms', '_p95_ms')):
                raise ValueError('inconsistent latency')
        if any((metrics[key] is not None) != profile['iperf3'] for key in METRICS[-2:]):
            raise ValueError('inconsistent throughput')
        codes.append(hits)
    if plain:
        return plain_report([reports[:len(paths)], reports[len(paths):]] if other else [reports], count, codes)
    rows = [f'{len(paths)} rounds, {count} samples per round, median [min, max]']
    if any(hits != codes[0] for hits in codes):
        rows.append('WARNING: HTTP responses differ by round. Inspect status counts before comparing.')
    if any(int(code) >= 400 for hits in codes for code in hits):
        rows.append('WARNING: HTTP errors present. Timing includes error responses.')
    rows.append(f'{"metric":22} {"before":>34}' + (f' {"after":>34} {"delta":>12}' if other else ''))
    for key in METRICS:
        line = f'{key:22}'
        medians = []
        for group in (reports[:len(paths)], reports[len(paths):]):
            if not group:
                continue
            values = [r['metrics'][key] for r in group if r['metrics'][key] is not None]
            if len(values) == len(group):
                mid = statistics.median(values)
                cell = f'{mid:.4f} [{min(values):.4f}, {max(values):.4f}]'
                medians.append(mid)
            else:
                cell = f'n/a ({len(values)}/{len(group)})'
            line += f' {cell:>34}'
        if other:
            line += f' {medians[1]-medians[0]:12.4f}' if len(medians) == 2 else '          n/a'
        rows.append(line)
    return '\n'.join(rows)


def save(path, result):
    with path.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write('\n')


SAMPLER = Path(__file__).with_name('memory_sample.sh')
COUNTERS = ('pswpin', 'pswpout', 'oom_kill')


NET_COUNTERS = ('rx_packets', 'rx_errors', 'rx_dropped', 'tx_packets', 'tx_errors', 'tx_dropped')
MODULES = ('mtkhnat_live', 'mtk_wed_live')


def samples(source, allowed):
    """Bound a capture and reject ambiguous rows before calculating rates."""
    def fields(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError('duplicate field')
        return obj

    rows = []
    while True:
        line = source.readline(1025)
        if not line:
            break
        if len(line) > 1024 or len(rows) >= 100000:
            raise ValueError('oversized capture')
        row = json.loads(line, object_pairs_hook=fields)
        if not isinstance(row, dict) or set(row) - allowed:
            raise ValueError('invalid sample')
        for key, value in row.items():
            if value is None:
                continue
            if key == 'uptime_s':
                if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value < 2**53:
                    raise ValueError('invalid uptime')
            elif key in MODULES:
                if type(value) is not bool:
                    raise ValueError('invalid module status')
            elif key == 'cpu_busy_pct':
                if type(value) not in (int, float) or not 0 <= value <= 100:
                    raise ValueError('invalid CPU load')
            elif key == 'thermal_max_mC':
                if type(value) is not int or not -40000 <= value <= 175000:
                    raise ValueError('invalid thermal reading')
            elif type(value) is not int or not 0 <= value < 2**64:
                raise ValueError('invalid counter')
        rows.append(row)
    if len(rows) < 2:
        raise ValueError('need two samples')

    times = [row.get('uptime_s') for row in rows]
    consecutive = None not in times and all(a < b for a, b in zip(times, times[1:]))
    duration = times[-1] - times[0] if consecutive else None
    return rows, times, duration


def network_trend(source):
    rows, times, duration = samples(source, {'uptime_s', *NET_COUNTERS, *MODULES,
                                            'thermal_max_mC', 'cpu_busy_pct'})
    report = {'samples': len(rows), 'duration_s': duration}
    for key in MODULES:
        states = [r.get(key) for r in rows]
        report[key] = {'live_samples': states.count(True), 'other_samples': states.count(False),
                       'unknown_samples': states.count(None)}
    temperatures = [r['thermal_max_mC'] for r in rows if r.get('thermal_max_mC') is not None]
    report['thermal_peak_mC'] = max(temperatures, default=None)
    report['thermal_samples'] = len(temperatures)
    # The CPU reading at i covers (i-1, i]. Weight by elapsed time, never
    # assume a constant cadence or fill a missing interval with idle time.
    loads = [r.get('cpu_busy_pct') for r in rows[1:]]
    mean = None
    if duration and None not in loads:
        mean = round(sum((b-a)*v for a, b, v in zip(times, times[1:], loads))/duration, 3)
    report['cpu_busy_pct'] = {'time_weighted_mean': mean,
                              'peak_observed': max((v for v in loads if v is not None), default=None)}
    # One decreasing counter may indicate the entire interface was reset.
    reset = False
    for key in NET_COUNTERS:
        seen = [r[key] for r in rows if r.get(key) is not None]
        if any(b<a for a,b in zip(seen, seen[1:])):
            reset = True
    report['counter_reset'] = reset
    for key in NET_COUNTERS:
        valid = duration and not reset and all(r.get(key) is not None for r in rows)
        change = rows[-1][key]-rows[0][key] if valid else None
        report[key] = {'delta': change, 'per_second': round(change/duration, 3) if valid else None}
    return report


def memory_trend(source):
    rows, _, duration = samples(source, {'uptime_s', 'MemAvailable', 'SwapTotal', 'SwapFree', *COUNTERS})
    consecutive = duration is not None
    available = [r.get('MemAvailable') for r in rows]
    valid = [v for v in available if v is not None]
    delta = available[-1] - available[0] if consecutive and len(valid) == len(rows) else None
    report = {
        'samples': len(rows), 'duration_s': round(duration, 3) if consecutive else None,
        'clock': 'increasing' if consecutive else 'missing_or_nonmonotonic',
        'available_KiB': {'observed': len(valid), 'first': available[0], 'last': available[-1],
                          'minimum_observed': min(valid, default=None),
                          'maximum_observed': max(valid, default=None), 'delta': delta,
                          'net_per_hour': round(delta * 3600 / duration, 3) if delta is not None else None},
    }
    # Swap capacity can change during a run. Pair readings within a sample,
    # never subtract a free reading from a different sample's capacity.
    pairs = [(row.get('SwapTotal'), row.get('SwapFree')) for row in rows]
    known = [(total, total-free) for total, free in pairs
             if total is not None and free is not None and free <= total]
    report['swap_KiB'] = {
        'observed': len(known),
        'invalid': sum(total is not None and free is not None and free > total for total, free in pairs),
        'enabled_samples': sum(total > 0 for total, _ in known),
        'max_capacity_observed': max((total for total, _ in known), default=None),
        'peak_used_observed': max((used for _, used in known), default=None),
        'peak_percent_observed': max((round(100*used/total, 3) for total, used in known if total), default=None),
    }
    for key in COUNTERS:
        values = [row.get(key) for row in rows]
        observed = [v for v in values if v is not None]
        reset = any(a > b for a, b in zip(observed, observed[1:]))
        complete = consecutive and not reset and len(observed) == len(values)
        change = values[-1] - values[0] if complete else None
        report[key] = {'observed': len(observed), 'unit': 'kills' if key == 'oom_kill' else 'pages',
                       'delta': change, 'per_hour': round(change * 3600 / duration, 3) if complete else None,
                       'status': 'reset' if reset else 'complete' if complete else 'unknown'}
    return report


def plain_trend(report):
    """Render only validated aggregate values, without exposing raw samples."""
    def show(value, unit='', divisor=1):
        if value is None:
            return '未知'
        if divisor != 1:
            value = f'{value / divisor:,.3f}'.rstrip('0').rstrip('.')
        return f'{value}{unit}'

    count = report['samples']
    lines = [f"共采样 {count} 次，持续时间 {show(report['duration_s'], ' 秒')}。"]
    if report['duration_s'] is None:
        lines.append('时间记录缺失或顺序异常，请检查中途是否重启。无法计算区间变化。')
    if 'available_KiB' in report:
        ram, swap = report['available_KiB'], report['swap_KiB']
        lines.extend([
            f"可用内存最低 {show(ram['minimum_observed'], ' MiB', 1024)}，有效记录 {ram['observed']}/{count}。",
            f"虚拟内存最高用量 {show(swap['peak_used_observed'], ' MiB', 1024)}，有效记录 {swap['observed']}/{count}。",
            f"虚拟内存读入 {show(report['pswpin']['delta'], ' 页')}，写出 {show(report['pswpout']['delta'], ' 页')}。",
            f"因内存不足被系统终止的进程数为 {show(report['oom_kill']['delta'])}。",
        ])
        if report['oom_kill']['delta']:
            lines.append('先检查高占用插件和系统日志，再决定是否启用虚拟内存。')
        if any(report[k]['status'] == 'reset' for k in COUNTERS):
            lines.append('部分计数中途回退，对应变化记为未知。')
    else:
        cpu = report['cpu_busy_pct']
        lines.extend([
            f"处理器平均负载 {show(cpu['time_weighted_mean'], '%')}，最高 {show(cpu['peak_observed'], '%')}。",
            f"传感器最高温度 {show(report['thermal_peak_mC'], ' ℃', 1000)}，有效记录 {report['thermal_samples']}/{count}。",
        ])
        if report['counter_reset']:
            lines.append('接口计数中途回退，无法计算收发变化。')
        for direction, name in [('rx', '接收'), ('tx', '发送')]:
            packets, errors, dropped = [show(report[direction + '_' + k]['delta'])
                                        for k in ('packets', 'errors', 'dropped')]
            lines.append(f'{name}包数 {packets}，错误 {errors}，丢弃 {dropped}。')
        lines.append('接口丢弃数不能直接换算成上网丢包率。这些读数也无法确认硬件加速效果。')
    lines.append('未知表示数据不足。最低值和最高值仅限已记录的样本。')
    return '\n'.join(lines)


def test_memory():
    from io import StringIO

    def summarize(rows):
        return memory_trend(StringIO(''.join(json.dumps(row) + '\n' for row in rows)))

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        def capture():
            raw = subprocess.check_output(['sh', SAMPLER, '--fixture', root], timeout=5)
            assert b'private' not in raw
            return json.loads(raw)
        empty = capture()
        assert all(v is None for v in empty.values())
        rows = []
        for i in range(3):
            (root/'uptime').write_text(f'{10+1800*i}.50 0\n')
            (root/'meminfo').write_text(f'MemAvailable: {1000-100*i} kB\nprivate: 1\n')
            (root/'vmstat').write_text(f'pswpin {2**55+i}\npswpout {4*i}\noom_kill {int(i==2)}\n')
            rows.append(capture())
        summary = summarize(rows)
        assert summary['duration_s'] == 3600 and summary['available_KiB']['net_per_hour'] == -200
        assert summary['pswpin']['delta'] == 2 and summary['pswpout']['per_hour'] == 8
        assert summary['oom_kill']['delta'] == 1
        assert summary['swap_KiB']['peak_used_observed'] is None
        usage = []
        for i, (total, free) in enumerate([(0, 0), (1024, 0), (4096, 2048), (512, 513)]):
            (root/'meminfo').write_text(f'SwapTotal: {total} kB\nSwapFree: {free} kB\n')
            usage.append(dict(capture(), uptime_s=i))
        assert summarize(usage)['swap_KiB'] == {
            'observed': 3, 'invalid': 1, 'enabled_samples': 2, 'max_capacity_observed': 4096,
            'peak_used_observed': 2048, 'peak_percent_observed': 100}
        assert summarize([usage[0], usage[3]])['swap_KiB']['peak_percent_observed'] is None
        (root/'meminfo').write_text('MemAvailable: 2 MB\n')
        (root/'vmstat').write_text('oom_kill 0\noom_kill 0\npswpin -1\n')
        bad = capture()
        assert bad['oom_kill'] is bad['pswpin'] is bad['MemAvailable'] is None
        missing = summarize([rows[0], dict(rows[1], MemAvailable=None, oom_kill=None), rows[2]])
        assert missing['available_KiB']['delta'] is None and missing['oom_kill']['status'] == 'unknown'
        assert missing['pswpout']['delta'] == 8
        reset = summarize([rows[0], rows[1], dict(rows[2], pswpin=0)])
        assert reset['pswpin']['status'] == 'reset' and reset['pswpin']['delta'] is None
        restarted = summarize([rows[0], dict(rows[1], uptime_s=1)])
        assert '时间记录缺失' in plain_trend(restarted)
        assert '进程数为 未知' in plain_trend(missing)
        assert '计数中途回退' in plain_trend(reset)
        assert '虚拟内存最高用量 2 MiB，有效记录 3/4' in plain_trend(summarize(usage))
        assert restarted['duration_s'] is None and restarted['oom_kill']['delta'] is None
        assert summarize(rows[:2])['oom_kill']['delta'] == 0
        for invalid in ['{}\n', '{}\n{"pswpin":1,"pswpin":1}', '{}\n{"oom_kill":false}',
                        '{}\n{"pswpout":-1}', '{}\n{"uptime_s":NaN}', ' ' * 1025]:
            try:
                memory_trend(StringIO(invalid))
            except ValueError:
                continue
            raise AssertionError('invalid capture accepted')
    print('PASS synthetic procfs samples, memory trend, swap pages, OOM kills, gaps and resets')


def self_test():
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread

    paths = []
    test_memory()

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
        group = [Path(folder) / f'round-{i}.json' for i in range(6)]
        for i, file in enumerate(group):
            sample = json.loads(text)
            sample['metrics']['ping_jitter_ms'] = [1, 3, 9, 5, 7, 8][i]
            save(file, sample)
        summary = series(group[:3], group[3:])
        assert '3.0000 [1.0000, 9.0000]' in summary and '7.0000 [5.0000, 8.0000]' in summary
        assert next(line for line in summary.splitlines() if line.startswith('ping_jitter')).endswith('4.0000')
        plain = series(group[:3], group[3:], plain=True)
        assert '3.00 毫秒 → 7.00 毫秒' in plain and '没有测量' in plain
        assert '尚未对比' in series(group[:3], plain=True)
        sample['profile']['iperf3'] = True
        sample['metrics'].update(tcp_to_peer_mbps=980, tcp_from_peer_mbps=850)
        speeds = plain_report([[sample] * 3], 3, [sample['http_codes']] * 3)
        assert '980.00 Mbps' in speeds and '850.00 Mbps' in speeds and '没有测量' not in speeds
        assert 'n/a (0/3)' in series(group[:3])
        for left, right in [(group[:2], []), (group[:3], group[:3]), (group[:3], group[3:5])]:
            try:
                series(left, right)
            except ValueError:
                continue
            raise AssertionError('invalid series accepted')
        changed = json.loads(text)
        changed['http_codes'] = {'500': 3}
        changed['metrics']['ping_jitter_ms'] = None
        group[-1].write_text(json.dumps(changed))
        plain = series(group[:3], group[3:], plain=True)
        assert '数据不足' in plain and '返回过错误' in plain and '情况不同' in plain
        partial = series(group[:3], group[3:])
        assert 'n/a (2/3)' in partial and 'HTTP errors' in partial and 'responses differ' in partial
        changed['http_codes'] = {'500': 1}
        group[-1].write_text(json.dumps(changed))
        try:
            series(group[:3], group[3:])
        except ValueError:
            pass
        else:
            raise AssertionError('inconsistent status counts accepted')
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
    print('PASS loopback HTTP and ping, synthetic loss, jitter, throughput, privacy, comparison and repeated rounds')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cmds = cli.add_subparsers(dest='action')
    cmds.add_parser('self-test', help='synthetic and loopback tests only')
    cmds.add_parser('memory-test', help='offline synthetic memory fixtures only')
    sampler = cmds.add_parser('memory-sample', help='read local Linux procfs to stdout as JSONL')
    sampler.add_argument('--samples', type=int, required=True)
    sampler.add_argument('--interval', type=int, required=True, help='seconds between samples')
    memory = cmds.add_parser('memory', help='offline JSONL summary, null means unknown')
    memory.add_argument('--input', type=Path, required=True, help='memory_sample.sh output, or - for stdin')
    network = cmds.add_parser('network', help='offline interface and CPU summary')
    network.add_argument('--input', type=Path, required=True, help='network_sample.sh JSONL, or -')
    for command in (memory, network):
        command.add_argument('--plain', action='store_true', help='show a short Chinese report')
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
    batch = cmds.add_parser('series', help='summarize at least three rounds and optionally compare equal groups')
    batch.add_argument('--plain', action='store_true', help='show a short Chinese report')
    batch.add_argument('--before', nargs='+', type=Path, required=True)
    batch.add_argument('--after', nargs='+', type=Path, default=[])
    args = cli.parse_args()
    try:
        if args.action == 'memory-test':
            test_memory()
        elif args.action == 'memory-sample':
            if sys.platform != 'linux':
                cli.error('memory-sample reads only local Linux procfs')
            subprocess.run(['sh', SAMPLER, str(args.samples), str(args.interval)], check=True)
        elif args.action in ('memory','network'):
            summarize = network_trend if args.action == 'network' else memory_trend
            if args.input == Path('-'):
                report = summarize(sys.stdin)
            else:
                with args.input.open(encoding='utf-8') as stream:
                    report = summarize(stream)
            print(plain_trend(report) if args.plain else json.dumps(report, indent=2, allow_nan=False))
        elif args.action == 'measure':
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
        elif args.action == 'series':
            print(series(args.before, args.after, plain=args.plain))
        elif args.action == 'compare':
            print(compare(json.loads(args.before.read_bytes()), json.loads(args.after.read_bytes())))
        else:
            self_test()
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError,
            AttributeError, OverflowError, RecursionError):
        if args.action == 'network':
            cli.error('check network_sample.sh JSONL format and sample count')
        if args.action in ('memory', 'memory-sample', 'memory-test'):
            cli.error('check memory input, sample count, interval and sampler availability')
        cli.error('check report format and profile, file permissions, ping and optional iperf3 availability')


if __name__ == '__main__':
    main()
