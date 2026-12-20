#!/bin/sh
# PID 1 inside a disposable QEMU machine only.
set -eu
[ "$$" = 1 ] || exit 1
/bin/busybox mount -t proc proc /proc
/bin/busybox --install -s /bin
export PATH=/bin
grep -qw gs7_usb_fixture=1 /proc/cmdline || exit 1
mount -t sysfs sys /sys
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
trap 'echo GS7_VM_FAIL; poweroff -f' EXIT
uname -a
if test -x /api; then /fd-test; fi
V=/usr/sbin/gs7-volume
M=/tmp/mnt/fixture
ID=gs7-test-0000000001
mount -t tmpfs -o size=32m,mode=1777 tmpfs /tmp
mkdir -p "$M"
"$V" status
test ! -e /dev/sda
while read -r module; do
  case "$module" in
    */mtdram.ko) insmod "$module" total_size=49152 erase_size=128 ;;
    */ubi.ko) insmod "$module" mtd=0 ;;
    *) insmod "$module" || { dmesg |tail -18; exit 1; } ;;
  esac
done </load
cat /proc/mtd
/mkvol-test
mkdir /jffs
mount -t ubifs ubi0:jffs /jffs
"$V" status
if test -f /client; then
    ctl=/usr/sbin/gs7-ddns-install
    if test -x /api; then
        result=$(printf ddns:begin | /api)
        job=$(echo "$result" | sed -n 's/.*"jobId":"\([a-f0-9]*\)".*/\1/p')
        test "${#job}" = 32
        i=0
        while test "$i" -lt 84; do
            { printf 'ddns:chunk %s %s\n' "$job" "$((i*131072))"
              dd if=/client bs=131072 skip="$i" count=1 2>/dev/null
            } | /api | grep -q '"state":"receiving"'
            i=$((i+1))
        done
        printf 'ddns:commit %s' "$job" | /api | grep -q '"state":"running"'
        for attempt in 1 2 3 4 5 6 7 8 9 10; do
            sleep 1
            result=$(printf 'ddns:poll %s' "$job" | /api)
            case "$result" in *installed*) break;; esac
        done
        echo "$result" | grep '"state":"installed"'
        echo 'PASS DDNS upload via 84 handler requests to UBIFS'
    else
        "$ctl" install </client
    fi
    "$ctl" verify
    configure_client() {
        "$ctl" configure <<'CONFIG'
{"dnsconf":[{"ipv4":{"enable":true,"gettype":"url","url":"https://api.ipify.org","domains":["example.invalid"]},"ipv6":{"enable":false},"dns":{"name":"cloudflare","secret":"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"}}],"notallowwanaccess":true}
CONFIG
    }
    configure_client
    umount /jffs
    mount -t ubifs ubi0:jffs /jffs
    "$ctl" verify
    "$ctl" status | grep '"state":"stopped"'
    for round in 1 2 3; do
        "$ctl" start
        sleep 1
        "$ctl" status | grep '"state":"running"'
        awk '$4=="0A"{exit 1}' /proc/net/tcp /proc/net/tcp6
        if response=$("$ctl" remove); then exit 1; fi
        echo "$response" | grep '"error":"busy"'
        # No delay or retry between stop and clear. Acknowledging stop
        # must mean the supervisor has already released its shared lock.
        "$ctl" stop
        "$ctl" clear
        test ! -e /jffs/.gs7-center/ddns-go/service.json
        if test "$round" != 3; then configure_client; fi
    done
    if test -x /api; then
        printf ddns:remove | /api | grep '"state":"absent"'
    else
        "$ctl" remove
    fi
    test -z "$(ls -A /jffs/.gs7-center/ddns-go)"
    echo "PASS UBIFS offline DDNS lifecycle"
