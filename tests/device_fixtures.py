"""Read the two built-in uptime packages without extracting or executing files."""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tarfile


def payloads(center, source):
    data = {'memcheck-1.0': (center/'docs/plugins/memcheck.sh').read_bytes(),
            'memcheck-1.1': (center/'docs/plugins/memcheck-1.1.sh').read_bytes()}
    encoded = re.findall(r"version==='(1\.[01])'\?'([^']+)'", source)
    if sorted(v for v, _ in encoded) != ['1.0', '1.1']:
        raise ValueError("expected exactly two uptime archives")
    for version, text in encoded:
        raw = base64.b64decode(text, validate=True)
        with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as archive:
            if archive.getnames() != ['manifest.json', 'payload'] or not all(
                    item.isfile() and item.size <= 1024 for item in archive):
                raise ValueError("unexpected uptime archive members")
            meta = json.load(archive.extractfile('manifest.json'))
            script = archive.extractfile('payload').read()
            if (meta['id'], meta['version'], meta['size'], meta['sha256']) != (
                    'uptime', version, len(script), hashlib.sha256(script).hexdigest()):
                raise ValueError("incorrect uptime manifest")
            data['uptime-' + version] = script
    if {key: hashlib.sha256(value).hexdigest() for key, value in data.items()} != {
        'memcheck-1.0': 'd3a771363778d761c7aa42314a3009420bc851a63c51c214c8b9e3bd0b82b100',
        'memcheck-1.1': '737a4a9506cd3513fbbf94cd7868315fb6f3218aa47e9d14a33b6ecb0edf0d72',
        'uptime-1.0': '35c2222b333e35f17c10d0d50bda953ad5e68857c67c08a6dc22c41c604dc3f1',
        'uptime-1.1': '163daaefe55acfc7cd75b2d28fcd5c3fab84b39d8282b0fed4f5fb184516c8c8',
    }:
        raise ValueError("unexpected plugin bytes")
    return data


if __name__ == '__main__':
    center, dest = map(Path, sys.argv[1:])
    dest.mkdir()
    for name, script in payloads(center, (center/'src/bundle.js').read_text()).items():
        (dest/name).write_bytes(script)
