"""Offline P1-04 comparison only. Never install, extract to disk, or run archive code."""
import argparse
import hashlib
from pathlib import Path
import tarfile

SMART = (9216268, '29dcd8154ea8a21d33ae027bdbe4914dfda17114693fb99d7f686761c12e2bee',
         'smartdns/usr/local/lib/smartdns/lib/')
CROSS = (108096828, 'c909817856d6ceda86aa510894fa3527eac7989f0ef6e87b5721c58737a06c38',
         'aarch64-linux-musl-cross/aarch64-linux-musl/lib/')
SIZES = {'libc.so': 937808, 'libgcc_s.so.1': 452640}


def libraries(path, reference):
    size, digest, prefix = reference
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        raise ValueError('文件类型或长度不匹配')
    result = {}
    with path.open('rb') as source:
        checksum = hashlib.sha256()
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            checksum.update(chunk)
        if checksum.hexdigest() != digest:
            raise ValueError('归档摘要不匹配')
        source.seek(0)
        with tarfile.open(fileobj=source, mode='r:gz') as archive:
            for entry in archive:
                if not entry.name.startswith(prefix):
                    continue
                name = entry.name[len(prefix):]
                if name not in SIZES:
                    continue
                if name in result or not entry.isfile() or entry.size != SIZES[name]:
                    raise ValueError('运行库条目异常')
                result[name] = archive.extractfile(entry).read()
                if len(result[name]) != entry.size:
                    raise ValueError('运行库读取不完整')
    if result.keys() != SIZES.keys():
        raise ValueError('运行库缺失')
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('smartdns', type=Path)
    cli.add_argument('toolchain', type=Path)
    args = cli.parse_args()
    try:
        smart = libraries(args.smartdns, SMART)
        cross = libraries(args.toolchain, CROSS)
        if smart != cross:
            raise ValueError('运行库内容不同')
    except (OSError, ValueError, tarfile.TarError, EOFError) as err:
        cli.error(str(err) if isinstance(err, ValueError) else '本地归档读取失败')
    for name, data in smart.items():
        print(name, len(data), hashlib.sha256(data).hexdigest())
    print('两份归档中的运行库逐字节一致。尚未验证对应源码、构建方式或再分发许可。')


if __name__ == '__main__':
    main()
