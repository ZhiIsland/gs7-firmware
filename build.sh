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
batch=${GS7_BATCH:-single}
[[ $batch == single || $batch == layouts || $batch == all ]] || { echo "Invalid GS7_BATCH" >&2; exit 1; }
if [[ $batch != single && -n ${GS7_PROFILE:-} ]] || [[ $batch == all && -n ${GS7_UU:-} ]]; then
 echo "Select batch or explicit variants, not both" >&2
 exit 1
fi
revision=$(git rev-parse HEAD)
out="out/$volume"
if [[ $profile == compact ]]; then out="$out/compact"; fi
if [[ $uu == off ]]; then out="$out/uu-off"; fi
mkdir -p "$out"
if [[ $batch != single ]]; then
 out=$(mktemp -d "$out/batch-${pin:0:12}.XXXXXX")
 echo "Batch directory: $out"
fi
stage=$(mktemp -d "$PWD/$out/stage.XXXXXX")
trap 'rm -rf "$stage"' EXIT
opts=(--rm --network none --cap-drop=ALL --security-opt=no-new-privileges --cpus=6 --memory=5g -v "$volume:/work:ro" -v "$PWD/center/src:/src:ro" -w "$base")
shared=("${opts[@]}" -v "$stage:/build")
# Validate the selected upstream build before linking anything.
docker run "${shared[@]}" -e EXPECTED="$sha" gs7-58624:audit bash -ec '
echo "$EXPECTED  image/GS7.trx" | sha256sum -c -
test -s router/aarch64-musl/target.image
test -s linux/linux-5.4.x/arch/arm64/boot/dts/mediatek/mt7988d-GS7.dtb
'
docker run --platform linux/amd64 "${shared[@]}" -v "$PWD/center/tools/smart_service.c:/smart_service.c:ro" -v "$PWD/center/tools/smart_install.c:/smart_install.c:ro" -v "$PWD/center/tools/ddns_install.c:/ddns_install.c:ro" -v "$PWD/center/tools/volume_probe.c:/volume_probe.c:ro" -e STAGING_DIR=/opt/openwrt-gcc840_musl.aarch64 gs7-58624:deps bash /src/native.sh >"$out/native.log" 2>&1
if [[ $uu == off || $batch == all ]]; then
 docker run --platform linux/amd64 "${shared[@]}" -v "$PWD/tools/uu_off.py:/uu_off.py:ro" -e STAGING_DIR=/opt/openwrt-gcc840_musl.aarch64 gs7-58624:deps python3 -B /uu_off.py native >>"$out/native.log" 2>&1
fi
# A batch shares only the verified native outputs of this invocation.
# Each packer gets a different writable mount and a fresh baseline extraction.
pack_variant() (
local profile=$1 uu=$2 out=$3 stage=$4
local -a variant=("${opts[@]}" -v "$stage:/build")
mkdir -p "$out"
docker run "${variant[@]}" -e GS7_UU="$uu" -v "$PWD/tools/uu_off.py:/uu_off.py:ro" -v "$PWD/tools/compact_rootfs.py:/compact_rootfs.py:ro" -e PROFILE="$profile" gs7-58624:audit bash -ec '

cd router/aarch64-musl
unsquashfs -no-progress -processors 4 -d /tmp/root target.image
if [ "$GS7_UU" = off ]; then python3 -B /uu_off.py apply; fi
install -m 0500 /build/httpd /tmp/root/usr/sbin/httpd
install -m 0500 /build/gs7-smart-service /tmp/root/usr/sbin/gs7-smart-service
install -m 0500 /build/gs7-smart-install /tmp/root/usr/sbin/gs7-smart-install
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
docker run --platform linux/amd64 "${variant[@]}" gs7-58624:deps bash -ec '
sed "s|/work/[^\"]*/target.image|/build/root.sqfs|" image/gs7.its >/build/gs7.its
grep -q /build/root.sqfs /build/gs7.its
asustools/mkimage -f /build/gs7.its /build/center.img
cat image/tail_info >>/build/center.img
asustools/mkimage -A arm64 -O linux -T kernel -C lzma -a 48080000 -e 48080000 -n GS7 -V 3.0 0.6 102 58624 0 0 0 0 0 0 -d /build/center.img /build/center.trx
'
docker run "${variant[@]}" -e GS7_UU="$uu" -v "$PWD/center/src/verify-image.py:/check.py:ro" gs7-58624:audit bash -ec '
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
 printf 'firmware_commit=%s\nvolume=%s\n' "$revision" "$volume"
 printf 'model=GS7\nbase=3.0.0.6.102_58624\nbase_sha256=%s\ncenter_commit=%s\n' "$sha" "$pin"
 printf 'profile=%s\nuu=%s\n' "$profile" "$uu"
 if [[ $uu == off ]]; then printf 'uu_script_sha256=%s\n' "$(shasum -a 256 tools/uu_off.py | cut -d' ' -f1)"; fi
 printf 'build_script_sha256=%s\n' "$(shasum -a 256 build.sh | cut -d' ' -f1)"
 docker image inspect --format '{{.Id}}' gs7-58624:deps gs7-58624:audit
 cat "$out/SHA256SUMS"
} >"$out/build-record.txt"
)
if [[ $batch == single ]]; then
 pack_variant "$profile" "$uu" "$out" "$stage"
 exit 0
fi
variants=("$uu")
if [[ $batch == all ]]; then variants=(stock off); fi
pids=()
for feature in "${variants[@]}"; do
 for layout in standard compact; do
  label="$layout-$feature"
  work="$stage/$label"
  mkdir "$work"
  chmod 0770 "$work"
  cp "$stage/httpd" "$stage/gs7-volume" "$stage/gs7-ddns-install" "$stage/gs7-smart-install" "$stage/gs7-smart-service" "$work/"
  if [[ $feature == off ]]; then cp "$stage/off-rc" "$stage/off-ntp" "$work/"; fi
  # Native installation modes are applied inside the extracted image.
  # The audit UID must be able to read these private staging copies.
  chmod 0644 "$work"/*
  pack_variant "$layout" "$feature" "$out/$label" "$work" >"$out/$label.log" 2>&1 &
  pids+=("$!")
 done
done
failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
if [[ $failed != 0 ]]; then echo "Batch failed, inspect $out/*.log" >&2; exit 1; fi
records=("$out"/*/build-record.txt)
[[ ${#records[@]} == ${#pids[@]} ]]
for record in "${records[@]}"; do
 grep -qx "center_commit=$pin" "$record"
 (cd "$(dirname "$record")" && shasum -a 256 -c SHA256SUMS)
done
echo "Batch verified: $out"
