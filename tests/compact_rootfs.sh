#!/usr/bin/env bash
# P9. Only the two staged layouts and their temporary readbacks are writable.
set -euo pipefail
cd "$(dirname "$0")/.."
docker volume inspect gs7-58624-validation >/dev/null
docker run --rm -i --pull=never --network=none --read-only --cap-drop=ALL \
  --security-opt=no-new-privileges --cpus=6 --memory=4g --pids-limit=128 \
  --tmpfs /tmp:rw,nosuid,nodev,noexec,size=1g \
  -v gs7-58624-validation:/work:ro \
  -v "$PWD/tools/compact_rootfs.py:/compact_rootfs.py:ro" \
  -w / gs7-58624:audit python3 -B -u - <<'PY'
import hashlib
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
import compact_rootfs as tool

base = Path('/work/src/asuswrt/release/src-mtk-7988_7990/router/aarch64-musl/target.image')
assert hashlib.sha256(base.read_bytes()).hexdigest() == '57e732cf29f6feac416d8d2a873aab226e23fd609d1a7bf04d30fcc9e83068d8'
assert 'Block size 131072' in subprocess.check_output(['unsquashfs', '-s', base], text=True)
work = Path('/tmp')
root = work / 'stock'
tool.unpack(base, root)
original = tool.manifest(root)
profiles = ('standard', 'compact')
for profile in profiles:
    output = work / profile
    subprocess.run([sys.executable, '-B', '/compact_rootfs.py', root, output,
                    '--profile', profile], check=True)
    tool.compare(original, tool.manifest(root))
    summary = subprocess.check_output(['unsquashfs', '-s', output], text=True)
    assert 'Compression xz' in summary and 'Block size 131072' in summary
    assert ('Always-use-fragments option is specified' in summary) == (profile == 'compact')
sizes = [(work / name).stat().st_size for name in profiles]
assert sizes[0] > sizes[1], sizes
print('saved bytes:', sizes[0] - sizes[1])

# Fail closed on collisions, paths inside the source or ambiguous sort inputs.
def reject(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(f'unexpected success: {fn.__name__}')

reject(tool.pack, root, work / 'standard', 'compact')
reject(tool.pack, root, root / 'nested', 'compact')
link = work / 'symlink'
link.symlink_to(work / 'missing')
reject(tool.pack, root, link, 'compact')
assert link.is_symlink() and not (work / 'missing').exists()
reject(tool.sort_order, {'file with spaces': (0o100644,)})
reject(tool.compare, original, dict(original, extra=()))
for key in ('usr/sbin/httpd', 'www/EN.dict'):
    assert key in original
    reject(tool.compare, original, {**original, key: original[key][:4]})
tool.compare(original, tool.manifest(root))
print('PASS collisions, unsafe paths, manifest differences and unchanged input')

# Alternate order to reduce warm-cache and frequency bias. The packer has
# already performed one warmup readback and verified both extracted trees.
samples = {name: [] for name in profiles}
for n in range(4):
    for name in profiles[::1 if n % 2 == 0 else -1]:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'root'
            start = time.monotonic()
            tool.unpack(work / name, target)
            samples[name].append(round((time.monotonic()-start)*1000, 1))
            tool.compare(original, tool.manifest(target))
for name, timings in samples.items():
    print(name, 'unsquashfs ms:', timings, 'median', statistics.median(timings))
PY
