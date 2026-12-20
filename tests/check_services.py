"""P9-03. Compare startup paths of one pinned batch, stock and GPL baseline."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from check_delivery import identify, batch_samples, TRX, BATCHES
from compare_builds import digest, inspect, inventory, tool
from service_boundary import ENTRIES, HELPERS, boundary, changes, closure, scripts
from uu_off import PROGRAMS

BASE_SHA = 'd7159150d4abac0030f81ef071c8916d5448373ff2a0e22f01f3268d3c2b993a'


def diagnostics(root, expanded=False):
    page = (root / 'www/GS7_Center.asp').read_bytes()
    service = (root / 'usr/sbin/httpd').read_bytes()
    for text in ('function trafficRates(', 'function mountSpeed(', 'planResultGS', "postCenter('schedule:'",
                 "runDiagnostic(signal,'uptime')", ('uptimeArchive(target)' if expanded else 'uptime-1.0.tar.gz'), 'diagnosticCancel',
                 '/images/New_ui/GT-bg_header_18.png'):
        if text.encode() not in page:
            raise ValueError('missing diagnostics UI: ' + text)
    for token in (b'cancel:memcheck:', b'cancel:uptime:', b'install:uptime', b'poll:uptime:',
                  b'start:uptime', b'"diagnosticCancel":true', b'"traffic":[', b'schedule:',
                  b'schedule_busy', b'ntp_ready'):
        if token not in service:
            raise ValueError('missing diagnostics handler marker')
    if expanded:
        from device_fixtures import payloads
        payloads(Path(__file__).resolve().parents[1] / 'center', page.decode())
        for marker in (b'preferencesOpenGS', b'ddnsBootGS', b'uptimeRepairVersion'):
            if marker not in page:
                raise ValueError('missing settings or upgrade UI')
        for marker in (b'upgrade:uptime', b'repair:uptime', b'rollback:uptime',
                       b'preferences:', b'auto-boot', b'link_internet'):
            if marker not in service:
                raise ValueError('missing service marker ' + repr(marker))
        helper = (root / 'usr/sbin/gs7-ddns-install').read_bytes()
        for marker in (b'auto-boot', b'auto-enable', b'auto-disable', b'auto-status'):
            if marker not in helper:
                raise ValueError('missing auto-start helper operation')
    background = root / 'www/images/New_ui/GT-bg_header_18.png'
    if digest(background.read_bytes()) != 'd01330ebaa02f538028ba5ecceb00bb0ba12cd590108f330520526db0ad44eaa':
        raise ValueError('unexpected speed test asset')
    print('diagnostic markers and speed asset present, page and httpd SHA-256',
          digest(page), digest(service))


def main(image, paths):
    files = identify(paths)
    if not image.is_file() or image.is_symlink() or digest(image.read_bytes()) != BASE_SHA:
        raise ValueError('expected the P1-01 target.image')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / 'root'
        tool('unsquashfs', '-processors', '2', '-no-progress', '-d', root, image)
        base = inventory(root)
        reference = closure(root)
        startup = scripts(root, base)
    config = {p for p in base if p.startswith(('rom/etc/', 'etc_ro/'))}
    print('baseline', len(ENTRIES), 'entries', len(reference), 'programs/libraries',
          len(startup), 'scripts', len(config), 'configuration paths')

    def audit(root, tree):
        if closure(root) != reference:
            raise ValueError('changed core service dependency graph')
        if scripts(root, tree) != startup or startup & changes(base, tree):
            raise ValueError('changed script set, content or permissions')
        if config != {p for p in tree if p.startswith(('rom/etc/', 'etc_ro/'))}:
            raise ValueError('changed configuration inventory')
        if any(tree[p][0] != base[p][0] for p in config | (set(ENTRIES) - reference.keys())):
            raise ValueError('changed default configuration or service link')

    _, official = inspect(files[TRX.digest], audit)
    diff = changes(base, official)
    print('official vs GPL, different service files', sorted(diff & reference.keys()),
          'different configuration permissions/owners', sorted(diff & config))
    for sha, label in batch_samples(files).items():
        off = '关闭 UU' in label
        # Build order is cumulative. New batches retain all previous checks.
        pins = tuple(BATCHES)
        enabled = pins[:pins.index(label.split()[0]) + 1]

        def sample(root, tree):
            audit(root, tree)
            if '152620d' in enabled:
                diagnostics(root, not label.startswith('152620d '))
            if '131e297' in enabled:
                page = (root / 'www/GS7_Center.asp').read_text()
                for marker in ('memManageGS', 'memDetailGS', 'function memoryDetails(', '显示设置'):
                    if marker not in page:
                        raise ValueError('missing diagnostic detail action')
            if '056e0aa' in enabled:
                web = (root / 'usr/sbin/httpd').read_bytes()
                helper = (root / 'usr/sbin/gs7-volume').read_bytes()
                if b'"volumeDiagnostics":true' not in web or 'volumeDiagnostic' not in page:
                    raise ValueError('missing USB diagnostics capability')
                for op in ('diag-export', 'diag-run', 'diag-check', 'diag-restore', 'diag-remove'):
                    if op not in page or op.encode() not in helper or op.encode() not in web:
                        raise ValueError('missing USB operation ' + op)
            helpers = HELPERS
            if 'e4ed165' in enabled:
                helpers += ('usr/sbin/gs7-smart-install',)
                if b'"smartInstall":true' not in web or b'sdns:' not in web:
                    raise ValueError('missing local SmartDNS management')
                for marker in ('smartOpenGS', 'smartInstallGS', 'sdns:chunk ', 'sdns:commit '):
                    if marker not in page:
                        raise ValueError('missing SmartDNS UI ' + marker)
                installer = (root / helpers[-1]).read_bytes()
                if b'29dcd8154ea8a21d33ae027bdbe4914dfda17114693fb99d7f686761c12e2bee' not in installer:
                    raise ValueError('wrong upstream SmartDNS archive pin')
            if '37df9ab' in enabled:
                helpers += ('usr/sbin/gs7-smart-service',)
                for marker in (b'"smartTrial":true', b'trial_active', b'pkg.uptime.old', b'pkg.memcheck.old'):
                    if marker not in web:
                        raise ValueError('missing trial or repair ' + repr(marker))
                if 'smartTrialGS' not in page:
                    raise ValueError('missing trial UI')
            if 'dc300c3' in enabled:
                if any(marker not in web for marker in (b'"filterTrial":true', b'filter_active', b'filter_conflict')):
                    raise ValueError('missing filter API')
                if 'filterOpenGS' not in page or 'filterRulesGS' not in page:
                    raise ValueError('missing filter UI')
                if b'filter-status' not in (root / helpers[-1]).read_bytes():
                    raise ValueError('missing filter supervisor')
            if '73e6738' in enabled:
                if b'begin-repair' not in web or 'sdns:begin-repair' not in page:
                    raise ValueError('missing repair API or UI')
                if b'repairable' not in (root / 'usr/sbin/gs7-smart-install').read_bytes():
                    raise ValueError('missing SmartDNS repair')
                if b'startSource' not in web or 'exitReason' not in page:
                    raise ValueError('missing service supervision')
            if '1f81f78' in enabled:
                if b'begin-upgrade' not in web or 'ddns:begin-upgrade' not in page:
                    raise ValueError('missing DDNS upgrade')
                if b'version_no_backup' not in web or b'rollback' not in (root / 'usr/sbin/gs7-ddns-install').read_bytes():
                    raise ValueError('missing DDNS version management')
            if 'c69c72d' in enabled:
                for marker in ('compatibility.json', 'beforeDownload', 'expireOffers'):
                    if marker not in page:
                        raise ValueError('missing market policy ' + marker)
            if '2932ee0' in enabled:
                if page.count('class="marketGridGS"') != 2 or 'marketIconGS' not in page:
                    raise ValueError('missing device or panel grid')
            if '15ca00e' in enabled:
                if 'id="installGS"' in page or 'marketGridGS article:hover' in page or 'marketInfoGS' not in page:
                    raise ValueError('expected icons and names only')
            if '7b50571' in enabled:
                if 'filterDialog.discard()' not in page or 'installed=false;repairable=false;bytes=null;smartUnconfirmed=true' not in page:
                    raise ValueError('missing filter draft or SmartDNS recheck guard')
            boundary(base, tree, off, PROGRAMS, helpers)
            for _, _, key, _, _ in PROGRAMS.values():
                if (b'exec_uu' in (root / key).read_bytes()) == off:
                    raise ValueError('unexpected UU command marker')
            graph = closure(root, ENTRIES + helpers)
            print(label, len(graph), 'programs/libraries with helpers',
                  'system changes', sorted(p for p in changes(base, tree) if not p.startswith('www/')))

        inspect(files[sha], sample)
    print('PASS static checks only. No boot, USB mount or network test.')


if __name__ == '__main__':
    main(Path(sys.argv[1]), [Path(x) for x in sys.argv[2:]])
