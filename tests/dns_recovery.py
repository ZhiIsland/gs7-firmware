"""E3d. Run with python3 -B tests/dns_recovery.py on macOS or Linux.

File model only. No command line paths, network, real resolver, service reload
or boot hooks. The shipped trials do not replace any stock file. The separate
switch exercise asks what recovery would need if a future version did.
Operations are serialized, as if every writer observed the same lock.
"""
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch


# Deliberately tiny synthetic grammar. Documentation addresses only.
MAIN = (b'interface=br0\nbind-dynamic\nno-resolv\nno-poll\n'
        b'servers-file=/tmp/resolv.dnsmasq\n')
ORIGINAL = b'server=192.0.2.10\n'
RENEWED = b'server=198.51.100.20\n'
# This address is a fictional relay, never the trial or its test upstream.
CANDIDATE = b'server=127.0.0.1#19854\n'
STOCK = {ORIGINAL: b'nameserver 192.0.2.10\n', RENEWED: b'nameserver 198.51.100.20\n'}
CRASH = 71


class Ineligible(Exception):
    pass


def require(condition):
    if not condition:
        raise Ineligible


def inspect(path):
    """Reject links, devices and ambiguous file ownership before reading."""
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.geteuid())
    require(0 < info.st_size <= 4096 and not info.st_mode & 0o022)
    return (info.st_dev, info.st_ino, stat.S_IMODE(info.st_mode), path.read_bytes())


