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
EXE = Reference(
    "Rescue_2103/Rescue.exe", 1834959,
    "42addb742d88afbdac8fe60b74a7820a6bcf0d9da763ef88cd1fa971e8916c6e",
)
LOCAL_BUILDS = {
    "b9603d6127f8a2b320cc22d41f2f764af77bd346f74b20a6e2ea2768e8b23968": "1f81f78 标准版离线样本",
    "c34a616a8f16fc5d9a3b8200e0fb8be536cf1f41cfea7a2ab131f66e42940e5c": "c69c72d 标准版离线样本",
    "c59e3aeed3e46eaa17e7590c79ca76ac61061e40955f70966166c56a07c8b3e1": "2932ee0 标准版离线样本",
    "f41943dae16ddad209a3837ec2088dd69f33c89faf0acc11dac3fb12e81fb4cf": "15ca00e 标准版离线样本",
    "b72a21348294138c9cd06bc5c48e62d3712cacbe1ebd7fe37393ff6ae2b6faa6": "7b50571 标准版离线样本",
    "ff77fa20e98fb6519dd4b8628cc9a3121935d29a865f4e818a653a24e149cfb7": "73e6738 标准版离线样本",
    "2bbf73505408e5bc18fdb2854ba1a8375e8b1068d9ad46a0a8f32222e6a71099": "dc300c3 标准版离线样本",
    "dace53e61d78e6f2dbf7cc684740ea34a563fb175d1ab3d28fa0a89ed3da5887": "37df9ab 标准版离线样本",
    "c62d6a6795db937383491c1a38b7f3dd25574e66e2e68798e3a2f5109828ad95": "e4ed165 标准版离线样本",
    "a3177ba6be74e97330474fe95f9ec8c1a20f529fd20f7ee6989033cba814ff16": "056e0aa 标准版离线样本",
    "a8bf474b2671d6201a88315fd5e6c3dbc17189a6e4627e786b8f7305067e9b95": "131e297 标准版离线样本",
    "d01df7cd6fe80a62a39184e7c2bc12a65f141c5f206ced05c355d82f6da63721": "70786f5 标准版离线样本",
    "137a9e1a929cdb92967c89c8f1f73148bb31d6c7792cc740591b782f6200ecd0": "152620d 标准版离线样本",
    "62076774697fc2233843cf46f52108d2b3c6469745ceb66c08a094b0bd979f1f": "1f81f78 紧凑版离线样本",
    "47e89c7c95b7bd93ff8dbb37f68e02ec43fbf143904e694e3cb706b78ad389fd": "c69c72d 紧凑版离线样本",
    "b1421a99bede2d95ae18a907ce59c633d306f0914cc1cf8116fc1abb7d7d4d8f": "2932ee0 紧凑版离线样本",
    "31dce780bd9ebe8af3f675fb8a6679a8d207d74d2fe72ca1e9c51e849b0085c8": "15ca00e 紧凑版离线样本",
    "4e454d06cab26a1f77530f5df7057ede7c6187124ed2f55fb5b6804dd546b67e": "7b50571 紧凑版离线样本",
    "290c3446f1d08c79a4b51cbb3ee12c2475aab60ec605668c7d67b2cecc143741": "73e6738 紧凑版离线样本",
    "0a000783ea2023662d3fa303584da29babd79495594f811f5e6ab363d4d367c8": "dc300c3 紧凑版离线样本",
    "1377b39a9d3294ec43ced9ae3a64033fe03c239290b6a5fed10f4a6314b1411c": "37df9ab 紧凑版离线样本",
    "1c8533ca4bc9e4157bc6222ed14cf5936ca915df724ac974b5af54683a20c132": "e4ed165 紧凑版离线样本",
    "6d05a258c353813d735a6146ee34e95a717836bb1159ba0bce4564a917375153": "056e0aa 紧凑版离线样本",
    "8cd8576b6835ea78d6de87b6b00e9aa4c3708e3aed43d243d8b8ebe54509c4fd": "131e297 紧凑版离线样本",
    "be082698b44deeed0ca14c92c9c7cd54407312e11f179acb217264d3d90caf48": "70786f5 紧凑版离线样本",
    "14e2f4af8f9cfcdc96c60b64f48775293d6cfffe3c9706b566ac6f7da6f7670f": "152620d 紧凑版离线样本",
    "a6f182fffb9e7c04f48da53cb5faa3128ae87d5dd5a9efc7db93482a57750372": "1f81f78 标准关闭 UU版离线样本",
    "99e5583e32fca196af459941740030751fcd74a814444dc267f6ede1a40d927c": "c69c72d 标准关闭 UU版离线样本",
    "56da6a3fc60fe23b67440707205d58c1d0dd1279157a60e6f3ead3562c636792": "2932ee0 标准关闭 UU版离线样本",
    "48b09e18cdf660d768177bcabc7f29e9fb50cfbdd91d6122af6942c29924e12d": "15ca00e 标准关闭 UU版离线样本",
    "b7cf1fc086c7413f6a3ccee4ad616f8852a3747a39806321ed366649e1836496": "7b50571 标准关闭 UU版离线样本",
    "9b1f58b588ed78891e6f4203c8312ddd087a97105db04104c5459d9272d7b52e": "73e6738 标准关闭 UU版离线样本",
    "893b19d43ef042cfe88221a942be0641b3ef10ea2ecdf852c8d23bea0e1a61d4": "dc300c3 标准关闭 UU版离线样本",
    "f34e76d2fdc03891081102614497d8d8f823c3eaaf5a675cdeacab86e3a2b5a2": "37df9ab 标准关闭 UU版离线样本",
    "ed5879a20244a1ce54e1bcb998feb374020e703be77c219572192edee9d396df": "e4ed165 标准关闭 UU版离线样本",
    "0fe537d40aed51c4172f85cbc2139baaaae4ea04c3dd2c1e57d1f17fb7984f3d": "056e0aa 标准关闭 UU版离线样本",
    "1dea34d1a15a29550d991ad6445159529a500107f5388fa91e1d9e78f87555a5": "131e297 标准关闭 UU版离线样本",
    "43edc9da2230e59e863bf9f02a83562af81a265a7c91ca70f31b57e1f0f692c1": "70786f5 标准关闭 UU版离线样本",
    "bce124ba77dc06087350cbb10fed04cad9b2bf828924cd960eac614d186fca16": "152620d 标准关闭 UU版离线样本",
    "bc3d71478d7fc7067c8017cd6bf6f700a09c58d506c0c962c3e72a28ab9e9297": "1f81f78 紧凑关闭 UU版离线样本",
    "46780a46e955818edd865a5da8827f370d80f67483572322b627ac10a88e5c95": "c69c72d 紧凑关闭 UU版离线样本",
    "eb76df0acd9af4da338031eab3092af73c7f7102aafe7b94ef9120fd66cf3e60": "2932ee0 紧凑关闭 UU版离线样本",
    "7b10c8a0ba0bed3c12b58d120fbb966214e94fbe1df4bc9b0bca19e030c5a667": "15ca00e 紧凑关闭 UU版离线样本",
    "1d83572ac0cf825f3713184881930a826ca1fc407e395b51052c43f9ec779f96": "7b50571 紧凑关闭 UU版离线样本",
    "38e186593dbd43e65f855dc176be0ae939fe4d9c2681a82a68a9e0851ee6d4f9": "73e6738 紧凑关闭 UU版离线样本",
    "f19835315599de0fbba0c50bbe1fb6916e1082de782d14d19460ec58dab4c237": "dc300c3 紧凑关闭 UU版离线样本",
    "9c627712485fda25f280fa9d7f51a66988f06d6e2d2db22d2913ba482641a42a": "37df9ab 紧凑关闭 UU版离线样本",
    "d98287592f7eb6c3e7037d757d3bd5c7bb2df97dfce8a12502f2412cfeddf42c": "e4ed165 紧凑关闭 UU版离线样本",
    "5dd6eb0b1936546d904b06dd7f382f696e487c22eb3fe3aa476e450c6b1d0dec": "056e0aa 紧凑关闭 UU版离线样本",
    "f7b9eb6bc143b6451ce9d2b3e3d68cf0605134426cf6b7f03a2735422f63361f": "131e297 紧凑关闭 UU版离线样本",
    "3e72014ab11cfeb21bd5adcb5321bcfd069d7c1464f34a7793e47a4e26e3b40b": "70786f5 紧凑关闭 UU版离线样本",
    "d6a4ea3ce220bf076aaecf834be72cf8a92e83089f7641e8fb2ef8dd795a2dd8": "152620d 紧凑关闭 UU版离线样本",
    "18959fe7fa70c6b5d4bc977f5bb9b841cb3b74005fab62405e7f1fda3b6f1678": "1aace1b 标准版离线样本",
    "521732df1fb28ad5202c0c58803d119c3def79670256280b3a1ebd4f578ef0bf": "1aace1b 紧凑版离线样本",
    "5ce96c5ca25f38fbd1df5e399875df11c3ecdcd43268982e212b4025611ff7cf": "1aace1b 标准关闭 UU版离线样本",
    "a1d18c7bcd1da82b1479fbcd7771eb0a4d9a2e903c91fa2dca464b674ee61743": "1aace1b 紧凑关闭 UU版离线样本",
    "c590ce6849de7b559a7c28050b19e3b249b56845b1b2841a391a91c2017b2b43": "ae5c46a 标准版离线样本",
    "580461d1a7da988a0f7a0f27ea794c4372eeddd2edeb7fe1ba8a8e03bb712698": "ae5c46a 紧凑版离线样本",
    "59f66c115061567251c90b61432824ddd0d16d675821aa1c0614926e32f5b2d3": "ae5c46a 标准关闭 UU版离线样本",
    "59427f31e5278ab754bcbab8123782d981cc57e71a755e7c1692d275c31d757b": "ae5c46a 紧凑关闭 UU版离线样本",
    "d8258b62f8f1d131f5dd066c0cc44f00f7c62c00245c8b3ab45b81580a9b05c1": "1e5805c 标准版离线样本",
    "357829fc84cc360b4279cdfcce23be1de43b178c31555beaf43dc2ab6b791419": "1e5805c 紧凑版离线样本",
    "8b60a352dded5d0b60c5ee36724f393c3a6f0d24d778261e5afdbdab45f4af87": "1e5805c 标准关闭 UU版离线样本",
    "866641687887765bcc27943b1969e39d4414e4d772fa6c4c0971baf06a1bf0a9": "1e5805c 紧凑关闭 UU版离线样本",
    "ad6d050c6b7e6711a507390d33569ef7341c2e5379352f7ce6b0f59245af6b90": "458d87d 标准版离线样本",
    "1c808616ee20655ff7e14f8b5349d1cfe0b225d6eddb8c4d71cf6a1ae7b1ddce": "458d87d 紧凑版离线样本",
    "b66d37596c56395336b2282dac6db607849430e44e2f92e2137ddb90c6358a7e": "458d87d 标准关闭 UU版离线样本",
    "7593739db971402f52b36de3ef9e87395c7f4219b75b63b814dd695a05dc5e86": "458d87d 紧凑关闭 UU版离线样本",
    "4ba9a9ad5bd6f2a550e5b0d47ed104ac83590dc54814f2b5cc82de7ebb616293": "本地 GPL 基线",
    "a242ea24ec52a302bc07baee032ca4f60f7033dfd2cd75e2caac956a44704f07": "4da7181 标准版离线样本",
    "6bc23b4cf2e957f18afc1504a226419eff116b478e06792681f742e05ed816ae": "4da7181 紧凑版离线样本",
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
    if expected == FIRMWARE:
        names, member = [TRX.name], TRX
    elif expected == RESCUE:
        names, member = ["Rescue_2103/", EXE.name], EXE
    else:
        return
    stream.seek(0)
    with zipfile.ZipFile(stream) as archive:
        if archive.namelist() != names:
            raise ValueError("压缩包内容与原厂清单不符")
        with archive.open(member.name) as data:
            verify(data, member)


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
    parser.add_argument("--exe", help="额外核验已解压的 Rescue.exe，不运行程序")
    args = parser.parse_args(argv)
    checks = [(args.firmware, FIRMWARE), (args.rescue, RESCUE)]
    if args.trx is not None:
        checks.append((args.trx, TRX))
    if args.exe is not None:
        checks.append((args.exe, EXE))
    for path, expected in checks:
        try:
            with open(path, "rb", opener=open_regular) as stream:
                verify_package(stream, expected)
        except (OSError, ValueError, zipfile.BadZipFile, EOFError, zlib.error) as exc:
            message = exc.strerror if isinstance(exc, OSError) else str(exc)
            print(f"拒绝核验 {expected.name}，{message}", file=sys.stderr)
            return 1
        print(f"通过 {expected.name}  {expected.digest}")
        if expected in (FIRMWARE, RESCUE):
            member = TRX if expected == FIRMWARE else EXE
            print(f"通过压缩包内 {member.name}  {member.digest}")
    print("所选文件与记录一致。尚未验证设备接受性或实机恢复。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
