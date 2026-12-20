#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
base=/work/src/asuswrt/release/src-mtk-7988_7990
volume=${GS7_VOLUME:-gs7-58624-validation}
[[ $volume =~ ^gs7-[a-z0-9-]+$ ]] || { echo "Invalid GS7_VOLUME" >&2; exit 1; }
pin=$(git ls-files -s -- center | awk '$1=="160000"{print $2}')
if [[ -z $pin || ! -f center/src/native.sh || $(git -C center rev-parse HEAD) != "$pin" || -n $(git -C center status --porcelain) ]]; then
 echo "Expected clean center submodule at $pin. Check git submodule status." >&2
 exit 1
fi
sha=${GS7_BASE_SHA256:-f76dcde5210adc68449bb9b0cd7df52acad310a3806524c291787c52fed7b8dc}
[[ $sha =~ ^[a-f0-9]{64}$ ]] || { echo "Invalid GS7_BASE_SHA256" >&2; exit 1; }
docker volume inspect "$volume" >/dev/null
uu=${GS7_UU:-stock}
[[ $uu == stock || $uu == off ]] || { echo "Invalid GS7_UU" >&2; exit 1; }
profile=${GS7_PROFILE:-standard}
[[ $profile == standard || $profile == compact ]] || { echo "Invalid GS7_PROFILE" >&2; exit 1; }
out="out/$volume"
if [[ $profile == compact ]]; then out="$out/compact"; fi
if [[ $uu == off ]]; then out="$out/uu-off"; fi
mkdir -p "$out"
stage=$(mktemp -d "$PWD/$out/stage.XXXXXX")
trap 'rm -rf "$stage"' EXIT
opts=(--rm --network none --cap-drop=ALL --security-opt=no-new-privileges --cpus=6 --memory=5g -v "$volume:/work:ro" -v "$PWD/center/src:/src:ro" -v "$stage:/build" -w "$base")
# Validate the selected upstream build before linking anything.
docker run "${opts[@]}" -e EXPECTED="$sha" gs7-58624:audit bash -ec '
echo "$EXPECTED  image/GS7.trx" | sha256sum -c -
test -s router/aarch64-musl/target.image
test -s linux/linux-5.4.x/arch/arm64/boot/dts/mediatek/mt7988d-GS7.dtb
'
docker run --platform linux/amd64 "${opts[@]}" -v "$PWD/center/tools/ddns_install.c:/ddns_install.c:ro" -v "$PWD/center/tools/volume_probe.c:/volume_probe.c:ro" -e STAGING_DIR=/opt/openwrt-gcc840_musl.aarch64 gs7-58624:deps bash /src/native.sh >"$out/native.log" 2>&1
if [[ $uu == off ]]; then
 docker run --platform linux/amd64 "${opts[@]}" -v "$PWD/tools/uu_off.py:/uu_off.py:ro" -e STAGING_DIR=/opt/openwrt-gcc840_musl.aarch64 gs7-58624:deps python3 -B /uu_off.py native >>"$out/native.log" 2>&1
fi
docker run "${opts[@]}" -e GS7_UU="$uu" -v "$PWD/tools/uu_off.py:/uu_off.py:ro" -v "$PWD/tools/compact_rootfs.py:/compact_rootfs.py:ro" -e PROFILE="$profile" gs7-58624:audit bash -ec '

cd router/aarch64-musl
unsquashfs -no-progress -processors 4 -d /tmp/root target.image
if [ "$GS7_UU" = off ]; then python3 -B /uu_off.py apply; fi
install -m 0500 /build/httpd /tmp/root/usr/sbin/httpd
install -m 0500 /build/gs7-ddns-install /tmp/root/usr/sbin/gs7-ddns-install
install -m 0500 /build/gs7-volume /tmp/root/usr/sbin/gs7-volume
python3 /src/integrate.py /tmp/root/www
cp /tmp/root/www/GS7_Center.asp /build/
cp /tmp/root/www/require/modules/menuTree.js /build/
cp /tmp/root/www/index_style.css /build/
if [ "$GS7_UU" = off ]; then
 cp /tmp/root/www/GameDashboard.asp /tmp/root/www/state.js /tmp/root/www/css/triLvGameAcceleration.css /build/
fi
if [ "$PROFILE" = compact ]; then
 python3 -B /compact_rootfs.py /tmp/root /build/root.sqfs --profile compact
else
 mksquashfs /tmp/root /build/root.sqfs -noappend -all-root -no-xattrs -nopad -comp xz -b 131072 -processors 6 -no-progress
fi
'
docker run --platform linux/amd64 "${opts[@]}" gs7-58624:deps bash -ec '
sed "s|/work/[^\"]*/target.image|/build/root.sqfs|" image/gs7.its >/build/gs7.its
grep -q /build/root.sqfs /build/gs7.its
asustools/mkimage -f /build/gs7.its /build/center.img
cat image/tail_info >>/build/center.img
asustools/mkimage -A arm64 -O linux -T kernel -C lzma -a 48080000 -e 48080000 -n GS7 -V 3.0 0.6 102 58624 0 0 0 0 0 0 -d /build/center.img /build/center.trx
'
docker run "${opts[@]}" -e GS7_UU="$uu" -v "$PWD/center/src/verify-image.py:/check.py:ro" gs7-58624:audit bash -ec '
python3 /check.py /build/center.trx
cmp /tmp/0 router/aarch64-musl/zImage.img
cmp /tmp/1 linux/linux-5.4.x/arch/arm64/boot/dts/mediatek/mt7988d-GS7.dtb
cmp /tmp/root/www/GS7_Center.asp /build/GS7_Center.asp
cmp /tmp/root/www/require/modules/menuTree.js /build/menuTree.js
unsquashfs -no-progress -processors 4 -d /tmp/old router/aarch64-musl/target.image
python3 /src/compare.py
'
cp "$stage/GS7_Center.asp" "$stage/menuTree.js" "$stage/index_style.css" "$out/"
name="GS7-58624-center-${pin:0:12}-OFFLINE-ONLY.trx"
if [[ $profile == compact ]]; then name="${name%.trx}-compact.trx"; fi
if [[ $uu == off ]]; then name="${name%.trx}-uu-off.trx"; fi
cp "$stage/center.trx" "$out/$name"
(cd "$out" && shasum -a 256 "$name" >SHA256SUMS && shasum -a 256 -c SHA256SUMS)
{
 printf 'firmware_commit=%s\nvolume=%s\n' "$(git rev-parse HEAD)" "$volume"
 printf 'model=GS7\nbase=3.0.0.6.102_58624\nbase_sha256=%s\ncenter_commit=%s\n' "$sha" "$pin"
 printf 'profile=%s\nuu=%s\n' "$profile" "$uu"
 if [[ $uu == off ]]; then printf 'uu_script_sha256=%s\n' "$(shasum -a 256 tools/uu_off.py | cut -d' ' -f1)"; fi
 printf 'build_script_sha256=%s\n' "$(shasum -a 256 build.sh | cut -d' ' -f1)"
 docker image inspect --format '{{.Id}}' gs7-58624:deps gs7-58624:audit
 cat "$out/SHA256SUMS"
} >"$out/build-record.txt"
