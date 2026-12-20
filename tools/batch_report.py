"""Check local four-variant build records and print a reviewable Markdown summary."""
import argparse
from hashlib import sha256
from pathlib import Path
import re

VARIANTS = {
    'standard-stock': '标准保留 UU', 'compact-stock': '紧凑保留 UU',
    'standard-off': '标准关闭 UU', 'compact-off': '紧凑关闭 UU',
}
INPUTS = ('firmware_commit', 'center_commit', 'base_sha256', 'build_script_sha256')
LIMIT = 570 * 124 * 1024


def require(ok, label):
    if not ok:
        raise ValueError(label)


def regular(path):
    require(not path.is_symlink() and path.is_file(), '缺少普通文件 ' + path.name)
    return path


def read_batch(root):
    require(root.is_dir() and not root.is_symlink(), '请选择本地批次目录')
    rows = {}
    inputs = None
    images = set()
    for variant in VARIANTS:
        profile, uu = variant.split('-')
        folder = root / variant
        require(folder.is_dir() and not folder.is_symlink(), '缺失版本 ' + variant)
        lines = regular(folder / 'build-record.txt').read_text().splitlines()
        fields = {}
        for line in lines:
            if '=' not in line:
                continue
            name, value = line.split('=', 1)
            require(name not in fields, '记录字段重复')
            fields[name] = value
        for name, value in [('model', 'GS7'), ('base', '3.0.0.6.102_58624'),
                            ('profile', profile), ('uu', uu)]:
            require(fields.get(name) == value, variant + ' 的版本标识不符')
        current = tuple(fields.get(key, '') for key in INPUTS)
        for value, length in zip(current, (40, 40, 64, 64)):
            require(re.fullmatch('[0-9a-f]{%d}' % length, value), '提交号或摘要无效')
        require(inputs is None or inputs == current, '不同批次的构建记录不能混用')
        inputs = current
        name = f'GS7-58624-center-{current[1][:12]}-OFFLINE-ONLY'
        name += ('-compact' if profile == 'compact' else '') + ('-uu-off' if uu == 'off' else '') + '.trx'
        image = regular(folder / name)
        require(list(folder.glob('*.trx')) == [image], '目录包含多余镜像')
        size = image.stat().st_size
        require(0 < size < LIMIT, '镜像大小超出范围')
        digest = sha256()
        with image.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        checksum = digest.hexdigest()
        require(checksum not in images, '镜像重复')
        images.add(checksum)
        expected = checksum + '  ' + name
        require(lines[-1] == expected and
                regular(folder / 'SHA256SUMS').read_text().splitlines() == [expected],
                '文件与两份摘要记录不一致')
        rows[variant] = (size, checksum)
    return inputs, rows


def report(batch, previous=None):
    inputs, rows = read_batch(batch)
    firmware, center = inputs[:2]
    if previous:
        other, reference = read_batch(previous)
        require(inputs[2] == other[2], '不能跨原厂基线比较体积')
        change = '较 ' + other[1][:7] + ' 同版变化'
    else:
        change = '较标准保留 UU 变化'
    output = [f'固件 `{firmware}` 固定中心 `{center}`，原厂基线 SHA-256 为 `{inputs[2]}`。',
              '', f'| 选择 | 字节 | {change} | SHA-256 |', '|---|---:|---:|---|']
    for version, (size, digest) in rows.items():
        delta = size - (reference[version][0] if previous else rows['standard-stock'][0])
        output.append(f'| {VARIANTS[version]} | {size:,} | {delta:+,} | `{digest}` |')
    return '\n'.join(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch', type=Path)
    parser.add_argument('--previous', type=Path)
    args = parser.parse_args()
    try:
        print(report(args.batch, args.previous))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
