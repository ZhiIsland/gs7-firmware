"""Read only generated fixtures. --stock runs them using the P1-01 ARM64 BusyBox."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

SCRIPT = Path(__file__).with_name('network_sample.sh').resolve()
IFACE = 'eth0.35'
FIELDS = ('rx_packets', 'rx_errors', 'rx_dropped', 'tx_packets', 'tx_errors', 'tx_dropped')
MAX = 2**64-1


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value+'\n', encoding='ascii')


def snapshot(root, cpu):
    put(root/'proc/stat', f'cpu  {cpu}\ncpu0 9999 9999 9999 0 0 0 0 0')
    put(root/'proc/uptime', '100.50 80.01')
    put(root/'proc/modules', 'mtk_wed 123 1 mtk_hwifi, Live 0xabc\n'
        'mtkhnat 5000 0 - Live 0x123 (O)\nmtk_hnat 1 0 - Unloading 0x1')
    for zone, temp in enumerate(['47000', '61234', '-1000', '300000', 'bad']):
        put(root/f'sys/class/thermal/thermal_zone{zone}/temp', temp)
    for i, key in enumerate(FIELDS):
        put(root/f'sys/class/net/{IFACE}/statistics/{key}', str(MAX if not i else i))
        put(root/f'sys/class/net/eth0/statistics/{key}', '77777')


def digest(root):
    return {p: hashlib.sha256(p.read_bytes()).digest() for p in root.rglob('*') if p.is_file()}


def check(root, stock):
    names = ['base', 'load', 'stalled', 'reset', 'missing', 'bad', 'duplicates']
    first, second, third, fourth, missing, bad, duplicates = [root/n for n in names]
    snapshot(first, '100 1 11 60 5 2 3 4 100 100')
    snapshot(second, '110 2 16 110 15 12 13 8 900 900')
    snapshot(third, '110 2 16 110 15 12 13 8')
    snapshot(fourth, '10 1 15 110 15 12 13 8')
    put(second/'proc/uptime', '101.50 82.01')
    put(second/'proc/modules', 'mtkhnat 1 0 - Loading 0x1\nmtk_wed2 1 0 - Live 0x2')
    put(second/f'sys/class/net/{IFACE}/statistics/tx_dropped', '17')
    missing.mkdir()
    put(missing/'sys/class/net/eth0/statistics/tx_dropped', '77777')
    put(bad/'proc/stat', 'cpu 1 2 3 4 x 1 2 3')
    put(bad/'proc/uptime', 'untrusted 4')
    put(bad/'proc/modules', 'mtk_wed 1 0 - Unloading 0x1\nmtkhnat bad')
    put(bad/'sys/class/thermal/thermal_zone3/temp', '999999')
    for key, value in zip(FIELDS, ['-1', '00', str(MAX+1), '2\n3', '1.2', 'secret']):
        put(bad/f'sys/class/net/{IFACE}/statistics/{key}', value)
    put(duplicates/'proc/modules', 'mtkhnat 1 0 - Live 0x1\nmtkhnat 1 0 - Live 0x2')
    put(duplicates/'proc/stat', 'cpu 1 2 3 4 5 6 7 8\ncpu 2 3 4 5 6 7 8 9')
    before = digest(root)
    command = ['sh', str(SCRIPT)]
    paths = [str(root/name) for name in names]
    if stock:
        volume = os.environ.get('GS7_VOLUME', 'gs7-58624-p1-01')
        if not re.fullmatch(r'gs7-[a-z0-9-]+', volume):
            raise ValueError('invalid GS7_VOLUME')
        subprocess.run(['docker', 'volume', 'inspect', volume], check=True, stdout=subprocess.DEVNULL)
        base = 'src/asuswrt/release/src-mtk-7988_7990/router/aarch64-musl/target'
        command = ['docker', 'create', '--pull=never', '--platform=linux/arm64',
                   '--network=none', '--read-only', '--cap-drop=ALL', '--security-opt=no-new-privileges',
                   '--pids-limit=24', '--memory=64m', '-v', f'{root}:/fixtures:ro',
                   '-v', f'{SCRIPT}:/sample.sh:ro']
        for part in ('bin', 'usr/bin', 'lib', 'usr/lib'):
            command.extend(['--mount', f'type=volume,src={volume},dst=/{part},volume-subpath={base}/{part},readonly'])
        command.extend(['--entrypoint', '/bin/sh', 'alpine:3.22', '/sample.sh'])
        paths = ['/fixtures/'+name for name in names]
    command.extend(['--fixture', IFACE, *paths])
    cid = None
    if stock:
        cid = subprocess.check_output(command, text=True, timeout=60).strip()
        command = ['docker', 'start', '-a', cid]
    try:
        result = subprocess.run(command, text=True, capture_output=True, timeout=180 if stock else 10)
        assert result.returncode==0 and not result.stderr, result.stderr
    finally:
        if cid:
            subprocess.run(['docker', 'rm', '-f', cid], check=True, timeout=30, stdout=subprocess.DEVNULL)
    assert all(s not in result.stdout for s in (IFACE, '0xabc', 'secret', '77777', 'mtk_hwifi'))
    base, load, stalled, reset, empty, malformed, dup = map(json.loads, result.stdout.splitlines())
    assert base == dict(uptime_s=100.5, mtkhnat_live=True, mtk_wed_live=True,
                        cpu_busy_pct=None, thermal_max_mC=61234, rx_packets=MAX,
                        rx_errors=1, rx_dropped=2, tx_packets=3, tx_errors=4, tx_dropped=5), base
    assert load['cpu_busy_pct']==40 and load['tx_dropped']==17, load
    assert load['mtkhnat_live'] is False and load['mtk_wed_live'] is None
    assert stalled['cpu_busy_pct'] is None and reset['cpu_busy_pct'] is None
    assert empty == dict.fromkeys(base), empty
    assert malformed == dict(dict.fromkeys(base), mtk_wed_live=False), malformed
    assert dup == dict.fromkeys(base)
    from io import StringIO
    from router_benchmark import network_trend, plain_trend
    def analyze(*samples):
        return network_trend(StringIO(''.join(json.dumps(v)+'\n' for v in samples)))
    start = dict(base, uptime_s=0, rx_packets=MAX-12)
    middle = dict(start, uptime_s=1, cpu_busy_pct=40, rx_packets=MAX-10)
    end = dict(base, uptime_s=4, cpu_busy_pct=80, mtkhnat_live=None)
    trend = analyze(start, middle, end)
    assert '平均负载 70' in plain_trend(trend) and '最高温度 61.234 ℃' in plain_trend(trend)
    assert '接收包数 12' in plain_trend(trend)
    assert '接口计数中途回退' in plain_trend(analyze(start, dict(middle, rx_dropped=0), end))
    assert '平均负载 未知' in plain_trend(analyze(start, end, middle))
    assert trend['rx_packets']=={'delta':12, 'per_second':3}
    assert trend['cpu_busy_pct']['time_weighted_mean']==70
    assert trend['mtkhnat_live']['unknown_samples']==1 and trend['thermal_peak_mC']==61234
    assert analyze(start, dict(middle, tx_errors=None), end)['tx_errors']['delta'] is None
    assert analyze(start, dict(middle, rx_dropped=0), end)['rx_packets']['delta'] is None
    assert analyze(start, end, middle)['cpu_busy_pct']['time_weighted_mean'] is None
    assert analyze(start, dict(end, cpu_busy_pct=None))['cpu_busy_pct']['time_weighted_mean'] is None
    for patch in ({'cpu_busy_pct':101}, {'mtk_wed_live':1}, {'rx_packets':MAX+1}, {'secret':'x'}):
        try:
            analyze(start, dict(end, **patch))
        except ValueError:
            continue
        raise AssertionError('invalid sample accepted')
    assert digest(root)==before
    print('PASS', 'stock BusyBox' if stock else 'host shell', 'synthetic modules, CPU, counters, temperature, absent and malformed readings')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stock', action='store_true')
    args = parser.parse_args()
    for invalid in [[], ['../bad','2','1'], ['long'*4,'2','1'], ['eth0','1','1'],
                    ['eth0','2','0'], ['eth0','2','86401'], ['eth0','100001','1'],
                    ['eth0','2x','1'], ['--fixture','eth0','/nonexistent-sample-root']]:
        result = subprocess.run(['sh', str(SCRIPT), *invalid], capture_output=True, timeout=2)
        assert result.returncode==2 and not result.stdout
    with tempfile.TemporaryDirectory() as temporary:
        check(Path(temporary), args.stock)
