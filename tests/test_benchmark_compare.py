"""P9. Local synthetic files only. No endpoint, Docker, ping or iperf3."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import benchmark_compare as bc


class Comparisons(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.dirs = [Path(work.name)/str(i) for i in range(6)]
        for path in self.dirs:
            path.mkdir()
        self.baseline, self.candidate = self.dirs[:3], self.dirs[3:]
        self.args = ['--before', *map(str, self.baseline), '--after', *map(str, self.candidate)]
        self.setup = dict(bc.EXAMPLE, network=dict(samples=3, interval_s=1),
                          memory=dict(samples=3, interval_s=60))
        self.generate()

    def generate(self):
        for i, path in enumerate(self.dirs):
            latency = [5, 9, 7, 6, 5, 4][i]
            report = dict(schema=1, profile=dict(samples=20, port=443, tls=True, iperf3=True),
                          http_codes={'200': 19}, metrics=dict(
                              ping_loss_pct=0, ping_p50_ms=latency, ping_p95_ms=latency+1,
                              ping_jitter_ms=.2, http_failure_pct=5, http_p50_ms=11,
                              http_p95_ms=20, tcp_to_peer_mbps=100+i, tcp_from_peer_mbps=90+i))
            network, memory = [], []
            for j in range(3):
                network.append(dict(uptime_s=100*i+[0, 1.1, 2][j], mtk_wed_live=None,
                                    mtkhnat_live=True, thermal_max_mC=50000+100*i,
                                    cpu_busy_pct=[None, 20, 60][j],
                                    **{k: 2**63+j*(i+1) for k in bc.NET_COUNTERS}))
                memory.append(dict(uptime_s=1000*i+j*60, MemAvailable=5000-i*j,
                                   SwapTotal=1024, SwapFree=1024-i*j,
                                   pswpin=20+j, pswpout=0, oom_kill=int(i==4 and j==2)))
            for kind, data in [('conditions', self.setup), ('client', report)]:
                (path/(kind+'.json')).write_text(json.dumps(data))
            for kind, rows in [('network', network), ('memory', memory)]:
                (path/(kind+'.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in rows))

    @contextlib.contextmanager
    def change(self, name, index=0):
        path = self.dirs[-1]/name
        original = path.read_bytes()
        lines = original.decode().splitlines()
        obj = json.loads(lines[index])
        try:
            yield obj
            lines[index] = json.dumps(obj)
            path.write_text('\n'.join(lines)+'\n')
            self.refused()
        finally:
            path.write_bytes(original)

    def refused(self, args=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(bc.main(args or self.args), 1)
        self.assertEqual(out.getvalue(), '')
        self.assertIn('无法比较', err.getvalue())
        self.assertNotIn('SECRET', err.getvalue())
        self.assertNotIn(str(self.dirs[0].parent), err.getvalue())

    def test_rounds(self):
        with mock.patch('socket.socket', side_effect=AssertionError), \
             mock.patch('subprocess.run', side_effect=AssertionError):
            report = bc.compare(self.baseline, self.candidate)
        self.assertEqual(report['rounds_per_group'], 3)
        self.assertIn('没有实机证据不能宣称提速', report['notice'])
        self.assertNotIn('443', json.dumps(report))
        m = report['metrics']
        self.assertEqual(m['ping_p95_ms']['before'], dict(median=8, minimum=6, maximum=10))
        self.assertEqual(m['ping_p95_ms']['delta'], -2)
        self.assertEqual(m['tcp_to_peer_mbps']['delta'], 3)
        self.assertAlmostEqual(m['cpu_busy_pct']['before']['median'], 38)
        self.assertEqual(m['mtk_wed_live_unknown_samples']['before']['median'], 3)
        self.assertEqual(m['rx_packets_delta']['before']['median'], 4)
        self.assertEqual(m['rx_packets_per_s']['delta'], 3)
        self.assertEqual(m['available_change_KiB']['after']['median'], -8)
        self.assertEqual(m['oom_kill_delta']['after']['maximum'], 1)

    def test_plain(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(bc.main([*self.args, '--plain']), 0)
        text = output.getvalue()
        for part in ('合成样本', '8 → 6 毫秒', '部分加速模块状态未知',
                     '至少一轮出现系统因内存不足', '没有实机证据不能宣称提速'):
            self.assertIn(part, text)
        with contextlib.redirect_stderr(io.StringIO()) as errors, self.assertRaises(SystemExit):
            bc.main(['--SECRET'])
        self.assertNotIn('SECRET', errors.getvalue())

    def test_minimal(self):
        for path in self.dirs:
            setup = dict(self.setup, network=None, memory=None, source='vm',
                         link=dict(type='wifi', band='5GHz', channel=36, width_mhz=80))
            (path/'conditions.json').write_text(json.dumps(setup))
            for fname in ('network.jsonl', 'memory.jsonl'):
                (path/fname).unlink()
            client = json.loads((path/'client.json').read_text())
            client['profile']['iperf3'] = False
            for key in bc.METRICS[-2:]:
                client['metrics'][key] = None
            client['metrics']['http_p95_ms'] += int(path.name)
            (path/'client.json').write_text(json.dumps(client))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(bc.main(self.args), 0)
        report = json.loads(output.getvalue())
        self.assertEqual(report['source'], 'vm')
        self.assertEqual(set(report['metrics']), set(bc.METRICS[:-2]))
        with self.change('conditions.json') as item:
            item['link']['channel'] = 48

    def test_mismatch(self):
        for key, value in [('path', 'switched'), ('setup', 3), ('load', 'idle'),
                           ('source', 'device'), ('warmup_s', 10), ('schema', True),
                           ('link', {'type': 'wired', 'mbps': 2500})]:
            with self.subTest(key=key), self.change('conditions.json') as obj:
                obj[key] = value
        for key, value in [('tls', False), ('port', 80), ('samples', 60), ('iperf3', 1)]:
            with self.subTest(key=key), self.change('client.json') as obj:
                obj['profile'][key] = value
        for key, value in [('ping_loss_pct', 3), ('http_failure_pct', 0), ('ping_p95_ms', 0),
                           ('http_p50_ms', True), ('ping_jitter_ms', None),
                           ('tcp_to_peer_mbps', float('nan'))]:
            with self.subTest(key=key), self.change('client.json') as obj:
                obj['metrics'][key] = value
        for code in ('301', '500', 'SECRET'):
            with self.subTest(code=code), self.change('client.json') as obj:
                obj['http_codes'] = {code: 19}

    def test_gaps(self):
        for key, value in [('cpu_busy_pct', None), ('uptime_s', 499), ('uptime_s', 501.8),
                           ('rx_packets', 1), ('tx_errors', None), ('thermal_max_mC', None)]:
            with self.subTest(key=key), self.change('network.jsonl', 1) as obj:
                obj[key] = value
        for key, value in [('SwapTotal', 2048), ('SwapFree', 1025), ('MemAvailable', None),
                           ('pswpin', 1), ('oom_kill', None)]:
            with self.subTest(key=key), self.change('memory.jsonl', 1) as obj:
                obj[key] = value
        with self.change('network.jsonl', 1) as obj:
            del obj['mtk_wed_live']
        with self.change('conditions.json') as obj:
            obj['network']['samples'] = 4
        self.refused(self.args[:-1])
        self.refused(['--before', *self.args[1:3], '--after', *self.args[-2:]])

    def test_non_summary_input(self):
        with self.change('client.json') as obj:
            obj['metrics']['local_host'] = 'SECRET'
        with self.change('client.json') as obj:
            obj['profile']['Cookie'] = 'SECRET'
        for name in ('conditions.json', 'network.jsonl', 'memory.jsonl'):
            with self.subTest(name=name), self.change(name) as obj:
                obj['router'] = 'SECRET'
        raw = self.dirs[-1]/'SECRET.log'
        raw.write_text('SECRET')
        self.refused()
        raw.unlink()
        file = self.dirs[-1]/'client.json'
        for bad in ('{"schema":1,"schema":1}', 'SECRET', ' '*16385):
            file.write_text(bad)
            self.refused()
        source = self.dirs[0]/file.name
        file.write_bytes(source.read_bytes())
        self.refused()
        file.unlink()
        os.link(source, file)
        self.refused()
        file.unlink()
        file.symlink_to(source)
        self.refused()
        file.unlink()
        self.refused()
        os.mkfifo(file)
        self.refused()


if __name__ == '__main__':
    unittest.main()
