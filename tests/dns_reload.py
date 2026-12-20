"""E3g. Isolated reload test for the GS7 58624 GPL resolver. Run via dns_reload.sh."""
from contextlib import contextmanager, ExitStack
from hashlib import sha256
import os
from pathlib import Path
import signal
import socket
import socketserver
import struct
import subprocess
import threading
import time

import dns_recovery as model
import dns_filter as rules
import guard
import smart

LAN = ('127.0.0.1', 18553)
DNSMASQ = Path('/target/usr/sbin/dnsmasq')
PIN = '13b4608bf0e0309746f4973a0ba14f6273d862b239f8c2dc1e9fb8df4e3f6144'


class Answer(socketserver.BaseRequestHandler):
    """No recursion. Only fixture names, using documentation addresses."""
    def handle(self):
        tcp = self.server.socket_type == socket.SOCK_STREAM
        if tcp:
            self.request.settimeout(1)
            with self.request.makefile('rb') as stream:
                length = stream.read(2)
                if not length:
                    return
                packet = stream.read(int.from_bytes(length, 'big'))
        else:
            packet, udp = self.request
        for name in (guard.GOOD, guard.AD, guard.EXTRA, rules.CHILD):
            for kind, address in rules.ANSWERS.items():
                question = rules.question(name, kind)
                if packet[12:12+len(question)].lower() != question:
                    continue
                self.server.seen.append(name)
                reply = packet[:2] + struct.pack('!5H', 0x8180, 1, 1, 0, 0) + question
                reply += struct.pack('!HHHIH', 0xc00c, kind, 1, 60, len(address)) + address
                if tcp:
                    self.request.sendall(len(reply).to_bytes(2, 'big') + reply)
                else:
                    udp.sendto(reply, self.client_address)
                return


@contextmanager
def upstream(port):
    seen = []
    with ExitStack() as pool:
        for server in (socketserver.UDPServer, socketserver.TCPServer):
            instance = pool.enter_context(server(('127.0.0.1', port), Answer))
            instance.seen = seen
            worker = threading.Thread(target=instance.serve_forever, args=(.05,))
            worker.start()
            pool.callback(worker.join)
            pool.callback(instance.shutdown)
        yield seen


