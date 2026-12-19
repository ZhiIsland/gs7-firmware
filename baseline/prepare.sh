#!/usr/bin/env bash
# Prepare a fresh GS7 58624 GPL tree without editing the vendor sources.
set -euo pipefail
cd "$(dirname "$0")"
volume=${GS7_VOLUME:-gs7-58624-validation}
[[ $volume =~ ^gs7-[a-z0-9-]+$ ]] || { echo "Invalid GS7_VOLUME" >&2; exit 1; }
base=/work/src/asuswrt/release/src-mtk-7988_7990
checker="$(cd ../center/src && pwd)/verify-image.py"
test -s "$checker" || { echo "Missing center/src/verify-image.py" >&2; exit 1; }
docker info >/dev/null
if docker volume inspect "$volume" >/dev/null 2>&1; then
    echo "Refusing to reuse existing volume: $volume" >&2
    exit 1
fi
mkdir -p downloads
fetch_archive() {
    local target="downloads/$1" url="$2/$1" sha="$3"
    if [[ ! -f "$target" ]]; then
        curl --proto '=https' --proto-redir '=https' -fLsS --retry 3 "$url" -o "$target.part"
        echo "$sha  $target.part" | shasum -a 256 -c -
        mv "$target.part" "$target"
    fi
    echo "$sha  $target" | shasum -a 256 -c -
}
gpl=GPL_GS7_300610258624.zip
sdk=openwrt-sdk-21.02.7-mediatek-mt7622_gcc-8.4.0_musl.Linux-x86_64.tar.xz
fetch_archive "$gpl" https://dlcdnets.asus.com/pub/ASUS/wireless/GS7 \
    54f60f7a5abb6ae1195c1381acbbf2ec3f6a8cb225a20a50470fa918dec43d48
fetch_archive "$sdk" https://downloads.openwrt.org/releases/21.02.7/targets/mediatek/mt7622 \
    723b08a90778779cbc20da03a36fa0e213b22dd63ce601803f0eae44f303681d
if [[ ${GS7_REUSE_IMAGES:-0} == 1 ]]; then
    docker image inspect --format '{{.Id}}' gs7-58624:deps gs7-58624:audit
else
    docker build --platform linux/amd64 -t gs7-58624:build - <Dockerfile
    for tag in sdk compat deps; do
        docker build --platform linux/amd64 -t "gs7-58624:$tag" - <"Dockerfile.$tag"
    done
    docker build -t gs7-58624:audit - <Dockerfile.audit
fi
docker volume create "$volume"
echo "Fresh build volume: $volume"
docker run --rm --network none -v "$volume:/work" gs7-58624:audit \
    sh -ec 'mkdir /work/src && chown 1000:1000 /work/src'
extract=(--rm --network none -i -u 1000:1000 --cap-drop=ALL -v "$volume:/work" -w /work/src gs7-58624:audit)
unzip -p "downloads/$gpl" '*.tgz' | docker run "${extract[@]}" tar -xzf - --no-same-owner
xz -dc "downloads/$sdk" | docker run "${extract[@]}" sh -ec '
    mkdir sdk
    cd sdk
    tar -xf - --strip-components=2 --wildcards "*/staging_dir/toolchain-*" "*/staging_dir/host/lib/*"
    test -x toolchain-*/bin/aarch64-openwrt-linux-musl-gcc
'
docker run --rm --platform linux/amd64 --network none --cap-drop=ALL --security-opt=no-new-privileges \
    --cpus=8 --memory=10g --pids-limit=900 -v "$volume:/work" -w "$base" \
    -e STAGING_DIR=/opt/openwrt-gcc840_musl.aarch64 gs7-58624:deps make GS7

docker run --rm --network none --cap-drop=ALL -u 1000:1000 -v "$volume:/work:ro" \
    -v "$checker:/verify-image.py:ro" -w "$base" gs7-58624:audit bash -ec '
    set -- image/GS7_*.trx
    test "$#" = 1
    cmp "$1" image/GS7.trx
    python3 /verify-image.py "$1"
    hash=$(sha256sum image/GS7.trx)
    printf "GS7_BASE_SHA256=%s\n" "${hash%% *}"
'