fi
for i in $(seq 1 80); do test ! -b /dev/sda || break; sleep .1; done
D=$(cat /sys/block/sda/dev)
readlink /sys/dev/block/"$D"
mount -t ext4 -o nodev,nosuid /dev/sda "$M"
chmod 700 "$M"
umask 077
echo "$ID" > "$M/.gs7-volume-id"
mount -o remount,ro "$M"
if "$V" prepare "$M" "$D" "$ID" example 1 0; then exit 1; fi
mount -o remount,rw "$M"
if "$V" prepare "$M" "$D" wrong-volume-1234 example 1 0; then exit 1; fi
test ! -e "$M/gs7-plugins"
"$V" prepare "$M" "$D" "$ID" example 1048576 67108864
"$V" check "$M" "$D" "$ID" example 1048576 67108864
touch "$M/gs7-plugins/example/test"
if "$V" remove-empty "$M" "$D" "$ID" example; then exit 1; fi
rm "$M/gs7-plugins/example/test"
"$V" remove-empty "$M" "$D" "$ID" example
echo "PASS real ext4 directory lifecycle"
# With the optional SDK bridge, drive the same helper via the asynchronous
# center API. Authentication and HTTPS transport are not emulated here.
operate(){
    if test ! -x /api; then
        "$V" "$1" "$M" "$D" "$ID" "$2"
        return
    fi
    result=$(printf '%s' "volume:$1 fixture $D $ID $2" | /api)
    job=$(echo "$result" | sed -n 's/.*"jobId":"\([0-9a-f]*\)".*/\1/p')
    test "${#job}" = 32
    for attempt in $(seq 1 160); do
        result=$(printf '%s' "volume:poll $job" | /api)
        case "$result" in
            *'"state":"running"'*) sleep .2 ;;
            *) echo "$1 $result"; echo "$result" | grep -qF "$3"; return ;;
        esac
    done
    exit 1
}
if test -x /api; then
    printf volume:status | /api | grep '"activeSwaps":0'
    operate prepare sample '"state":"ready"'
    operate check sample '"state":"ready"'
    operate remove-empty sample '"state":"absent"'
    test ! -e "$M/gs7-plugins/sample"
fi
operate swap-prepare 16 '"state":"ready"'
operate swap-on 16 '"state":"active"'
cat /proc/swaps
awk 'NR==2 && $1=="/tmp/mnt/fixture/gs7-plugins/gs7-swap/swap-v1" && $2=="file" && $3==16380 {ok=1}END{exit !ok || NR!=2}' /proc/swaps
"$V" status | grep '"activeSwaps":1'
if test -x /api; then
    printf volume:status | /api | grep '"activeSwaps":1'
    operate swap-remove 16 '"error":"active"'
fi
if "$V" swap-remove "$M" "$D" "$ID" 16; then exit 1; fi
mkdir /cg
mount -t cgroup2 none /cg
echo +memory >/cg/cgroup.subtree_control
mkdir /cg/probe
read_before=$(awk '{print $3}' /sys/block/sda/stat)
written_before=$(awk '{print $7}' /sys/block/sda/stat)
/page-test
read_after=$(awk '{print $3}' /sys/block/sda/stat)
written_after=$(awk '{print $7}' /sys/block/sda/stat)
echo "VM block sectors: read=$((read_after-read_before)) written=$((written_after-written_before))"
test "$read_after" -gt "$read_before"
test "$written_after" -gt "$written_before"
operate swap-off 16 '"state":"inactive"'
"$V" status | grep '"activeSwaps":0'
operate swap-remove 16 '"state":"absent"'
if test -x /api; then
    printf volume:status | /api | grep '"activeSwaps":0'
    echo "PASS asynchronous center API and kernel swap"
fi
umount /jffs
test ! -e "$M/gs7-plugins/gs7-swap/swap-v1"
test "$(cat "$M/.gs7-volume-id")" = "$ID"
umount "$M"
if "$V" prepare "$M" "$D" "$ID" example 1 0; then exit 1; fi
test ! -e "$M/gs7-plugins"
# Only this virtual disk, after swap-off and removal. Simulate loss of
# the backing device with an idle mounted filesystem. No physical passthrough.
mount -t ext4 -o nodev,nosuid /dev/sda "$M"
"$V" prepare "$M" "$D" "$ID" example 1 0
sync
test "$(awk 'END{print NR}' /proc/swaps)" = 1
echo 1 >/sys/block/sda/device/delete
test ! -e /sys/dev/block/"$D"
if "$V" check "$M" "$D" "$ID" example 1 0; then exit 1; fi
if "$V" prepare "$M" "$D" "$ID" other 1 0; then exit 1; fi
"$V" status | grep '"activeSwaps":0'
echo "PASS disconnected virtual disk, no active swap"
echo GS7_VM_PASS
trap - EXIT
poweroff -f