@contextmanager
def running(args, directory, endpoint):
    proc = subprocess.Popen(args, cwd=directory, env={'HOME': str(directory)},
                            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            assert proc.poll() is None, ('early exit', endpoint, proc.returncode)
            try:
                with socket.create_connection(endpoint, timeout=.1):
                    break
            except OSError:
                time.sleep(.03)
        else:
            raise TimeoutError(endpoint)
        yield proc
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def check(blocked):
    for tcp in (False, True):
        for kind in rules.ANSWERS:
            for name in (guard.AD, guard.GOOD):
                expected = 'blocked' if blocked and name == guard.AD else 'address'
                actual = rules.query(name, kind, tcp=tcp, endpoint=LAN)
                assert actual == expected, (name, kind, tcp, expected, actual)


def stalled_query():
    # Previously unseen name. A cached positive cannot substitute for a health probe.
    data = struct.pack('!6H', 1930, 256, 1, 0, 0, 0) + rules.question(rules.CHILD, 1)
    with socket.socket(type=socket.SOCK_DGRAM) as sock:
        sock.settimeout(.5)
        sock.connect(LAN)
        sock.send(data)
        try:
            reply = sock.recv(4096)
        except socket.timeout:
            return
        ident, flags, questions, answers = struct.unpack_from('!4H', reply)
        assert ident == 1930 and flags & 0x8000 and flags & 15 == 2
        assert questions == 1 and answers == 0


def reload_and_check(resolver, blocked):
    resolver.send_signal(signal.SIGHUP)
    # A cached old answer is possible before the signal has been consumed.
    deadline = time.monotonic() + 4
    while True:
        assert resolver.poll() is None
        if rules.query(guard.AD, 1, endpoint=LAN) == ('blocked' if blocked else 'address'):
            break
        assert time.monotonic() < deadline, 'old response after reload'
        time.sleep(.03)
    check(blocked)


def main():
    assert __debug__ and os.getuid() == 65534 and Path(__file__) == Path('/case/test.py')
    assert {p.name for p in Path('/sys/class/net').iterdir()} == {'lo'}
    assert sha256(DNSMASQ.read_bytes()).hexdigest() == PIN
    resolv = Path('/etc/resolv.conf').read_bytes()
    # Reuse the file recovery model, redirecting every upstream to this namespace.
    model.ORIGINAL = b'server=127.0.0.1#18554\n'
    model.RENEWED = b'server=127.0.0.1#18555\n'
    model.STOCK = dict(zip((model.ORIGINAL, model.RENEWED), model.STOCK.values()))
    smart.BIND = ('127.0.0.1', 19854)
    smart.UPSTREAM = ('127.0.0.1', 18556)
    lab = model.Model()
    with lab.temp, upstream(18554) as original, upstream(18555) as renewed, upstream(18556) as filtered:
        root = lab.root
        smart.unpack(Path('/smart.tar.gz'), root)
        config = root/'filter.conf'
        config.write_text(rules.config(rules.BASE, guard.sha(rules.BASE)))
        cmd = ['/target/lib/ld-musl-aarch64.so.1', '--library-path', '/target/lib:/target/usr/lib',
               DNSMASQ, '-d', '-C', '/dev/null', '--log-facility=-', '--no-hosts', '--no-resolv',
               '--no-poll', '--bind-interfaces', '--listen-address=127.0.0.1',
               '--port=18553', '--servers-file='+str(lab.servers)]
        trial = [root/'libc.so', '--library-path', str(root), root/'smartdns', '-f', '-p', '-', '-c', config]
        with running(cmd, root, LAN) as resolver:
            check(False)
            assert guard.AD in original and not filtered and not renewed
            with running(trial, root, smart.BIND) as service:
                lab.switch()
                assert rules.query(guard.EXTRA, 1, endpoint=LAN) == 'address'
                assert guard.EXTRA in original and not filtered
                reload_and_check(resolver, True)
                assert guard.GOOD in filtered and guard.AD not in filtered
                print('PASS no-poll, SIGHUP, A/AAAA via UDP/TCP and filtered names kept local')
                service.kill()
                service.wait(timeout=2)
                assert lab.recover() == 'restored'
                before = len(original)
                reload_and_check(resolver, False)
                assert len(original) > before
                print('PASS explicit recovery after filter exit without restarting dnsmasq')
            with running(trial, root, smart.BIND) as stalled:
                lab.switch()
                reload_and_check(resolver, True)
                stalled.send_signal(signal.SIGSTOP)
                try:
                    _, status = os.waitpid(stalled.pid, os.WUNTRACED)
                    assert os.WIFSTOPPED(status)
                    stalled_query()
                    assert all(rules.CHILD not in seen for seen in (original, filtered, renewed))
                    assert lab.recover() == 'restored'
                    reload_and_check(resolver, False)
                    # A new name can already resolve while dnsmasq still has an
                    # outstanding UDP query for the earlier name. Report every miss.
                    start = time.monotonic()
                    misses = 0
                    while True:
                        try:
                            result = rules.query(rules.CHILD, 1, endpoint=LAN)
                        except socket.timeout:
                            misses += 1
                            print('PENDING same-name UDP after rollback', misses)
                            assert time.monotonic() - start < 4, 'stale forwarding after rollback'
                            continue
                        assert result == 'address'
                        break
                    print('same-name recovery: %d timeout(s), %.3f s' % (misses, time.monotonic()-start))
                    assert rules.CHILD in original and rules.CHILD not in filtered
                    assert rules.query(rules.CHILD, 1, tcp=True, endpoint=LAN) == 'address'
                finally:
                    stalled.send_signal(signal.SIGCONT)
                # Resume processing queued work. Verify late replies cannot change the
                # observed policy after a successful rollback.
                assert rules.query(rules.CHILD, 1, tcp=True, endpoint=smart.BIND) == 'blocked'
                assert rules.query(rules.CHILD, 1, endpoint=LAN) == 'address'
                print('PASS stalled filter: no automatic bypass, fresh query resolved after explicit rollback')
            with running(trial, root, smart.BIND):
                lab.switch()
                reload_and_check(resolver, True)
                lab.regenerate(model.RENEWED)
                snapshot = lab.snapshot()
                assert lab.recover() == 'conflict' and lab.snapshot() == snapshot
                reload_and_check(resolver, False)
                assert guard.AD in renewed and guard.AD not in filtered
                print('PASS WAN regeneration preserved, new upstream confirmed, no stale rollback')
    assert Path('/etc/resolv.conf').read_bytes() == resolv and not rules.listeners()


if __name__ == '__main__':
    main()
