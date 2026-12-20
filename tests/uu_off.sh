#!/usr/bin/env bash
# P9-03. Never run vendor binaries or write to the trusted stock volume.
set -euo pipefail
cd "$(dirname "$0")/.."
volume=${GS7_VOLUME:-gs7-58624-p1-01}
[[ $volume =~ ^gs7-[a-z0-9-]+$ ]] || exit 1
docker volume inspect "$volume" >/dev/null
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
base=/work/src/asuswrt/release/src-mtk-7988_7990
opts=(--rm --pull=never --network=none --cap-drop=ALL --security-opt=no-new-privileges
      --read-only --tmpfs /tmp:rw,nosuid,nodev,size=1g --memory=3g --cpus=4
      -v "$volume:/work:ro" -v "$PWD/tools/uu_off.py:/uu_off.py:ro" -w "$base")
docker run --platform linux/amd64 "${opts[@]}" -v "$scratch:/build" \
    -e STAGING_DIR=/opt/openwrt-gcc840_musl.aarch64 gs7-58624:deps \
    python3 -B /uu_off.py native
docker run -i "${opts[@]}" -v "$scratch:/build:ro" \
    -v "$PWD/tools/compact_rootfs.py:/compact_rootfs.py:ro" gs7-58624:audit python3 -B - <<'PY'
import hashlib
from pathlib import Path
import sys
sys.path.insert(0, '/')
import compact_rootfs as fs
import uu_off

image = Path('router/aarch64-musl/target.image')
assert hashlib.sha256(image.read_bytes()).hexdigest() == 'd7159150d4abac0030f81ef071c8916d5448373ff2a0e22f01f3268d3c2b993a'
root = Path('/tmp/root')
fs.unpack(image, root)
stock = fs.manifest(root)
def div_balance(content):
    return content.count(b'<div ')+content.count(b'<div>')-content.count(b'</div>')

dashboard = (root / 'www/GameDashboard.asp').read_bytes()
edits = uu_off.changes(root)
assert len(edits) == 10
def reject():
    before = fs.manifest(root)
    try:
        uu_off.apply(root)
    except ValueError:
        fs.compare(before, fs.manifest(root))
        return
    raise AssertionError('unsupported tree was changed')

probe = root / 'www/state.js'
saved = probe.with_suffix('.saved')
probe.rename(saved)
probe.symlink_to(saved)
reject()
probe.unlink()
probe.write_bytes(b'x')
reject()
probe.unlink()
saved.rename(probe)
uu_off.apply(root)
off = fs.manifest(root)
def significant(manifest):
    return {k:v[:3]+v[4:] for k,v in manifest.items()}
a,b = map(significant,(stock,off))
assert {k for k in a.keys()|b.keys() if a.get(k)!=b.get(k)} == {str(p.relative_to(root)) for p in edits}
for path, content in edits.items():
    key = str(path.relative_to(root))
    if content is None:
        assert key not in b
    else:
        assert path.read_bytes()==content and a[key][:3]==b[key][:3]
        if path.suffix=='.asp':
            assert div_balance(content)==div_balance(dashboard)
            assert b'boostKey_field' in content and b'uu_field' not in content
assert b'menu_GameBoost' in (root / 'www/require/modules/menuTree.js').read_bytes()
assert (root / 'usr/lib/libwebapi.so').read_bytes().count(b'is_uu_accel') > 0
reject()
fs.unpack(image,Path('/tmp/restore'))
fs.compare(stock,fs.manifest(Path('/tmp/restore')))
print('PASS opt-out exact changes, path guards and fresh stock restoration')
PY
