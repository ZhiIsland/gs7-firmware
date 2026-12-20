"""Offline worksheet bound to one verified local build. Never operate a device."""
import argparse
import datetime
import os
from pathlib import Path
import re
from batch_report import VARIANTS, read_batch, require

ORDER = ('M01', 'M02', 'M03', 'M04', 'M05', 'M06', 'M07', 'M08', 'M09',
         'M10', 'M11', 'M13', 'M14', 'M15', 'M12')
NAMES = ('原厂恢复演练', '无盘冷启动与联网', '原厂登录和独立菜单', '压缩包安装与卸载',
         '异常中断和回退', '市场与离线使用', '外置存储缺失', '虚拟内存与内置空间',
         '动态域名更新和恢复', '兼容性核对', '性能及长时间稳定性', '插件运行和升级',
         '外置副本和设置恢复', '候选功能逐项核对', '整机复验和回退')
STATUS = ('待测', '通过', '失败', '阻塞', '不适用')


def header(batch, variant):
    (firmware, center, base, script), images = read_batch(batch)
    size, digest = images[variant]
    return f"""# GS7 标准版实机验收记录 · {VARIANTS[variant]}

原厂基线 3.0.0.6.102_58624，原厂构建摘要 `{base}`
固件 `{firmware}`，中心 `{center}`
构建脚本摘要 `{script}`
本地离线样本 {size} 字节，SHA-256 `{digest}`

此单不代表已验收或允许刷写。先核对型号、恢复条件和厂商支持范围。操作由机主负责。
按[本批逐项要求](https://github.com/ZhiIsland/gs7-center/blob/{center}/handbook/planning/pending-manual-tests.md)验收，M12 最后填写。
结果限待测、通过、失败、阻塞、不适用。已处理的项目填写日期和脱敏证据编号，不适用需另附理由。
私有材料另存，不记录口令、令牌、地址、序列号或完整日志。

| 编号 | 检查内容 | 结果 | 日期 YYYY-MM-DD | 私有证据编号 |
|---|---|---|---|---|
"""


def template(batch, variant):
    return header(batch, variant) + ''.join(f'| {i} | {name} | 待测 |  |  |\n'
                                            for i, name in zip(ORDER, NAMES))


def review(batch, variant, content):
    prefix = header(batch, variant)
    require(content.startswith(prefix), '记录与批次、版本或表头不匹配')
    rows = content[len(prefix):].splitlines()
    require(len(rows) == len(ORDER), '记录行数不完整')
    pending = []
    passed = {}
    for code, name, line in zip(ORDER, NAMES, rows):
        cells = [item.strip() for item in line.split('|')]
        require(len(cells) == 7 and cells[:3] == ['', code, name] and not cells[-1],
                code + ' 行格式或顺序异常')
        state, date, ref = cells[3:6]
        require(state in STATUS, code + ' 结果无效')
        if code in ('M01', 'M02', 'M03', 'M12'):
            require(state != '不适用', code + ' 为整机复验的基础项目')
        if state == '待测':
            require(not date and not ref, code + ' 待测行应留空')
        else:
            require(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', date) and
                    re.fullmatch(r'[A-Za-z0-9_-]{1,48}', ref), code + ' 缺少有效日期或证据编号')
            try:
                datetime.date.fromisoformat(date)
            except ValueError:
                raise ValueError(code + ' 日期无效') from None
        if state != '通过':
            pending.append(code + ' ' + state)
            continue
        if code == 'M12':
            require(all(item.endswith(' 不适用') for item in pending), '前序项目尚需复核，不能把整机标为通过')
            prerequisites = tuple(passed)
        elif code == 'M01':
            prerequisites = ()
        elif code in ('M02', 'M03'):
            prerequisites = ('M01',)
        else:
            prerequisites = ('M02', 'M03')
        for prior in prerequisites:
            require(prior in passed, code + ' 通过前需先通过 ' + prior)
            require(date >= passed[prior], code + ' 通过日期早于 ' + prior)
        passed[code] = date
    return pending


def main():
    cli = argparse.ArgumentParser(description='生成或复核本地实机记录，不连接路由器。')
    cli.add_argument('batch', type=Path)
    cli.add_argument('variant', choices=VARIANTS)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--new', type=Path)
    mode.add_argument('--check', type=Path)
    args = cli.parse_args()
    try:
        if args.new:
            text = template(args.batch, args.variant)
            with open(args.new, 'x', encoding='utf8', opener=lambda path, flags: os.open(path, flags, 0o600)) as out:
                out.write(text)
            print('已建立私有记录，15 项均待测。')
            return 0
        path = args.check
        require(not path.is_symlink() and path.is_file() and path.stat().st_size <= 16384,
                '请选择本地普通记录文件')
        pending = review(args.batch, args.variant, path.read_text(encoding='utf8'))
        print('需复核 ' + '、'.join(pending) if pending else '记录字段齐全。')
        print('仅核对本地文件和填写情况，证据真实性、适用性和分发许可仍需人工审核。')
        return int(bool(pending))
    except (ValueError, OSError) as exc:
        cli.error(str(exc) if type(exc) is ValueError else '无法读写记录或批次。请检查文件、权限和目标是否已存在。')


if __name__ == '__main__':
    raise SystemExit(main())
