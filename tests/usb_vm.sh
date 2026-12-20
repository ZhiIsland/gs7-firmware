#!/usr/bin/env bash
# Extract only the verified GS7 helpers and runtime. No host devices,
# writable host mounts, network, extra capabilities or host swap changes.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $# == 2 && -f $1 && ! -L $1 && $2 =~ ^[a-f0-9]{64}$ ]] || {
 echo "Usage: $0 /absolute/path/to/trusted-local.trx expected-sha256" >&2; exit 2;
}
[[ "$1" == /* && "$1" != *:* ]]
# A diskless run requires the SDK probe and pinned DDNS client.
mode=${GS7_VM_MODE:-usb}
case "$mode" in
  usb) ;;
  diskless) [[ -n ${GS7_VOLUME:-} && -n ${GS7_DDNS_ARCHIVE:-} ]] || exit 2 ;;
  *) echo "Expected GS7_VM_MODE=usb or diskless" >&2; exit 2 ;;
esac
client=()
if [[ -n ${GS7_DDNS_ARCHIVE:-} ]]; then
  [[ -f $GS7_DDNS_ARCHIVE && ! -L $GS7_DDNS_ARCHIVE && $GS7_DDNS_ARCHIVE == /* && $GS7_DDNS_ARCHIVE != *:* ]]
  client=(-v "$GS7_DDNS_ARCHIVE:/ddns.tar.gz:ro")
fi
if [[ -n ${GS7_DDNS_NEXT_ARCHIVE:-} ]]; then
  [[ -n ${GS7_VOLUME:-} && -n ${GS7_DDNS_ARCHIVE:-} && -f center/src/ddns_versions.h ]]
  [[ -f $GS7_DDNS_NEXT_ARCHIVE && ! -L $GS7_DDNS_NEXT_ARCHIVE && $GS7_DDNS_NEXT_ARCHIVE == /* && $GS7_DDNS_NEXT_ARCHIVE != *:* ]]
  client+=(-v "$GS7_DDNS_NEXT_ARCHIVE:/next.tar.gz:ro")
fi
smart=no
trial=no
if [[ -f center/src/smart_files.h ]]; then smart=yes; fi
if [[ -f center/src/smart_fixture.h ]]; then trial=yes; fi
if [[ -n ${GS7_SMART_ARCHIVE:-} ]]; then
  [[ $smart == yes ]] || { echo "Pinned center lacks SmartDNS support" >&2; exit 2; }
  [[ -f $GS7_SMART_ARCHIVE && ! -L $GS7_SMART_ARCHIVE && $GS7_SMART_ARCHIVE == /* && $GS7_SMART_ARCHIVE != *:* ]]
  client+=(-v "$GS7_SMART_ARCHIVE:/smart.tar.gz:ro")
fi
opts=(--rm --pull=never --network none --read-only --cap-drop ALL --security-opt no-new-privileges --pids-limit 64)
api=()
if [[ -n ${GS7_VOLUME:-} ]]; then
  [[ $GS7_VOLUME =~ ^gs7-[a-z0-9-]+$ ]]
  [[ $(git rev-parse HEAD:center) == $(git -C center rev-parse HEAD) && -z $(git -C center status --porcelain) ]]
  docker volume inspect "$GS7_VOLUME" >/dev/null
  mkdir -p out
  stage=$(mktemp -d "$PWD/out/vm-api.XXXXXX")
  trap 'rm -rf "$stage"' EXIT
  docker run "${opts[@]}" --platform linux/amd64 --tmpfs /tmp:rw,nosuid,nodev,size=64m \
    -v "$GS7_VOLUME:/work:ro" -v "$PWD/center/src:/src:ro" -v "$PWD/center/tests/child_fds.c:/child_fds.c:ro" -v "$PWD/tests/usb_vm_api.c:/api.c:ro" \
    -w /work/src/asuswrt/release/src-mtk-7988_7990/router -e STAGING_DIR=/opt/openwrt-gcc840_musl.aarch64 \
    gs7-58624:deps sh -ec '
      /opt/openwrt-gcc840_musl.aarch64/bin/aarch64-openwrt-linux-musl-gcc -Os -Wall -Werror \
        -I/src -Iopenssl/include -Lopenssl /api.c -lcrypto -o /tmp/api >&2
      /opt/openwrt-gcc840_musl.aarch64/bin/aarch64-openwrt-linux-musl-gcc -Os -Wall -Werror \
        /child_fds.c -o /tmp/fd-test >&2
      grep -aq /proc/self/fd /tmp/fd-test
      tar -C /tmp -cf - api fd-test
    ' >"$stage/probes.tar"
  api=(-v "$stage/probes.tar:/probes.tar:ro")
  if [[ -f center/src/preferences.h && ( $mode == diskless || -f center/src/volume_diag.h ) ]]; then
    python3 -B tests/device_fixtures.py center "$stage/plugins"
    # Require the new verbs when the pinned SDK supports them. A broken
    # helper must not turn an expected rejection into a legacy skip.
    if [[ -f center/src/volume_diag.h ]]; then touch "$stage/plugins/diag-required"; fi
    if grep -q "^#define GS_UPTIME_OLD " center/src/package.h; then touch "$stage/plugins/repair-required"; fi
    api+=(-v "$stage/plugins:/plugins:ro")
  fi
fi
docker run "${opts[@]}" --tmpfs /tmp:rw,nosuid,nodev,noexec,size=256m \
  -v "$1:/input.trx:ro" -e EXPECTED="$2" -e SMART="$smart" -e TRIAL="$trial" gs7-58624:audit sh -ec '
  cd /tmp
  echo "$EXPECTED  /input.trx" | sha256sum -c - >&2
  tail -c +65 /input.trx > body
  test "$(fdtget -l body /images | tail -1)" = rootfs-1
  dumpimage -T flat_dt -p 2 -o root.sqfs body >/dev/null
  set --
  if test "$SMART" = yes; then set -- usr/sbin/gs7-smart-install; fi
  if test "$TRIAL" = yes; then set -- "$@" usr/sbin/gs7-smart-service; fi
  unsquashfs -processors 2 -no-progress root.sqfs lib/ld-musl-aarch64.so.1 lib/libc.so lib/libgcc_s.so.1 usr/sbin/gs7-volume usr/sbin/gs7-ddns-install usr/lib/libcrypto.so.1.1 usr/lib/libz.so.1 "$@" >/dev/null
  cd squashfs-root
  for helper in "$@"; do
    test -f "$helper" && test ! -L "$helper" || exit 1
    test "$(stat -c %a "$helper")" = 500
  done
  sha256sum usr/sbin/gs7-volume usr/sbin/gs7-ddns-install "$@" >&2
  tar cf - lib usr
' | docker run -i "${opts[@]}" --memory 1g --cpus 2 -e GS7_VM_MODE="$mode" --tmpfs /tmp:rw,nosuid,nodev,noexec,size=384m \
  ${client[@]+"${client[@]}"} ${api[@]+"${api[@]}"} -v "$PWD/tests/usb_vm_pages.c:/probe.c:ro" -v "$PWD/tests/usb_vm_ubi.c:/ubi.c:ro" \
  -v "$PWD/tests/usb_vm_init.sh:/guest-init:ro" gs7-usb-check:arm64 sh -ec '
  set -o pipefail
  cd /tmp
  mkdir -p root/bin root/dev root/proc root/sys root/tmp root/modules
  tar xf - -C root
  if test -f /probes.tar; then tar xf /probes.tar -C root api fd-test; chmod 500 root/api root/fd-test; fi
  if test -d /plugins; then
    mkdir root/plugins
    cp /plugins/* root/plugins/
    chmod 400 root/plugins/*
  fi
  cc -std=c11 -Wall -Wextra -Werror -static -Os /probe.c -o root/page-test
  cc -std=c11 -Wall -Wextra -Werror -static -Os /ubi.c -o root/mkvol-test
  if test -f /ddns.tar.gz; then
    echo "98ab717c0519096f98dbca59f423092e038e4ced5d284d086438437c3b3a3173  /ddns.tar.gz" | sha256sum -c -
    # The unprivileged guest curl fixture reads only this pinned archive.
    cp /ddns.tar.gz root/release
    chmod 444 root/release
    tar xOzf /ddns.tar.gz ddns-go >root/client
    echo "0ca6d53041c715a2af858cd448b4f77a08e2e210bfdb44f7807253f27dc1861b  root/client" | sha256sum -c -
  fi
  if test -f /next.tar.gz; then
    echo "8438b1abdcec9e93d3ed1e226f23a34123e90d98148a0cdb8d47734a74ca945e  /next.tar.gz" | sha256sum -c -
    tar xOzf /next.tar.gz ddns-go >root/client-next
    echo "a42d770e977a312a5c07fcef681bfd24a84ecf3f0124c62f993f8d4debb0886e  root/client-next" | sha256sum -c -
  fi
  vm_timeout=120
  if test -f /smart.tar.gz; then
    cp /smart.tar.gz root/smart-archive
    test "$(stat -c %s root/smart-archive)" = 9216268
    echo "29dcd8154ea8a21d33ae027bdbe4914dfda17114693fb99d7f686761c12e2bee  root/smart-archive" | sha256sum -c -
    chmod 400 root/smart-archive
    vm_timeout=180
  fi
  cp /bin/busybox.static root/bin/busybox
  ln -s busybox root/bin/sh
  cp /guest-init root/init
  chmod 755 root/init
  kver=$(basename /lib/modules/*-lts)
  set -- mtdram zstd ubifs
  if test "$GS7_VM_MODE" = usb; then set -- xhci_pci usb_storage sd_mod ext4 "$@"; fi
  for m in "$@"; do
    modprobe -S "$kver" --show-depends "$m"
  done >deps
  awk "\$1==\"insmod\"&&!seen[\$2]++{print \$2}" deps | while read -r file; do
    base=$(basename "$file" .zst)
    case "$file" in
      *.ko.gz) base=${base%.gz}; gzip -dc "$file" >"root/modules/$base" ;;
      *.ko.zst) zstdcat "$file" >"root/modules/$base" ;;
      *.ko) cp "$file" "root/modules/$base" ;;
      *) exit 1 ;;
    esac
    echo "/modules/$base" >>root/load
  done
  (cd root; find . | cpio -o -H newc >/tmp/initrd)
  set --
  if test "$GS7_VM_MODE" = usb; then
    # Leave room for a 128 MiB swap file, 64 MiB reserve and ext4 overhead.
    truncate -s 256M usb.img
    mkfs.ext4 -q -b 4096 -F usb.img
    set -- -device qemu-xhci,id=xhci -drive file=usb.img,format=raw,if=none,id=stick \
      -device usb-storage,bus=xhci.0,drive=stick
  fi
  timeout "$vm_timeout" qemu-system-aarch64 -machine virt,accel=tcg -cpu cortex-a57 -m 384M \
    -nodefaults -nographic -monitor none -serial stdio -no-reboot -nic none \
    -kernel /boot/vmlinuz-lts -initrd initrd \
    -append "console=ttyAMA0 panic=-1 quiet zswap.enabled=0 gs7_usb_fixture=1 gs7_mode=$GS7_VM_MODE" "$@" | tee result
  if test "$GS7_VM_MODE" = diskless; then grep -q "^PASS diskless center" result; fi
  if test -f root/usr/sbin/gs7-smart-install; then
    grep -q "^PASS E3a SmartDNS installer present" result
  fi
  if test -f /smart.tar.gz; then
    grep -q "^PASS E3a SmartDNS UBIFS" result
    if test -f /probes.tar; then
      grep -q "^PASS E3a sdns API" result
      if grep -aq repairable root/usr/sbin/gs7-smart-install; then grep -q "^PASS P4 SmartDNS" result; fi
      if test -f root/usr/sbin/gs7-smart-service; then
        grep -q "^PASS E3b SmartDNS trial" result
        if grep -aq filter-status root/usr/sbin/gs7-smart-service; then grep -q "^PASS E3c2" result; fi
      fi
    fi
  fi
  if test -f /next.tar.gz; then grep -q "^PASS P4 DDNS upgrade" result; fi
  if test -f /plugins/repair-required; then grep -q "^PASS P4 interrupted repair" result; fi
  if test -f /plugins/diag-required; then
    if test "$GS7_VM_MODE" = diskless; then
      grep -q "^PASS D3 diskless diagnostic operations refused" result
    else
      for plugin in memcheck uptime; do
        for version in 1.0 1.1; do grep -qF "PASS D3 $plugin $version export" result; done
      done
      grep -q "^PASS D3 both restored plugins" result
      grep -q "^PASS D3 virtual device loss" result
    fi
  fi
  if grep -q "^GS7_VM_FAIL" result; then exit 1; fi
  grep -q "^GS7_VM_PASS" result
'
