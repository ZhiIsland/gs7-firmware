"""Read-only comparison of one pinned GS7 delivery with official 58624."""
from pathlib import Path
import re
import sys
import tempfile

from kernel_delivery import compare_kernels, unpack
from module_sections import compare_modules
from compare_builds import digest, header, inspect, tool, filesystem_diff

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from check_recovery import LOCAL_BUILDS, TRX
from classify_baselines import module_order

# GS7 branch in uboot-mtk/include/configs/mt7988.h
LIMIT = 570 * 124 * 1024
BATCHES = {pin: {sha: name for sha, name in LOCAL_BUILDS.items() if name.startswith(pin + ' ')}
           for pin in ('1aace1b', '152620d', '70786f5', '131e297', '056e0aa', 'e4ed165', '37df9ab', 'dc300c3', '73e6738', '1f81f78', 'c69c72d', '2932ee0', '15ca00e', '7b50571')}
KERNEL = 'ff4621f159c13961765ef949ba7ebc11beb2cf1a3821ba135304bb97f4954e1a'


def check_size(size):
    if not 0 < size < LIMIT:
        raise ValueError('empty image or no space left in reference volume')


def identify(paths):
    if len(paths) != 5:
        raise ValueError('expected stock and four different samples')
    found = {}
    for path in paths:
        if path.is_symlink() or not path.is_file():
            raise ValueError('expected regular file')
        check_size(path.stat().st_size)
        sha = digest(path.read_bytes())
        if sha in found or (sha != TRX.digest and sha not in LOCAL_BUILDS):
            raise ValueError('unknown or repeated image')
        found[sha] = path
    batch_samples(found)
    return found


def batch_samples(files):
    for samples in BATCHES.values():
        if len(samples) == 4 and set(files) == {TRX.digest, *samples}:
            return samples
    raise ValueError('mixed or unsupported delivery')


def dependencies(data):
    result = {}
    for line in data.decode('ascii').splitlines():
        name, links = line.split(':', 1)
        if not name or name in result:
            raise ValueError('invalid module list')
        result[name] = links.split()
    return result


def order_changes(stock, sample):
    if stock.keys() != sample.keys() or any(sorted(stock[k]) != sorted(sample[k]) for k in stock):
        raise ValueError('module dependencies changed')
    return sorted(k for k in stock if stock[k] != sample[k])


def layout(path):
    fields, fit, tail = header(path.read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        image = Path(tmp) / 'fit'
        image.write_bytes(fit)
        config = '/configurations/config-1'
        refs = tool('fdtget', image, '/configurations', 'default',
                    config, 'kernel', config, 'fdt', config, 'ramdisk').splitlines()
        if refs != [b'config-1', b'kernel-1', b'fdt-1', b'rootfs-1']:
            raise ValueError('unexpected FIT references')
        fields['fit_addresses'] = tool('fdtget', '-t', 'x', image,
                                       '/images/kernel-1', 'load', '/images/kernel-1', 'entry')
        kernel = Path(tmp) / 'kernel.lzma'
        tool('dumpimage', '-T', 'flat_dt', '-p', '0', '-o', kernel, image)
        raw = unpack(kernel.read_bytes())
        root = Path(tmp) / 'root.sqfs'
        tool('dumpimage', '-T', 'flat_dt', '-p', '2', '-o', root, image)

        def read(name):
            return tool('unsquashfs', '-cat', root, 'lib/modules/5.4.281/' + name)

        deps = dependencies(read('modules.dep'))
        if any(module_order(deps).values()):
            raise ValueError('incomplete or incorrectly ordered module prerequisites')
        modules = {}
        for module in ('cfg80211.ko', 'dupvif.ko', 'extra/bled.ko'):
            modules[module] = read(module)
            tags = re.findall(rb'vermagic=([^\0]+)', modules[module])
            if tags != [b'5.4.281 SMP mod_unload aarch64']:
                raise ValueError('unexpected module version')
    keys = ('load', 'entry', 'os', 'arch', 'type', 'compression', 'name_sha256', 'fit_addresses')
    return deps, modules, raw, (tuple(fields[k] for k in keys), digest(tail))


def main(paths):
    files = identify(paths)
    stock = files[TRX.digest]
    stock_deps, stock_modules, stock_kernel, reference = layout(stock)
    print('58624 kernel SHA-256', digest(stock_kernel))
    official, original = inspect(stock)
    print('58624', 'bytes', official['bytes'], 'remaining', LIMIT - official['bytes'])
    for sha, label in batch_samples(files).items():
        path = files[sha]
        record, tree = inspect(path)
        parts = record['components']
        deps, modules, kernel, metadata = layout(path)
        print(label, 'kernel SHA-256', digest(kernel), compare_kernels(stock_kernel, kernel))
        for module, data in modules.items():
            print(module, compare_modules(stock_modules[module], data))
        changes = order_changes(stock_deps, deps)
        if record['sha256'] != sha or metadata != reference:
            raise ValueError('image or boot metadata changed')
        if parts['fdt-1'] != official['components']['fdt-1'] or parts['kernel-1']['sha256'] != KERNEL:
            raise ValueError('unexpected device tree or local kernel')
        diff = filesystem_diff(original, tree)
        changed = sorted(p for p in original.keys() & tree.keys()
                         if original[p][0] != tree[p][0] and p.startswith('lib/modules/'))
        print(label, 'bytes', record['bytes'], 'remaining', LIMIT - record['bytes'],
              {k: v['count'] for k, v in diff.items()}, 'module differences', changed,
              'dependency entries', len(deps), 'order changes', changes)
    print('Offline comparison only. Device acceptance and recovery untested.')


if __name__ == '__main__':
    main([Path(arg) for arg in sys.argv[1:]])
