#!/usr/bin/env bash
# Trusted GS7 baseline only. No host ports, router commands or writable source mounts.
set -euo pipefail
cd "$(dirname "$0")/.."
volume=${GS7_VOLUME:-gs7-58624-p1-01}
archive=${GS7_SMART_ARCHIVE:?Set the local path to the pinned SmartDNS 48.5 archive}
[[ $volume =~ ^gs7-[a-z0-9-]+$ && $archive == /* && $archive != *:* && -f $archive && ! -L $archive ]]
docker volume inspect "$volume" >/dev/null
[[ $(git rev-parse HEAD:center) == $(git -C center rev-parse HEAD) && -z $(git -C center status --porcelain) ]]
base=src/asuswrt/release/src-mtk-7988_7990/router/aarch64-musl/target
docker run --rm --init --pull=never --platform linux/arm64 --network none --read-only \
  --user 65534:65534 --cap-drop ALL --security-opt=no-new-privileges \
  --pids-limit 48 --memory 192m --tmpfs /tmp:rw,exec,nosuid,nodev,size=32m,mode=1777 \
  --mount "type=volume,src=$volume,dst=/target,volume-subpath=$base,readonly" \
  -v "$archive:/smart.tar.gz:ro" -v "$PWD/tests/dns_reload.py:/case/test.py:ro" \
  -v "$PWD/tests/dns_recovery.py:/case/dns_recovery.py:ro" \
  -v "$PWD/center/plugins/smartdns/prototype.py:/case/smart.py:ro" \
  -v "$PWD/center/plugins/adguardhome/check.py:/case/guard.py:ro" \
  -v "$PWD/center/tests/dns_filter.py:/case/dns_filter.py:ro" \
  gs7-58624:audit timeout -k 3 40 python3 -Bu /case/test.py
