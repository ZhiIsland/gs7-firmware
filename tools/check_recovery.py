"""Read-only GS7 58624 recovery material checks. See docs/recovery.md."""

import argparse
import hashlib
import os
import stat
import sys
import zipfile
import zlib
from typing import NamedTuple


class Reference(NamedTuple):
    name: str
    size: int
    digest: str


FIRMWARE = Reference(
    "FW_GS7_300610258624.zip", 71997969,
    "f7a2d5f55b8cc6c884aa5b9e17e12759ec7c88b776c2adc37f39e18eee79e90e",
)
RESCUE = Reference(
    "Rescue_2103.zip", 1315130,
    "474e81da30e3ccf419e2ffab27f7c2309017bbf1472ada85bf15c8faa411a30f",
)
TRX = Reference(
    "GS7_3.0.0.6_102_58624-g130c8bd_514-g99923_M7EE.trx", 72010844,
    "82e456c1698a76efe85dc460badb5f0d4bf04cc9f7e0f2e4db24801036c3d653",
)
LOCAL_BUILDS = {
    "f76dcde5210adc68449bb9b0cd7df52acad310a3806524c291787c52fed7b8dc": "本地 GPL 基线",
    "bf640c6508659fbfa44cb5cf63c28bcf06284b6502b330c69814e7790612080f": "改版离线样本",
}


def verify(stream, expected):
    """Hash at most expected.size + 1 bytes. Never trust the supplied basename."""
    digest = hashlib.sha256()
    count = 0
    while count <= expected.size:
        chunk = stream.read(min(1024 * 1024, expected.size + 1 - count))
        if not chunk:
            break
        count += len(chunk)
        digest.update(chunk)
    actual = digest.hexdigest()
    if count <= expected.size and actual in LOCAL_BUILDS:
        raise ValueError(f"识别到{LOCAL_BUILDS[actual]}，禁止用作原厂恢复文件")
    if count != expected.size:
        raise ValueError(f"{expected.name} 大小不匹配，应为 {expected.size} 字节")
    if actual != expected.digest:
        raise ValueError(f"{expected.name} SHA-256 不匹配，请重新核对原厂来源")


def verify_package(stream, expected):
    verify(stream, expected)
    if expected != FIRMWARE:
        return
    stream.seek(0)
    with zipfile.ZipFile(stream) as archive:
        if archive.namelist() != [TRX.name]:
            raise ValueError("固件压缩包内容与原厂清单不符")
        with archive.open(TRX.name) as image:
            verify(image, TRX)


def open_regular(path, flags):
    fd = os.open(path, flags | getattr(os, "O_NONBLOCK", 0))
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("仅接受本地普通文件")
    except BaseException:
        os.close(fd)
        raise
    return fd


def main(argv=None):
    parser = argparse.ArgumentParser(description="只读核验华硕 GS7 标准版 58624 原厂恢复材料")
    parser.add_argument("firmware", help=FIRMWARE.name)
    parser.add_argument("rescue", help=RESCUE.name)
    parser.add_argument("--trx", help="额外核验已解压的待用 TRX 文件")
    args = parser.parse_args(argv)
    checks = [(args.firmware, FIRMWARE), (args.rescue, RESCUE)]
    if args.trx is not None:
        checks.append((args.trx, TRX))
    for path, expected in checks:
        try:
            with open(path, "rb", opener=open_regular) as stream:
                verify_package(stream, expected)
        except (OSError, ValueError, zipfile.BadZipFile, EOFError, zlib.error) as exc:
            message = exc.strerror if isinstance(exc, OSError) else str(exc)
            print(f"拒绝核验 {expected.name}，{message}", file=sys.stderr)
            return 1
        print(f"通过 {expected.name}  {expected.digest}")
        if expected == FIRMWARE:
            print(f"通过压缩包内 {TRX.name}  {TRX.digest}")
    print("所选文件与记录一致。尚未验证设备接受性或实机恢复。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
