"""P9 离线对照。每轮目录只放 conditions.json 及其中启用的采样文件。
client.json 用 router_benchmark.py measure 的汇总，network.jsonl 和 memory.jsonl
分别来自 network_sample.sh、memory_sample.sh。--example 输出 conditions.json 示例。来源可选 synthetic、
vm、device。setup 是私有记录中设备、电脑、位置、接口和拓扑组合的编号（1–9999）。
path 可选 routed、bridged、switched，load 可选 idle、forward、reverse、bidirectional。
无线 link 示例为 {"type":"wifi","band":"5GHz","channel":36,"width_mhz":80}。
不采电脑数据时将 client 设为 false，不采接口或内存时将相应设置改为 null。
每次间隔偏差限 25%，平均偏差限 10%。未实测不能宣称提速。
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tests'))
from router_benchmark import COUNTERS, METRICS, MODULES, NET_COUNTERS, samples

EXAMPLE = dict(schema=1, source='synthetic', setup=1, path='routed', load='forward',
               warmup_s=300, link={'type': 'wired', 'mbps': 1000}, client=True,
               network={'samples': 61, 'interval_s': 1}, memory=None)
FILES = {'client': 'client.json', 'network': 'network.jsonl', 'memory': 'memory.jsonl'}
NOTICE = '只比较每轮摘要。来源和测试条件由记录者声明，未经独立核实。没有实机证据不能宣称提速或硬件加速生效。'


class Refused(ValueError):
    """Only fixed, non-sensitive messages may reach the terminal."""


def require(ok, message='记录格式或数值不符合采样规范'):
    if not ok:
        raise Refused(message)


def fields(obj, keys):
    require(type(obj) is dict and obj.keys() == set(keys), '存在未允许的字段或缺少必填项')


def integer(value, low, high):
    require(type(value) is int and low <= value <= high)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), '发现重复字段')
    return obj


def conditions(obj):
    fields(obj, EXAMPLE)
    integer(obj['schema'], 1, 1)
    integer(obj['setup'], 1, 9999)
    integer(obj['warmup_s'], 0, 86400)
    require(obj['source'] in ('synthetic', 'vm', 'device') and
            obj['path'] in ('routed', 'bridged', 'switched') and
            obj['load'] in ('idle', 'forward', 'reverse', 'bidirectional'))
    link = obj['link']
    require(type(link) is dict)
    if link.get('type') == 'wired':
        fields(link, ('type', 'mbps'))
        integer(link['mbps'], 1, 100000)
    else:
        fields(link, ('type', 'band', 'channel', 'width_mhz'))
        require(link['type'] == 'wifi' and link['band'] in ('2.4GHz', '5GHz', '6GHz'))
        integer(link['channel'], 1, 233)
        integer(link['width_mhz'], 20, 320)
        require(link['width_mhz'] in (20, 40, 80, 160, 320))
    require(type(obj['client']) is bool)
    for kind in ('network', 'memory'):
        spec = obj[kind]
        if spec is not None:
            fields(spec, ('samples', 'interval_s'))
            integer(spec['samples'], 2, 100000)
            integer(spec['interval_s'], 1, 86400)
    require(any(obj[k] for k in FILES), '至少选择一类采样')


def client(report):
    fields(report, ('schema', 'profile', 'metrics', 'http_codes'))
    integer(report['schema'], 1, 1)
    profile, values, codes = report['profile'], report['metrics'], report['http_codes']
    fields(profile, ('samples', 'port', 'tls', 'iperf3'))
    count = profile['samples']
    integer(count, 3, 60)
    integer(profile['port'], 1, 65535)
    require(type(profile['tls']) is bool and type(profile['iperf3']) is bool)
    fields(values, METRICS)
    if not profile['iperf3']:
        for key in METRICS[-2:]:
            require(values[key] is None)
        values = {k: values[k] for k in METRICS[:-2]}
    for v in values.values():
        require(type(v) in (float, int) and math.isfinite(v) and 0 <= v < 2**53,
                '电脑采样不完整或含异常数值')
    require(type(codes) is dict and len(codes) == 1, '缺少有效网页响应或混有不同状态码')
    code, hits = next(iter(codes.items()))
    require(re.fullmatch('[23][0-9]{2}', code), '响应为错误页或状态码异常')
    integer(hits, 1, count)
    require(round(100*(count-hits)/count, 4) == values['http_failure_pct'])
    require(values['ping_loss_pct'] in [round(100*n/count, 4) for n in range(count-1)])
    for kind in ('ping', 'http'):
        require(values[kind+'_p50_ms'] <= values[kind+'_p95_ms'])
    return values, (profile, code)


def capture(stream, kind, spec):
    network = kind == 'network'
    counters = NET_COUNTERS if network else COUNTERS
    keys = {'uptime_s', *counters}
    keys.update((*MODULES, 'cpu_busy_pct', 'thermal_max_mC') if network else
                ('SwapTotal', 'SwapFree', 'MemAvailable'))
    rows, times, duration = samples(stream, keys)
    require(duration and len(rows) == spec['samples'], '采样数量不符、时钟中断或设备重启')
    step = spec['interval_s']
    gaps = [b-a for a, b in zip(times, times[1:])]
    require(all(.75*step <= g <= 1.25*step for g in gaps) and
            .9*step <= duration/len(gaps) <= 1.1*step, '采样间隔偏差过大')
    for i, row in enumerate(rows):
        fields(row, keys)
        for key, value in row.items():
            if key in MODULES:
                continue  # A module omitted by the kernel is unknown, never "off".
            require((value is None) == (key == 'cpu_busy_pct' and i == 0), '缺少必要读数')
        if i:
            require(all(row[k] >= rows[i-1][k] for k in counters), '累计计数发生回退')
    result = {kind+'_duration_s': duration}
    for key in counters:
        change = rows[-1][key]-rows[0][key]
        result[key+'_delta'] = change
        result[key+('_per_s' if network else '_per_hour')] = change*(1 if network else 3600)/duration
    if network:
        cpu = [r['cpu_busy_pct'] for r in rows[1:]]
        result.update(cpu_busy_pct=sum(v*g for v, g in zip(cpu, gaps))/duration,
                      cpu_peak_pct=max(cpu), thermal_peak_C=max(r['thermal_max_mC'] for r in rows)/1000)
        for key in MODULES:
            result[key+'_samples'] = sum(r[key] is True for r in rows)
            result[key+'_unknown_samples'] = sum(r[key] is None for r in rows)
        return result, None
    capacity = rows[0]['SwapTotal']
    require(all(r['SwapFree'] <= r['SwapTotal'] == capacity for r in rows), '交换区容量变化或读数无效')
    result.update(available_min_KiB=min(r['MemAvailable'] for r in rows),
                  available_change_KiB=rows[-1]['MemAvailable']-rows[0]['MemAvailable'],
                  swap_peak_KiB=capacity-min(r['SwapFree'] for r in rows))
    return result, capacity


def read_file(directory, name, seen, spec=None):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        maximum = 1024*spec['samples'] if spec else 16384
        require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= maximum, '文件为空、过大或类型不符')
        if name != 'conditions.json':
            digest = hashlib.sha256()
            remaining = info.st_size
            while remaining:
                block = stream.read(min(65536, remaining))
                require(block)
                digest.update(block)
                remaining -= len(block)
            require(digest.digest() not in seen, '采样内容完全重复，请核实是否复用了文件')
            seen.add(digest.digest())
            stream.seek(0)
        if spec:
            result = capture(stream, name.split('.')[0], spec)
        else:
            obj = json.loads(stream.read(maximum+1), object_pairs_hook=unique)
            if name == 'conditions.json':
                conditions(obj)
                result = obj
            else:
                result = client(obj)
        after = os.fstat(fd)
        require((info.st_size, info.st_ctime_ns) == (after.st_size, after.st_ctime_ns),
                '读取期间文件发生变化')
        return result


def compare(before, after):
    n = len(before)
    require(3 <= n <= 100 and len(after) == n, '两组各需相同轮数，至少三轮，最多一百轮')
    seen, rounds, expected = set(), [], None
    for path in [*before, *after]:
        directory = os.open(path, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            setup = read_file(directory, 'conditions.json', seen)
            names = {k: v for k, v in FILES.items() if setup[k]}
            require(set(os.listdir(directory)) == {'conditions.json', *names.values()},
                    '目录缺少采样或含额外文件，请仅保留脱敏记录')
            data, signature = {}, [setup]
            for kind, name in names.items():
                values, profile = read_file(directory, name, seen, None if kind == 'client' else setup[kind])
                data.update(values)
                signature.append(profile)
            if expected is None:
                expected = signature
            require(signature == expected, '测试条件、采样参数、状态码或交换区容量不一致')
            rounds.append(data)
        finally:
            os.close(directory)
    metrics = {}
    for name in rounds[0]:
        groups = {}
        for label, group in [('before', rounds[:n]), ('after', rounds[n:])]:
            values = [r[name] for r in group]
            groups[label] = dict(median=statistics.median(values), minimum=min(values), maximum=max(values))
        groups['delta'] = groups['after']['median']-groups['before']['median']
        metrics[name] = groups
    warnings = []
    if any(r.get('oom_kill_delta', 0) for r in rounds):
        warnings.append('至少一轮出现系统因内存不足终止进程，请查看原始记录。')
    if any(r.get('http_failure_pct', 0) or r.get('ping_loss_pct', 0) for r in rounds):
        warnings.append('有请求失败或丢包，请结合失败比例解读成功请求的耗时。')
    if any(r.get(k+'_unknown_samples', 0) for k in MODULES for r in rounds):
        warnings.append('部分加速模块状态未知，不能据此判断是否启用。')
    return dict(schema=1, source=setup['source'], rounds_per_group=n, metrics=metrics,
                warnings=warnings, notice=NOTICE)


def plain(report):
    source = {'synthetic': '合成样本', 'vm': '虚拟机', 'device': '标注为实机的记录'}
    lines = [f"{source[report['source']]}，两组各 {report['rounds_per_group']} 轮。",
             '以下为每轮结果的中位数。左侧为基线，右侧为候选，括号内为候选减基线。']
    names = {
        'ping_loss_pct': ('丢包率', '%', '个百分点'),
        'ping_p50_ms': ('网络往返耗时中位数', '毫秒'),
        'ping_p95_ms': ('网络往返耗时第 95 百分位', '毫秒'),
        'ping_jitter_ms': ('网络抖动', '毫秒'),
        'http_failure_pct': ('后台请求失败率', '%', '个百分点'),
        'http_p50_ms': ('后台响应耗时中位数', '毫秒'),
        'http_p95_ms': ('后台响应耗时第 95 百分位', '毫秒'),
        'tcp_to_peer_mbps': ('发往对端', 'Mbit/s'),
        'tcp_from_peer_mbps': ('来自对端', 'Mbit/s'),
        'cpu_busy_pct': ('平均处理器占用', '%', '个百分点'),
        'cpu_peak_pct': ('最高处理器占用', '%', '个百分点'),
        'thermal_peak_C': ('传感器最高温度', '℃'),
        'available_min_KiB': ('最低可用内存', 'KiB'),
        'available_change_KiB': ('可用内存首末变化', 'KiB'),
        'swap_peak_KiB': ('最高交换区用量', 'KiB'),
        'pswpin_delta': ('换入', '页'), 'pswpout_delta': ('换出', '页'),
        'oom_kill_delta': ('内存不足导致进程终止', '次'),
    }
    for prefix, action in [('rx', '接收'), ('tx', '发送')]:
        names[prefix+'_packets_per_s'] = (action+'包速率', '包/秒')
        names[prefix+'_errors_delta'] = (action+'错误', '次')
        names[prefix+'_dropped_delta'] = (action+'丢弃', '包')
    for key, labels in names.items():
        if key not in report['metrics']:
            continue
        metric = report['metrics'][key]
        a, b, d = (f'{v:.4f}'.rstrip('0').rstrip('.') for v in
                   (metric['before']['median'], metric['after']['median'], metric['delta']))
        lines.append(f'{labels[0]}  {a} → {b} {labels[1]}（{d} {labels[-1]}）')
    return '\n'.join([*lines, *report['warnings'], report['notice']])


class LocalParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '参数无效，请用 --help 查看用法。\n')


def main(argv=None):
    parser = LocalParser(allow_abbrev=False, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--plain', action='store_true', help='查看简明中文结果')
    parser.add_argument('--example', action='store_true', help='输出采样条件示例')
    parser.add_argument('--before', nargs='+', metavar='基线目录')
    parser.add_argument('--after', nargs='+', metavar='候选目录')
    args = parser.parse_args(argv)
    if args.example and not args.before and not args.after and not args.plain:
        print(json.dumps(EXAMPLE, indent=2))
        return 0
    if args.example or not args.before or not args.after:
        parser.print_help()
        return 2
    try:
        result = compare(args.before, args.after)
    except Refused as exc:
        print('无法比较，'+str(exc), file=sys.stderr)
        return 1
    except (ValueError, OSError, RecursionError, OverflowError):
        print('无法比较，请检查本地文件和采样格式。请勿提供原始网络日志。', file=sys.stderr)
        return 1
    print(plain(result) if args.plain else json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
