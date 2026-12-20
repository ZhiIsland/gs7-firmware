"""P9-03. Compare startup paths of the 1aace1b samples, stock and GPL baseline."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from check_delivery import identify, SAMPLES, TRX
from compare_builds import digest, inspect, inventory, tool
from service_boundary import ENTRIES, HELPERS, boundary, changes, closure, scripts
from uu_off import PROGRAMS

BASE_SHA = 'd7159150d4abac0030f81ef071c8916d5448373ff2a0e22f01f3268d3c2b993a'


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
    for sha, label in SAMPLES.items():
        off = '关闭 UU' in label

        def sample(root, tree):
            audit(root, tree)
            boundary(base, tree, off, PROGRAMS)
            for _, _, key, _, _ in PROGRAMS.values():
                if (b'exec_uu' in (root / key).read_bytes()) == off:
                    raise ValueError('unexpected UU command marker')
            graph = closure(root, ENTRIES + HELPERS)
            print(label, len(graph), 'programs/libraries with helpers',
                  'system changes', sorted(p for p in changes(base, tree) if not p.startswith('www/')))

        inspect(files[sha], sample)
    print('PASS static checks only. No boot, USB mount or network test.')


if __name__ == '__main__':
    main(Path(sys.argv[1]), [Path(x) for x in sys.argv[2:]])
