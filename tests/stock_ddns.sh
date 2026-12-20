#!/usr/bin/env bash
# Test a temporary-path build with stock libraries. Never execute the client.
set -euo pipefail
[[ $# == 2 ]] || { echo "Usage: $0 /absolute/archive /absolute/checksums.txt" >&2; exit 2; }
[[ $1 == /* && $2 == /* ]]
cd "$(dirname "$0")/.."
volume=${GS7_VOLUME:-gs7-58624-validation}
[[ $volume =~ ^gs7-[a-z0-9-]+$ ]]
docker volume inspect "$volume" >/dev/null
[[ -z $(git -C center status --porcelain) ]]
[[ $(git rev-parse HEAD:center) == $(git -C center rev-parse HEAD) ]]
base=src/asuswrt/release/src-mtk-7988_7990/router
mkdir -p out
stage=$(mktemp -d "$PWD/out/check-ddns.XXXXXX")
trap 'rm -rf "$stage"' EXIT
common=(--rm --pull=never --network none --cap-drop ALL --security-opt=no-new-privileges)
docker run "${common[@]}" --platform linux/amd64 -v "$volume:/work:ro" \
  -v "$PWD/center:/center:ro" -v "$stage:/output" -w "/work/$base" \
  -e STAGING_DIR=/opt/openwrt-gcc840_musl.aarch64 gs7-58624:deps \
  /opt/openwrt-gcc840_musl.aarch64/bin/aarch64-openwrt-linux-musl-gcc \
  -std=c11 -Os -Wall -Wextra -Werror -I/center/src -Iopenssl/include -Lopenssl \
  '-DGS_HOME="/tmp/test-center"' /center/tools/ddns_install.c -lcrypto -o /output/check
for dir in bin usr/bin lib usr/lib; do
  common+=(--mount "type=volume,src=$volume,dst=/$dir,volume-subpath=$base/aarch64-musl/target/$dir,readonly")
done
verified_payload() {
  python3 -B - "$1" "$2" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, "center/tests")
from ddns_runtime import executable
sys.stdout.buffer.write(executable(Path(sys.argv[1]), Path(sys.argv[2])))
PY
}
verified_payload "$1" "$2" | docker run -i "${common[@]}" --platform linux/arm64 \
  --read-only --memory=64m --pids-limit=16 --tmpfs /tmp:rw,noexec,nosuid,nodev,size=32m \
  -v "$stage/check:/check:ro" --entrypoint /bin/sh alpine:3.22 -ec '
  test "$(uname -m)" = aarch64
  /check install
  /check verify </dev/null
  /check remove
  test ! -e /tmp/test-center/ddns-go/client
  if result=$(/check verify); then exit 1; fi
  test "$result" = "{\"ok\":false,\"error\":\"absent\"}"
  echo "PASS stock libraries, temporary storage, no client execution"
'