class Model:
    """Owned test tree. Never resolve a fixture's absolute configuration paths."""

    def __init__(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gs7-dns-model-')
        self.root = Path(self.temp.name)
        self.tmp = self.root/'tmp'
        self.etc = self.tmp/'etc'
        self.etc.mkdir(parents=True)
        (self.root/'etc').symlink_to('tmp/etc')
        (self.etc/'resolv.conf').symlink_to('../resolv.conf')
        self.main = self.etc/'dnsmasq.conf'
        self.system = self.tmp/'resolv.conf'
        self.servers = self.tmp/'resolv.dnsmasq'
        self.state = self.tmp/'model'
        self.state.mkdir(mode=0o700)
        self.stage = self.state/'candidate'
        self.record = self.state/'pending'
        self.restore = self.state/'restore'
        self.regenerate(ORIGINAL)

    def regenerate(self, servers):
        """Simulate the vendor rewriting upstream state during WAN renewal."""
        for path, data in [(self.main, MAIN), (self.system, STOCK[servers]), (self.servers, servers)]:
            new = self.tmp/'vendor-new'
            with new.open('xb') as stream:
                stream.write(data)
            new.chmod(0o640)
            new.replace(path)

    def context(self):
        require(os.readlink(self.root/'etc') == 'tmp/etc')
        require(os.readlink(self.etc/'resolv.conf') == '../resolv.conf')
        require(stat.S_ISDIR(self.etc.lstat().st_mode))
        # Reject even a dormant policy in this intentionally narrow model.
        require(set(os.listdir(self.etc)) == {'resolv.conf', 'dnsmasq.conf'})
        main, system = inspect(self.main), inspect(self.system)
        require(main[-1] == MAIN and system[-1] in STOCK.values())
        return [*main[:3], *system[:3], system[-1].decode('ascii')]

    def snapshot(self):
        return [inspect(path) for path in (self.main, self.system, self.servers)]

    def preflight(self):
        context = self.context()
        stock = inspect(self.servers)
        require(stock[-1] in STOCK and STOCK[stock[-1]] == context[-1].encode())
        return context, stock

    def trial(self):
        """The current trial has no DNS switch or rollback journal."""
        return self.preflight()

    def switch(self, cut=None):
        """Hypothetical, single-file switch. Never used by a device build."""
        require(not os.listdir(self.state))
        context, stock = self.preflight()
        with self.stage.open('xb') as stream:
            stream.write(CANDIDATE)
        self.stage.chmod(stock[2])
        if cut == 'stage':
            os._exit(CRASH)
        journal = dict(context=context, original=stock[-1].decode(),
                       candidate=list(inspect(self.stage)[:3]))
        with self.record.open('x') as stream:
            json.dump(journal, stream)
        if cut == 'journal':
            os._exit(CRASH)
        require((context, stock) == self.preflight())
        self.stage.replace(self.servers)
        if cut == 'publish':
            os._exit(CRASH)

    def recover(self, cut=None):
        """Refuse rollback over a WAN refresh, a policy change or lost identity."""
        try:
            files = set(os.listdir(self.state))
            if not files:
                self.preflight()
                return 'stock'
            if files == {'candidate'}:
                self.preflight()
                require(inspect(self.stage)[-1] == CANDIDATE)
                self.stage.unlink()
                return 'aborted'
            require(files in ({'pending'}, {'pending', 'candidate'}, {'pending', 'restore'}))
            pending = json.loads(inspect(self.record)[-1])
            require(type(pending) is dict and set(pending) == {'context', 'original', 'candidate'})
            context = self.context()
            require(pending['context'] == context)
            original = pending['original'].encode('ascii')
            require(original in STOCK and STOCK[original] == context[-1].encode())
            current = inspect(self.servers)
            if current[-1] == original:
                if 'candidate' in files:
                    staged = inspect(self.stage)
                    require(staged[-1] == CANDIDATE and list(staged[:3]) == pending['candidate'])
                    self.stage.unlink()
                else:
                    require(files == {'pending'})
                self.record.unlink()
                return 'stock'
            require('candidate' not in files and current[-1] == CANDIDATE)
            require(list(current[:3]) == pending['candidate'])
            if 'restore' not in files:
                with self.restore.open('xb') as stream:
                    stream.write(original)
                self.restore.chmod(current[2])
            restored = inspect(self.restore)
            require(restored[-1] == original and restored[2] == current[2])
            if cut == 'rollback':
                os._exit(CRASH)
            require(inspect(self.servers) == current and self.context() == context)
            self.restore.replace(self.servers)
            if cut == 'restored':
                os._exit(CRASH)
            require(inspect(self.servers) == restored)
            self.record.unlink()
            return 'restored'
        except (OSError, Ineligible, ValueError, AttributeError, RecursionError):
            return 'conflict'


class Recovery(unittest.TestCase):
    def setUp(self):
        for name in ('socket.socket', 'socket.getaddrinfo', 'subprocess.Popen', 'os.system'):
            block = patch(name, side_effect=AssertionError('offline file model only'))
            block.start()
            self.addCleanup(block.stop)
        self.lab = Model()
        self.addCleanup(self.lab.temp.cleanup)

    def interrupt(self, action, cut):
        # Only this short-lived test child exits. The parent keeps no
        # transaction data in memory and must re-read the fixture files.
        pid = os.fork()
        if pid == 0:
            try:
                action(cut)
            finally:
                os._exit(1)
        _, status = os.waitpid(pid, 0)
        self.assertEqual(os.waitstatus_to_exitcode(status), CRASH)

    def test_existing_trial_does_not_own_stock_configuration(self):
        m = self.lab
        self.assertFalse((m.tmp/'mnt').exists())
        before = m.snapshot()
        m.trial()
        self.assertEqual(m.snapshot(), before)
        self.assertFalse(os.listdir(m.state))
        m.regenerate(RENEWED)
        after = m.snapshot()
        self.assertEqual(m.recover(), 'stock')
        self.assertEqual(m.snapshot(), after)
        self.assertNotEqual(before, after)
        self.assertFalse((m.tmp/'mnt').exists())

    def test_recovery_from_process_exit(self):
        m = self.lab
        for cut in ('stage', 'journal', 'publish', 'rollback', 'restored'):
            with self.subTest(cut=cut):
                before = m.snapshot()
                if cut in ('rollback', 'restored'):
                    m.switch()
                    self.interrupt(m.recover, cut)
                else:
                    self.interrupt(m.switch, cut)
                if cut in ('publish', 'rollback'):
                    self.assertEqual(m.servers.read_bytes(), CANDIDATE)
                self.assertIn(m.recover(), ('stock', 'aborted', 'restored'))
                self.assertEqual(m.snapshot()[:2], before[:2])
                self.assertEqual(inspect(m.servers)[2:], before[2][2:])
                self.assertFalse(os.listdir(m.state))
                restored = m.snapshot()
                self.assertEqual(m.recover(), 'stock')
                self.assertEqual(m.snapshot(), restored)
                self.assertFalse((m.tmp/'mnt').exists())

    def test_reboot_uses_fresh_vendor_state(self):
        # A cold boot has a new tmpfs. A stale journal from the previous
        # boot must never be copied over from removable storage or flash.
        old = self.lab
        self.interrupt(old.switch, 'publish')
        self.assertTrue(old.record.exists())
        self.assertEqual(old.servers.read_bytes(), CANDIDATE)
        boot = Model()
        self.addCleanup(boot.temp.cleanup)
        boot.regenerate(RENEWED)
        regenerated = boot.snapshot()
        self.assertEqual(boot.recover(), 'stock')
        self.assertEqual(boot.snapshot(), regenerated)
        self.assertFalse((boot.tmp/'mnt').exists())
        self.assertFalse(os.listdir(boot.state))

    def test_ambiguous_modes_and_loops_rejected(self):
        m = self.lab
        for name, path, data in (
            ('VPN interface', m.main, MAIN+b'interface=tun11\n'),
            ('VPN', m.etc/'vpn-resolv.conf', b'server=192.0.2.30\n'),
            ('SDN', m.etc/'dnsmasq-2.conf', b'except-interface=lo\n'),
            ('Stubby', m.etc/'stubby.yml', b'listen_addresses: [127.0.1.1@53]\n'),
            ('privacy upstream', m.servers, b'server=127.0.1.1\n'),
            ('LAN split DNS', m.servers, b'server=/gs7.invalid/192.0.2.30\n'),
            ('DNS filter', m.main, MAIN+b'conf-file=other.conf\n'),
            ('AP', m.main, MAIN.replace(b'no-resolv', b'resolv-file=/tmp/resolv.conf')),
            ('IPv6', m.servers, b'server=2001:db8::53\n'),
            ('self', m.servers, b'server=127.0.0.1#53\n'),
            ('cache', m.servers, b'server=127.0.0.1#15453\n'),
            ('filter', m.servers, b'server=127.0.0.1#15455\n'),
            ('mismatch', m.servers, RENEWED),
        ):
            with self.subTest(name=name):
                previous = path.read_bytes() if path.exists() else None
                path.write_bytes(data)
                marked = inspect(path)
                with self.assertRaises(Ineligible):
                    m.switch()
                self.assertEqual(inspect(path), marked)
                self.assertFalse(os.listdir(m.state))
                if previous is None:
                    path.unlink()
                else:
                    path.write_bytes(previous)

    def test_explicit_stop_restores_only_the_owned_list(self):
        m = self.lab
        before = m.snapshot()
        m.switch()
        self.assertEqual(m.snapshot()[:2], before[:2])
        self.assertEqual(m.servers.read_bytes(), CANDIDATE)
        with self.assertRaises(Ineligible):
            m.switch()
        self.assertEqual(m.recover(), 'restored')
        self.assertEqual(m.snapshot()[:2], before[:2])
        self.assertEqual(inspect(m.servers)[2:], before[2][2:])
        self.assertFalse(os.listdir(m.state))

    def test_external_changes_win(self):
        m = self.lab
        m.switch()
        m.regenerate(RENEWED)
        after = m.snapshot()
        for _ in range(2):
            self.assertEqual(m.recover(), 'conflict')
            self.assertEqual(m.snapshot(), after)
        self.assertTrue(m.record.exists())

    def test_same_candidate_bytes_from_another_writer(self):
        m = self.lab
        m.switch()
        other = m.tmp/'external'
        other.write_bytes(CANDIDATE)
        other.chmod(0o640)
        other.replace(m.servers)
        after = m.snapshot()
        self.assertEqual(m.recover(), 'conflict')
        self.assertEqual(m.snapshot(), after)

    def test_policy_change_and_missing_or_damaged_journal(self):
        m = self.lab
        m.switch()
        before = m.snapshot()
        flag = m.etc/'dnsmasq-2.conf'
        flag.write_bytes(b'bind-interfaces\n')
        self.assertEqual(m.recover(), 'conflict')
        flag.unlink()
        m.record.write_bytes(b'{')
        self.assertEqual(m.recover(), 'conflict')
        m.record.unlink()
        self.assertEqual(m.recover(), 'conflict')
        self.assertEqual(m.snapshot(), before)

    def test_link_is_never_followed(self):
        m = self.lab
        m.switch()
        marker = m.tmp/'unrelated'
        marker.write_bytes(CANDIDATE)
        m.servers.unlink()
        m.servers.symlink_to(marker.name)
        self.assertEqual(m.recover(), 'conflict')
        self.assertTrue(m.servers.is_symlink())
        self.assertEqual(marker.read_bytes(), CANDIDATE)


if __name__ == '__main__':
    unittest.main(verbosity=2)
