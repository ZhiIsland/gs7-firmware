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
# Drive the optional SDK bridge, consuming each picker snapshot once.
volume_job(){
    response=$(printf 'volume:%s' "$1" | /api)
    ticket=$(echo "$response" | sed -n 's/.*"jobId":"\([0-9a-f]*\)".*/\1/p')
    test "${#ticket}" = 32
    for attempt in $(seq 1 160); do
        result=$(printf 'volume:poll %s' "$ticket" | /api)
        case "$result" in *'"state":"running"'*) sleep .2 ;; *) return ;; esac
    done
    exit 1
}
picker_job(){
    volume_job "$1"
    echo "$result" | grep -qF "$2"
    printf 'volume:poll %s' "$ticket" | /api | grep -qF '"ok":false'
}
# Verify the three views of internal space from a single status response.
capacity_snapshot(){
    reply=$(printf status | /api)
    available=$(printf '%s' "$reply" | sed -n 's/.*"jffs":\[\([0-9][0-9]*\),[0-9][0-9]*\].*/\1/p')
    test -n "$available" && test "$available" -gt 4096 || exit 1
    printf '%s' "$reply" | grep -qF "\"settingsFreeKiB\":$available,"
    printf '%s' "$reply" | grep -qF "\"freeKiB\":$available,"
    echo "PASS capacity snapshot $1 free=$available KiB"
}
if test -d /plugins; then
    home=/jffs/.gs7-center
    pref_default='{"ok":true,"preferences":{"memcheck":{"unit":"MiB"},"uptime":{"format":"detailed"}}}'
    pref_custom='{"ok":true,"preferences":{"memcheck":{"unit":"GiB"},"uptime":{"format":"compact"}}}'
    check_preferences(){
        test "$(printf preferences:status | /api)" = "$pref_custom"
        test "$(stat -c '%s:%u:%a:%h' "$home/preferences")" = 4:0:600:1
        test "$(cat "$home/preferences")" = 1GC
        test ! -e "$home/.preferences.new"
    }
    check_plugin(){
        printf status | /api | grep -qF "\"$1\":\"installed\",\"${1}Version\":\"$2\",\"${1}Rollback\":$3"
        cmp "/plugins/$1-$2" "$home/$1.sh"
    }
    put_plugin(){
        { printf '%s:%s\n' "$1" "$2"; cat "/plugins/$2-$3"; } | /api | grep -qF '"ok":true'
    }
    diag_reject(){
        diag_rc=0
        diag_result=$("$V" "diag-$1" "$M" "$2" "$3" "$4") || diag_rc=$?
        if test "$diag_rc:$diag_result" != '1:{"ok":false,"error":"denied"}'; then
            echo "unexpected diag-$1 refusal for $4: $diag_rc:$diag_result"
            exit 1
        fi
    }
    diag_expect(){
        if test "${4:-cli}" = web; then
            volume_job "diag-$1 fixture $D $ID $2"
            diag_result=$result
        else
            diag_result=$("$V" "diag-$1" "$M" "$D" "$ID" "$2")
        fi
        test "$diag_result" = "{\"ok\":true,\"state\":\"$3\"}"
    }
    diag_run_denied(){
        volume_job "diag-run fixture $1 $ID $2"
        test "$result" = '{"ok":true,"state":"failed","error":"denied"}'
    }
    diag_run(){
        test ! -e "$home/$1.sh"
        before_run=$(cut -d. -f1 /proc/uptime)
        if test "$2" = web; then
            volume_job "diag-run fixture $D $ID $1"
            printf 'volume:poll %s' "$ticket" | /api | grep -qF '"ok":false'
        else
            result=$("$V" diag-run "$M" "$D" "$ID" "$1")
        fi
        test ! -e "$home/$1.sh"
        if test "$1" = memcheck; then
            # No swap has been prepared yet. Check the real guest total
            # and a bounded snapshot of available memory.
            total=$(awk '$1=="MemTotal:" {print $2}' /proc/meminfo)
            available=$(printf '%s\n' "$result" | sed -n "s/^{\"ok\":true,\"state\":\"done\",\"memory\":\\[$total,\\([0-9][0-9]*\\),0,0\\]}$/\\1/p")
            test -n "$available" && test "$available" -le "$total" || exit 1
        else
            seconds=$(printf '%s\n' "$result" | sed -n 's/^{"ok":true,"state":"done","uptimeSeconds":\([0-9][0-9]*\)}$/\1/p')
            test -n "$seconds" && test "$seconds" -ge "$before_run" || exit 1
            test "$seconds" -le "$(cut -d. -f1 /proc/uptime)"
        fi
    }
    diag_missing(){
        for op in export check run restore remove; do diag_reject "$op" "$1" "$ID" "$2"; done
        diag_run_denied "$1" "$2"
        check_preferences
    }
fi
diskless=no
if grep -qw gs7_mode=diskless /proc/cmdline; then
    diskless=yes
    test -x /api && test -f /client || exit 1
    test ! -e /jffs
    printf status | /api | grep -qF '"jffs":[-1,-1]'
    if test -d /plugins; then
        pref_error='{"ok":false,"error":"preferences_storage"}'
        test "$(printf preferences:status | /api)" = "$pref_error"
    fi
    restore_error='{"ok":false,"error":"settings_storage"}'
    test "$(printf 'settings:restore 11111 10101' | /api)" = "$restore_error"
    test ! -e /jffs
    test ! -e /tmp/mnt
    echo "PASS diskless read-only status before internal flash mount"
else
    mkdir -p "$M"
fi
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
if test -x /api; then capacity_snapshot initial; fi
"$V" status
if test "$diskless" = yes; then
    test ! -e /dev/sda
    test ! -e /sys/module/usb_storage
    test ! -e /sys/module/xhci_pci
    test ! -e /sys/module/ext4
    test ! -e /jffs/.gs7-center
    printf status | /api | grep -qF '"storage":1'
    test ! -e /jffs/.gs7-center
    printf off:storage | /api | grep -qF '"storage":0'
    umount /jffs
    mount -t ubifs ubi0:jffs /jffs
    printf status | /api | grep -qF '"storage":0'
    printf volume:devices | /api | grep -qF '"error":"volume_rejected"'
    printf on:storage | /api | grep -qF '"storage":1'
    for action in devices candidates; do
        picker_job "$action" '{"ok":true,"state":"ready","devices":[]}'
    done
    echo "PASS diskless empty picker and persistent storage switch"
fi
# Recreate the durable names left between the backup link and rename.
# This is a clean UBIFS remount of an interrupted layout, not a power cut.
if test -f /plugins/repair-required; then
    for item in memcheck uptime; do
        put_plugin install "$item" 1.0
        put_plugin upgrade "$item" 1.1
        check_plugin "$item" 1.1 1
        printf X | dd of="$home/$item.sh" bs=1 count=1 conv=notrunc 2>/dev/null
        fix=1.0
        if test "$item" = uptime; then fix=1.1; fi
        cp "/plugins/$item-$fix" "$home/$item.stage"
        chmod 600 "$home/$item.stage"
        ln "$home/$item.sh" "$home/pkg.$item.old"
    done
    sync
    umount /jffs
    mount -t ubifs -o ro ubi0:jffs /jffs
    interrupted_status=$(printf status | /api)
    echo "$interrupted_status" | grep -qF '"memcheck":"invalid"'
    echo "$interrupted_status" | grep -qF '"uptime":"invalid"'
    echo "$interrupted_status" | grep -qF '"uptimeRepairVersion":"1.1"'
    for item in memcheck uptime; do
        fix=1.0
        if test "$item" = uptime; then fix=1.1; fi
        { printf 'repair:%s\n' "$item"; cat "/plugins/$item-$fix"; } | /api | grep -qF '"ok":false'
        test "$(stat -c %h "$home/$item.sh")" = 2
        test "$(stat -c %i "$home/$item.sh")" = "$(stat -c %i "$home/pkg.$item.old")"
        cmp "/plugins/$item-$fix" "$home/$item.stage"
    done
    umount /jffs
    mount -t ubifs ubi0:jffs /jffs
    put_plugin repair memcheck 1.0
    test "$(stat -c %h "$home/uptime.sh")" = 2
    put_plugin repair uptime 1.1
    umount /jffs
    mount -t ubifs ubi0:jffs /jffs
    check_plugin memcheck 1.0 0
    check_plugin uptime 1.1 1
    for item in memcheck uptime; do
        test "$(stat -c '%a:%h' "$home/$item.sh")" = 600:1
        test ! -e "$home/pkg.$item.old"
        test ! -e "$home/$item.stage"
        printf 'remove:%s' "$item" | /api | grep -qF '"ok":true'
        test ! -e "$home/$item.sh"
    done
    echo 'PASS P4 interrupted repair pairs survive read-only remount, recover independently and clean up'
fi
# Optional offline installation. A direct installer call verifies that a
# repeated install cannot replace a healthy package, even after remount.
if test -x /usr/sbin/gs7-smart-install; then
    smart_ctl=/usr/sbin/gs7-smart-install
    smart_dir=/jffs/.gs7-center/smartdns
    smart_rc=0
    smart_result=$("$smart_ctl" check) || smart_rc=$?
    test "$smart_rc:$smart_result" = '3:{"ok":false,"error":"absent"}'
    test ! -e "$smart_dir"
    if test -x /api; then printf status | /api | grep -qF '"smartInstall":true'; fi
    echo 'PASS E3a SmartDNS installer present, check reports absent'
fi
if test -f /smart-archive; then
    smart_poll(){
        for attempt in $(seq 1 200); do
            smart_reply=$(printf 'sdns:poll %s' "$smart_job" | /api)
            case "$smart_reply" in
                '{"ok":true,"state":"running"}') sleep .2 ;;
                *) test "$smart_reply" = "$(printf '{"ok":true,"state":"%s"}' "$1")"; return ;;
            esac
        done
        exit 1
    }
    smart_begin(){
        smart_reply=$(printf 'sdns:%s' "$1" | /api)
        smart_job=$(echo "$smart_reply" | sed -n 's/.*"jobId":"\([0-9a-f]*\)".*/\1/p')
        test "${#smart_job}" = 32
        echo "$smart_reply" | grep -qF "\"state\":\"$2\""
    }
    if test -x /api; then
        smart_begin check running
        smart_poll absent
        smart_upload(){
            smart_begin "$1" receiving
            printf 'ddns:abort %s' "$smart_job" | /api | grep -qF '"ok":false'
            smart_offset=0
            while test "$smart_offset" -lt 9216268; do
                smart_ack=$({
                    printf 'sdns:chunk %s %s\n' "$smart_job" "$smart_offset"
                    dd if=/smart-archive bs=131072 skip="$((smart_offset/131072))" count=1 2>/dev/null
                } | /api)
                smart_offset=$((smart_offset+131072))
                if test "$smart_offset" -gt 9216268; then smart_offset=9216268; fi
                test "$smart_ack" = "$(printf '{"ok":true,"state":"receiving","received":%s}' "$smart_offset")"
            done
            printf 'sdns:commit %s' "$smart_job" | /api | grep -qF '"state":"running"'
            smart_poll "$2"
        }
        smart_upload begin installed
    else
        test "$("$smart_ctl" install </smart-archive)" = '{"ok":true,"state":"installed"}'
    fi
    test "$(stat -c '%u:%a' "$smart_dir")" = 0:700
    test "$(ls -A "$smart_dir" | wc -l)" -eq 3
    test "$(stat -c '%u:%a:%s:%h' "$smart_dir/smartdns")" = 0:500:5714720:1
    test "$(stat -c '%u:%a:%s:%h' "$smart_dir/libc.so")" = 0:500:937808:1
    test "$(stat -c '%u:%a:%s:%h' "$smart_dir/libgcc_s.so.1")" = 0:400:452640:1
    umount /jffs
    mount -t ubifs ubi0:jffs /jffs
    test "$("$smart_ctl" check)" = '{"ok":true,"state":"verified"}'
    smart_before=$(stat -c '%i:%s' "$smart_dir" "$smart_dir"/*)
    smart_rc=0
    smart_result=$("$smart_ctl" install </smart-archive) || smart_rc=$?
    test "$smart_rc:$smart_result" = '1:{"ok":false,"error":"exists"}'
    test "$(stat -c '%i:%s' "$smart_dir" "$smart_dir"/*)" = "$smart_before"
    if test -x /api; then
        smart_begin check running
        smart_poll verified
        if test -x /usr/sbin/gs7-smart-service; then
            # No external NIC, no stock DNS daemon in this guest. Preserve a
            # synthetic resolver setting and require TCP/UDP 53 to stay free.
            test "$(ls /sys/class/net)" = lo
            ip link set lo up
            ip -4 addr show dev lo | grep -qF '127.0.0.1/'
            mkdir -p /etc
            test ! -e /etc/resolv.conf
            printf 'nameserver 127.0.0.1\n' >/etc/resolv.conf
            resolver_before=$(sha256sum /etc/resolv.conf)
            check_trial(){
                test "$(sha256sum /etc/resolv.conf)" = "$resolver_before"
                test ! -e /etc/dnsmasq.conf
                # Ignore TCP TIME_WAIT sockets from cache health checks.
                awk -v want="$1" -v second="${2:-0}" '
                  $2 ~ /:0035$/ {bad=1}
                  ($4=="0A" || $4=="07") && $2 ~ /:3C5[DE]$/ {
                    if ($2=="0100007F:3C5D" && $4=="0A") tcp++
                    else if ($2=="0100007F:3C5D" && $4=="07") udp++
                    else if ($2=="0100007F:3C5E" && $4=="07") fixture++
                    else bad=1
                  }
                  ($4=="0A" || $4=="07") && $2 ~ /:(3C5F|3C60)$/ {
                    if ($2=="0100007F:3C5F" && $4=="0A") ft++
                    else if ($2=="0100007F:3C5F" && $4=="07") fu++
                    else if ($2=="0100007F:3C60" && $4=="07") ff++
                    else bad=1
                  }
                  END {exit (bad || tcp+0!=want || udp+0!=want || fixture+0!=want ||
                             ft+0!=second || fu+0!=second || ff+0!=second)}
                ' /proc/net/tcp* /proc/net/udp*
            }
            trial_job(){
                smart_begin "$1" running
                test "$smart_reply" = "$(printf '{"ok":true,"state":"running","jobId":"%s"}' "$smart_job")"
                smart_poll "$2"
            }
            printf status | /api | grep -qF '"smartTrial":true'
            trial_job status trial_stopped
            check_trial 0
            trap 'printf sdns:stop | /api >/dev/null || :; echo GS7_VM_FAIL; poweroff -f' EXIT
            trial_job start trial_active
            trial_job status trial_active
            check_trial 1
            if printf status | /api | grep -qF '"filterTrial":true'; then
                revision(){
                    printf filter:list | /api | sed -n 's/^.*"revision":"\([a-f0-9]*\)".*$/\1/p'
                }
                empty=00000000000000000000000000000000
                test "$(revision)" = "$empty"
                printf 'filter:set %s\nads.example.com' "$empty" | /api | grep -qF '"ads.example.com"'
                first=$(revision)
                test "${#first}" = 32
                printf 'filter:clear %s' "$empty" | /api | grep -qF filter_conflict
                printf 'filter:set %s\nother.example.com' "$first" | /api | grep -qF '"rollback":true'
                printf 'filter:rollback %s' "$(revision)" | /api | grep -qF '"ads.example.com"'
                restored=$(revision)
                trial_job filter-status filter_stopped
                trial_job filter filter_active
                trial_job filter-status filter_active
                check_trial 1 1
                printf 'filter:clear %s' "$restored" | /api | grep -qF filter_busy
                trial_job filter-stop filter_stopped
                trial_job filter-status filter_stopped
                trial_job status trial_active
                check_trial 1 0
                printf 'filter:clear %s' "$restored" | /api | grep -qF '"rules":[]'
                test "$(revision)" = "$empty"
                for temp in /tmp/.gs7-filter.*; do test ! -e "$temp"; done
                echo 'PASS E3c2 filter list, conflict, undo, independent concurrent trials, cleanup'
            fi
            trial_job stop trial_stopped
            trial_job status trial_stopped
            check_trial 0
            for temp in /tmp/.gs7-cache.*; do test ! -e "$temp"; done
            test "$(stat -c '%i:%s' "$smart_dir" "$smart_dir"/*)" = "$smart_before"
            trap 'echo GS7_VM_FAIL; poweroff -f' EXIT
            rm /etc/resolv.conf
            echo 'PASS E3b SmartDNS trial, loopback-only sockets, unchanged resolver fixture, stop and cleanup'
        fi
        if grep -aq repairable "$smart_ctl"; then
            chmod 600 "$smart_dir/libgcc_s.so.1"
            printf X | dd of="$smart_dir/libgcc_s.so.1" bs=1 count=1 conv=notrunc 2>/dev/null
            chmod 400 "$smart_dir/libgcc_s.so.1"
            smart_begin check running
            smart_poll repairable
            smart_upload begin-repair repaired
            umount /jffs
            mount -t ubifs ubi0:jffs /jffs
            smart_begin check running
            smart_poll verified
            for f in /jffs/.gs7-center/.smartdns-*; do test ! -e "$f"; done
            echo 'PASS P4 SmartDNS same-version repair, UBIFS exchange and remount'
        fi
        smart_begin remove running
        smart_poll absent
        echo 'PASS E3a sdns API upload, cross-plugin abort refusal, check and removal'
    else
        test "$("$smart_ctl" remove)" = '{"ok":true,"state":"absent"}'
    fi
    test ! -e "$smart_dir"
    echo 'PASS E3a SmartDNS UBIFS install, remount, verify, no overwrite and removal'
fi
if test -f /client; then
    ctl=/usr/sbin/gs7-ddns-install
    # Only an exact legacy response opts out. Match the full response to
    # catch disclosure of the domain, provider or credentials. Never echo it.
    legacy_status='{"ok":true,"state":"stopped","dnsVerified":false}'
    settings_probe=$("$ctl" status)
    if test "$settings_probe" = "$legacy_status"; then
        has_settings=no
        echo 'SKIP DDNS settings state: legacy helper'
    else
        has_settings=yes
    fi
    check_settings(){
        want_status=$legacy_status
        if test "$has_settings" = yes; then
            want_status=$(printf '{"ok":true,"state":"stopped","dnsVerified":false,"settings":"%s"}' "$1")
        fi
        ctl_status=$("$ctl" status)
        test "$ctl_status" = "$want_status"
        if test -x /api; then
            api_status=$(printf ddns:status | /api)
            test "$api_status" = "$want_status"
        fi
    }
    # Only the SDK probe identifies direct status support. The installer
    # itself contains this socket name even in legacy images.
    direct_status=no
    if test -x /api && tr '\000' '\n' </api | grep -qF 'gs7.ddns.v1'; then
        direct_status=yes
    else
        echo 'SKIP direct DDNS status: legacy or absent SDK bridge'
    fi
    check_direct_status() (
        set -eu
        test "$direct_status" = yes || exit 0
        # Run only inside this disposable initramfs. Rename the helper on
        # the same filesystem and restore it before any stop or clear.
        test ! -e "$ctl.hidden"
        mv "$ctl" "$ctl.hidden"
        trap 'mv "$ctl.hidden" "$ctl"' EXIT
        test ! -e "$ctl"
        # Record the same live client and its supervising parent throughout.
        # Do not print responses or the temporary configuration.
        client=$(awk 'BEGIN{
          for(i=1;i<ARGC;i++){
            file=ARGV[i]
            while((getline < file)>0)
              if($1=="Uid:" && $2==48731 && $3==48731){print file; n++}
            close(file)
          }
          exit (n!=1)
        }' /proc/[0-9]*/status)
        supervisor=$(awk '$1=="PPid:"{print $2}' "$client")
        test "$supervisor" -gt 1
        handles=$(ls -1 "/proc/$supervisor/fd" | wc -l)
        test "$handles" -gt 0
        # P9-07: sample before polling. A voluntary switch is not necessarily
        # a timer wakeup. Report observations only, with no pass threshold.
        active_pair(){
            awk -v parent="$supervisor" '
              $1=="State:" && $2 !~ /^[ZXx]$/ {live++}
              NR==FNR && $1=="PPid:" && $2==parent {linked=1}
              NR==FNR && $1=="Uid:" && $2==48731 && $3==48731 {owned=1}
              END {exit !(live==2 && linked && owned)}
            ' "$client" "/proc/$supervisor/status"
        }
        voluntary_count(){
            # Keep the field as a string; some BusyBox awk builds use
            # floating-point numbers. Missing or malformed means unavailable.
            awk '$1=="voluntary_ctxt_switches:" {
                     matches++
                     if(NF==2 && $2 ~ /^(0|[1-9][0-9]*)$/ && length($2)<=18) value=$2
                 }
                 END {if(matches==1 && length(value)) printf "%s",value}
            ' "/proc/$supervisor/status"
        }
        active_pair
        read -r idle_start _ </proc/uptime
        before=$(voluntary_count)
        sleep 3
        after=$(voluntary_count)
        read -r idle_end _ </proc/uptime
        active_pair
        delta=unavailable
        if test -n "$before" && test -n "$after" && test "$after" -ge "$before"; then
            delta=$((after-before))
        fi
        echo "P9-07 DDNS idle origin=$1 start_s=$idle_start end_s=$idle_end voluntary_ctxt_switches_delta=$delta"
        for query in $(seq 1 64); do
            status_reply=$(printf ddns:status | /api)
            case "$status_reply" in
                '{"ok":true,"state":"running","dnsVerified":false,"startSource":"manual","retries":0,"activity":'[0-5]',"lastSuccess":0}') ;;
                *) echo "Unexpected $1 DDNS socket reply at query $query"; exit 1 ;;
            esac
        done
        test ! -e "$ctl"
        test "$(awk '$1=="PPid:"{print $2}' "$client")" = "$supervisor"
        test "$(ls -1 "/proc/$supervisor/fd" | wc -l)" = "$handles"
        echo "PASS direct DDNS status $1: 64 SDK queries, helper absent, stable client and supervisor descriptor count"
    )
    # Inject client exits only inside this no-network QEMU guest. No real
    # storage is passed through. After unmount only the sealed image remains.
    bounded_restart() (
        set -eu
        grep -qw gs7_usb_fixture=1 /proc/cmdline
        settings=/jffs/.gs7-center/ddns-go/service.json
        original=$(sha256sum "$settings")
        owner=
        for attempt in 1 2 3; do
            target=$(awk 'BEGIN{
                for(i=1;i<ARGC;i++){
                    file=ARGV[i]
                    while((getline < file)>0)
                        if($1=="Uid:" && $2==48731 && $3==48731){
                            split(file,path,"/");print path[3];n++
                        }
                    close(file)
                }
                exit (n!=1)
            }' /proc/[0-9]*/status)
            test "$target" -gt 1
            parent=$(awk '$1=="PPid:"{print $2}' "/proc/$target/status")
            test "$parent" -gt 1
            test "$(readlink "/proc/$parent/exe")" = "$ctl"
            if test -z "$owner"; then
                owner=$parent
                handles=$(ls -1 "/proc/$owner/fd" | wc -l)
                test "$handles" -gt 0
            fi
            test "$parent" = "$owner"
            test "$(ls -1 "/proc/$owner/fd" | wc -l)" = "$handles"
            grep -q '^NoNewPrivs:.*1' "/proc/$target/status"
            "$ctl" status | grep -q '"state":"running"'
            if test "$1" = usb-unmounted; then
                test ! -e "$internal/client"
                test ! -e "$external/client"
            fi
            kill -KILL "$target"
            sleep 1
            test ! -e "/proc/$target"
        done
        sleep 1
        client_memory stopped
        if test "$1" = internal; then
            expired='{"ok":true,"state":"stopped","dnsVerified":false,"settings":"ready","startSource":"manual","retries":2,"exitReason":"exhausted"}'
            test "$("$ctl" status)" = "$expired"
            if test -x /api; then test "$(printf ddns:status | /api)" = "$expired"; fi
        else
            check_settings ready
        fi
        test "$(sha256sum "$settings")" = "$original"
        echo "PASS bounded restart $1: two replacements, stable supervisor handles, stopped after third exit, settings preserved"
    )
    # Only the test client runs as 48731 in this isolated guest. Read the
    # process high-water mark, not VmPeak (virtual address space).
    client_memory(){
        awk -v origin="$1" '
          BEGIN {
            # A short-lived process can disappear after shell expansion.
            # Explicit getline skips vanished entries without losing the rest.
            for(i=1; i<ARGC; i++){
              file=ARGV[i]; selected=0
              while((getline < file)>0){
                if ($1=="Uid:"){
                  if (file=="/proc/1/status" && $2==0) init_seen=1
                  if ($2==48731 && $3==48731) { selected=1; clients++ }
                }
                if (selected && $1=="VmRSS:" && $3=="kB") { rss=$2; readings++ }
                if (selected && $1=="VmHWM:" && $3=="kB") { peak=$2; readings++ }
              }
              close(file)
            }
            if (!init_seen) exit 1
            if (origin=="stopped") exit (clients!=0)
            if (clients!=1 || readings!=2 || !(rss+0>0) || peak+0<rss+0) exit 1
            printf "DDNS memory %s rss=%d peak=%d KiB\n",origin,rss,peak
            exit 0
          }
        ' /proc/[0-9]*/status
    }
    check_settings missing
    test ! -e /jffs/.gs7-center/ddns-go
    if test -x /api; then
        upload_client(){
            result=$(printf 'ddns:%s' "$1" | /api)
            job=$(echo "$result" | sed -n 's/.*"jobId":"\([a-f0-9]*\)".*/\1/p')
            test "${#job}" = 32
            source_file=/client
            if test "$1" = begin-upgrade; then source_file=/client-next; fi
            i=0
            while test "$i" -lt 84; do
                { printf 'ddns:chunk %s %s\n' "$job" "$((i*131072))"
                  if test "$i" = 0 && test "${4:-}" = damaged; then
                      # Replace the ELF magic byte without changing the size.
                      printf X
                      dd if="$source_file" bs=131072 count=1 2>/dev/null | tail -c +2
                  else
                      dd if="$source_file" bs=131072 skip="$i" count=1 2>/dev/null
                  fi
                } | /api | grep -q '"state":"receiving"'
                i=$((i+1))
            done
            if test "$2" = commit-usb; then
                # Even a complete transfer may not change destination.
                printf 'ddns:commit %s' "$job" | /api | grep -qF '"ok":false'
            fi
            printf 'ddns:%s %s' "$2" "$job" | /api | grep -qF '"state":"running"'
            for attempt in $(seq 1 100); do
                result=$(printf 'ddns:poll %s' "$job" | /api)
                case "$result" in *'"state":"running"'*) sleep .2 ;; *) break ;; esac
            done
            echo "$result" | grep -F "\"state\":\"$3\""
        }
        upload_client begin commit installed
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
    check_settings missing
    configure_client
    check_settings ready
    if test -f /client-next; then
        version_task(){
            result=$(printf 'ddns:%s' "$1" | /api)
            job=$(echo "$result" | sed -n 's/.*"jobId":"\([a-f0-9]*\)".*/\1/p')
            test "${#job}" = 32
            for attempt in $(seq 1 100); do
                result=$(printf 'ddns:poll %s' "$job" | /api)
                case "$result" in *'"state":"running"'*) sleep .2 ;; *) break ;; esac
            done
            echo "$result" | grep -F "\"state\":\"$2\""
        }
        printf status | /api | grep -qF '"ddnsVersions":true'
        dir=/jffs/.gs7-center/ddns-go
        before_settings=$(sha256sum "$dir/service.json")
        version_task version version_old
        "$ctl" auto-enable
        upload_client begin-upgrade commit failed damaged
        version_task version version_old
        upload_client begin-upgrade commit upgraded
        umount /jffs
        mount -t ubifs ubi0:jffs /jffs
        version_task version version_new
        cmp /client-next "$dir/client"
        cmp /client "$dir/.client.previous"
        test ! -e "$dir/autostart"
        test "$(sha256sum "$dir/service.json")" = "$before_settings"
        "$ctl" start
        "$ctl" status | grep -qF '"state":"running"'
        "$ctl" stop
        version_task rollback rolled_back
        umount /jffs
        mount -t ubifs ubi0:jffs /jffs
        version_task version version_old
        cmp /client "$dir/client"
        test ! -e "$dir/.client.previous"
        test ! -e "$dir/autostart"
        test "$(sha256sum "$dir/service.json")" = "$before_settings"
        echo 'PASS P4 DDNS upgrade, retained original, new launch, rollback and consent revocation'
    fi
    if test "$has_settings" = yes; then
        # Damage only the disposable guest fixture, retaining private mode.
        config=/jffs/.gs7-center/ddns-go/service.json
        printf 'x\n' >> "$config"
        damaged_config=$(sha256sum "$config")
        check_settings invalid
        test "$(sha256sum "$config")" = "$damaged_config"
        configure_client
    fi
    if test "$diskless" = yes; then
        test "$has_settings" = yes
        absent_disk_requests(){
            before=$(sha256sum "$config" /jffs/.gs7-center/state)
            for action in "ddns-start fixture 8:1 $ID ddns-go" "swap-on fixture 8:1 $ID 16"; do
                volume_job "$action"
                test "$result" = '{"ok":true,"state":"failed","error":"denied"}' || { echo "Unexpected absent-disk result"; exit 1; }
                check_settings ready
                client_memory stopped
                test ! -e /tmp/mnt
                test "$(sha256sum "$config" /jffs/.gs7-center/state)" = "$before"
            done
            echo "PASS diskless $1 stale DDNS and swap requests refused, settings unchanged"
        }
        absent_disk_requests internal
    fi
    umount /jffs
    mount -t ubifs ubi0:jffs /jffs
    "$ctl" verify
    check_settings ready
    for round in 1 2 3; do
        "$ctl" start
        sleep 1
        "$ctl" status | grep '"state":"running"'
        client_memory internal
        if test "$round" = 1; then check_direct_status internal; fi
        awk '$4=="0A"{exit 1}' /proc/net/tcp /proc/net/tcp6
        if response=$("$ctl" remove); then exit 1; fi
        echo "$response" | grep '"error":"busy"'
        if test "$round" = 2; then
            bounded_restart internal
            "$ctl" start
            "$ctl" status | grep -q '"state":"running"'
        fi
        # Check stopped settings after the direct-status round. Rounds 2
        # and 3 still clear immediately, with no delay or lock retry.
        "$ctl" stop
        if test "$round" = 1; then check_settings ready; fi
        "$ctl" clear
        client_memory stopped
        test ! -e /jffs/.gs7-center/ddns-go/service.json
        check_settings missing
        if test "$round" != 3; then configure_client; fi
    done
    if test -x /api; then
        printf ddns:remove | /api | grep '"state":"absent"'
    else
        "$ctl" remove
    fi
    test -z "$(ls -A /jffs/.gs7-center/ddns-go)"
    check_settings missing
    if test "$has_settings" = yes; then
        echo 'PASS DDNS settings missing, ready, invalid, remount and clear without disclosure'
    fi
    echo "PASS UBIFS offline DDNS lifecycle"
fi
if test "$diskless" = yes; then
    test "$direct_status" = yes
    # Only the internal settings remain when an external-only client is missing.
    configure_client
    restore_digest=$(sha256sum "$config")
    switches=/jffs/.gs7-center/state
    check_restore(){
        case "$1" in
            10101) enabled='{"monitor":1,"subnet":0,"tools":1,"storage":0,"accel":1}' ;;
            11111) enabled='{"monitor":1,"subnet":1,"tools":1,"storage":1,"accel":1}' ;;
            *) exit 1 ;;
        esac
        restore_reply=$(printf '%s' "$2" | /api)
        printf '%s' "$restore_reply" | grep -qF "{\"ok\":true,\"enabled\":$enabled"
        printf '%s' "$restore_reply" | grep -qF '"settingsRestore":true'
        test "$(stat -c '%s:%u:%a:%h' "$switches")" = 5:0:600:1
        test "$(cat "$switches")" = "$1"
        for staging in /jffs/.gs7-center/.state.restore.*; do test ! -e "$staging"; done
        test "$(sha256sum "$config")" = "$restore_digest"
        check_settings ready
        test ! -e /tmp/mnt
    }
    if test -d /plugins; then
        test "$(printf preferences:status | /api)" = "$pref_default"
        test ! -e "$home/preferences"
        printf 'preferences:set memcheck GiB' | /api | grep -qF '"unit":"GiB"'
        test "$(printf 'preferences:set uptime compact' | /api)" = "$pref_custom"
        test "$(printf 'preferences:restore MD GC' | /api)" = '{"ok":false,"error":"preferences_conflict"}'
        check_preferences
        for plugin in memcheck uptime; do
            put_plugin install "$plugin" 1.0
            check_plugin "$plugin" 1.0 0
            # Change one byte without changing the request length.
            { printf 'upgrade:%s\n!' "$plugin"; tail -c +2 "/plugins/$plugin-1.1"; } | /api | grep -qF '"ok":false'
            check_plugin "$plugin" 1.0 0
            put_plugin upgrade "$plugin" 1.1
            check_plugin "$plugin" 1.1 1
        done
        if test -f /plugins/diag-required; then
            for plugin in memcheck uptime; do
                diag_missing 8:1 "$plugin"
                check_plugin "$plugin" 1.1 1
            done
            test ! -e /tmp/mnt
            echo "PASS D3 diskless diagnostic operations refused, scripts and internal preferences intact"
        fi
        printf '!' >>"$home/uptime.sh"
        printf status | /api | grep -qF '"uptimeRepairVersion":"1.1"'
        put_plugin repair uptime 1.1
        check_plugin uptime 1.1 1
    fi
    check_restore 10101 'settings:restore 11111 10101'
    test "$(printf 'settings:restore 11111 11111' | /api)" = '{"ok":false,"error":"settings_conflict"}'
    check_restore 10101 status
    umount /jffs
    mount -t ubifs ubi0:jffs /jffs
    check_restore 10101 status
    printf volume:devices | /api | grep -qF '"error":"volume_rejected"'
    if test -d /plugins; then
        check_preferences
        check_plugin memcheck 1.1 1
        check_plugin uptime 1.1 1
        printf rollback:memcheck | /api | grep -qF '"ok":true'
        check_plugin memcheck 1.0 0
        check_plugin uptime 1.1 1
        printf '!' >>"$home/memcheck.sh"
        put_plugin repair memcheck 1.0
        check_plugin memcheck 1.0 0
        printf rollback:uptime | /api | grep -qF '"ok":true'
        check_plugin uptime 1.0 0
        for plugin in memcheck uptime; do
            printf 'remove:%s' "$plugin" | /api | grep -qF '"ok":true'
            test ! -e "$home/$plugin.sh"
        done
        check_preferences
        echo "PASS diskless plugins: install, reject damaged upgrade, update, repair, remount, rollback and remove"
    fi
    # The storage switch must not lock the user out of restoring it.
    check_restore 11111 'settings:restore 10101 11111'
    umount /jffs
    mount -t ubifs -o ro ubi0:jffs /jffs
    test "$(printf 'settings:restore 11111 10101' | /api)" = "$restore_error"
    check_restore 11111 status
    printf '%s' "$restore_reply" | grep -qF '"jffs":[-1,-1]'
    printf '%s' "$restore_reply" | grep -qF '"settingsFreeKiB":-1,"settingsRequiredKiB":-1'
    printf status | /api | grep -qF '"ddnsGo":{"state":"absent","freeKiB":-1'
    printf off:storage | /api | grep -qF '{"ok":false}'
    printf status | /api | grep -qF '"storage":1'
    check_settings ready
    if test -d /plugins; then
        test "$(printf 'preferences:restore GC MD' | /api)" = "$pref_error"
        check_preferences
    fi
    echo "PASS diskless read-only flash, failed write left storage enabled"
    umount /jffs
    mount -t ubifs ubi0:jffs /jffs
    check_restore 11111 status
    if test -d /plugins; then
        check_preferences
        test "$(printf 'preferences:restore GC MD' | /api)" = "$pref_default"
        test "$(printf preferences:status | /api)" = "$pref_default"
        test "$(cat "$home/preferences")" = 1MD
        echo "PASS diskless plugin preferences: conflict, remount, read-only preservation and restore"
    fi
    capacity_snapshot remounted
    echo "PASS settings restore: diskless UBIFS, conflict, disabled storage, remount, read-only and DDNS preservation"
    absent_disk_requests settings-only
    "$ctl" clear
    check_settings missing
    test ! -e /tmp/mnt
    test ! -e /dev/sda
    test "$(awk 'END{print NR}' /proc/swaps)" = 1
    printf status | /api | grep -qF '"storage":1'
    "$V" status | grep -qF '"activeSwaps":0'
    echo "PASS diskless center without USB controller, disk or mount directory"
    echo GS7_VM_PASS
    trap - EXIT
    poweroff -f
    exit 0
fi
for i in $(seq 1 80); do test ! -b /dev/sda || break; sleep .1; done
D=$(cat /sys/block/sda/dev)
readlink /sys/dev/block/"$D"
mount -t ext4 -o nodev,nosuid /dev/sda "$M"
chmod 700 "$M"
umask 077
# Only the explicit picker may enumerate eligible mounted media.
picker=no
rc=0
list=$("$V" devices) || rc=$?
case "$rc:$list" in
    '0:{"ok":true,"state":"ready","devices":[]}') picker=yes ;;
    '2:{"ok":false,"error":"usage"}') echo 'SKIP picker: legacy CLI' ;;
    *) echo 'Unexpected picker response'; exit 1 ;;
esac
marker="$M/.gs7-volume-id"
empty='{"ok":true,"state":"ready","devices":[]}'
rc=0
list=$("$V" candidates) || rc=$?
if test "$rc:$list" = '2:{"ok":false,"error":"usage"}'; then
    echo 'SKIP first-use registration: legacy CLI'
    echo "$ID" > "$marker"
else
    test "$rc" = 0
    test "$picker" = yes
    mount_id=$(awk -v m="$M" '$5==m{print $1}' /proc/self/mountinfo)
    test "$mount_id" -gt 0
    candidate=$(printf '{"label":"fixture","device":"%s","mountId":%s,"freeKiB":' "$D" "$mount_id")
    echo "$list" | grep -qF "$candidate"
    test ! -e "$marker"
    reject_registration(){
        code=0
        rejected=$("$V" register "$M" "$1" "$2") || code=$?
        test "$code:$rejected" = '1:{"ok":false,"error":"denied"}'
    }
    # A scan grants no authority to write when the disk has since changed.
    echo keep > "$M/existing"
    test "$("$V" candidates)" = "$empty"
    reject_registration "$D" "$mount_id"
    test "$(cat "$M/existing")" = keep
    test ! -e "$marker"
    rm "$M/existing"
    if test -d "$M/lost+found"; then
        echo recovered > "$M/lost+found/entry"
        test "$("$V" candidates)" = "$empty"
        reject_registration "$D" "$mount_id"
        test "$(cat "$M/lost+found/entry")" = recovered
        test ! -e "$marker"
        rm "$M/lost+found/entry"
    fi
    mount -o remount,ro "$M"
    test "$("$V" candidates)" = "$empty"
    reject_registration "$D" "$mount_id"
    mount -o remount,rw "$M"
    reject_registration "$D" "$((mount_id+1))"
    reject_registration 9:999 "$mount_id"
    test ! -e "$marker"
    if test -x /api; then
        # A CLI scan cannot authorize a web request.
        printf 'volume:register fixture %s %s' "$D" "$mount_id" | /api | grep -qF '"ok":false'
        picker_job candidates "$candidate"
        test ! -e "$marker"
        volume_job "register fixture $D $mount_id"
    else
        result=$("$V" register "$M" "$D" "$mount_id")
    fi
    echo "$result" | grep -qF '"state":"ready"'
    ID=$(cat "$marker")
    test "${#ID}" = 32
    case "$ID" in *[!0-9a-f]*) exit 1 ;; esac
    test "$(stat -c '%s:%u:%h' "$marker")" = 33:0:1
    test "$(stat -c %a "$marker")" = 600
    original_marker=$(stat -c %i "$marker")
    test "$("$V" candidates)" = "$empty"
    reject_registration "$D" "$mount_id"
    test "$(stat -c %i "$marker")" = "$original_marker"
    test "$(cat "$marker")" = "$ID"
    echo 'PASS manual USB registration, nonempty and read-only refusal, binding checks, stable marker'
fi
mount -o remount,ro "$M"
if test "$picker" = yes; then
    test "$("$V" devices)" = '{"ok":true,"state":"ready","devices":[]}'
fi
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
        if test "$1" = prepare; then
            result=$("$V" "$1" "$M" "$D" "$ID" "$2" 8388608 67108864)
        else
            result=$("$V" "$1" "$M" "$D" "$ID" "$2")
        fi
        echo "$1 $result"
        echo "$result" | grep -qF "$3"
        return
    fi
    volume_job "$1 fixture $D $ID $2"
    echo "$1 $result"
    echo "$result" | grep -qF "$3"
}
if test "$picker" = yes; then
    disk=$(printf '{"label":"fixture","device":"%s","marker":"%s","freeKiB":' "$D" "$ID")
    "$V" devices | grep -qF "$disk"
    if test -x /api; then
        picker_job devices "$disk"
    fi
    echo 'PASS manual USB picker, unmarked and read-only skipped, exact identity'
fi
if test -x /api; then
    printf volume:status | /api | grep '"activeSwaps":0'
    operate prepare sample '"state":"ready"'
    operate check sample '"state":"ready"'
    operate remove-empty sample '"state":"absent"'
    test ! -e "$M/gs7-plugins/sample"
fi
# Exercise the extracted volume helper against scripts installed through
# the SDK. Never execute a script from the removable filesystem.
if test -f /plugins/diag-required; then
    test "$(printf preferences:status | /api)" = "$pref_default"
    test "$(printf 'preferences:restore MD GC' | /api)" = "$pref_custom"
    check_preferences
    printf status | /api | grep -qF '"volumeDiagnostics":true'
    pref_inode=$(stat -c %i "$home/preferences")
    for plugin in memcheck uptime; do
        dir="$M/gs7-plugins/$plugin"
        copy="$dir/$plugin.sh"
        put_plugin install "$plugin" 1.0
        diag_reject export "$D" "$ID" "$plugin"
        test ! -e "$dir"
        "$V" prepare "$M" "$D" "$ID" "$plugin" 8388608 67108864
        test "$(stat -c '%u:%a' "$dir")" = 0:700
        for version in 1.0 1.1; do
            transport=cli
            rollback=0
            if test "$version" = 1.1; then
                put_plugin upgrade "$plugin" 1.1
                transport=web
                rollback=1
            fi
            check_plugin "$plugin" "$version" "$rollback"
            orig=$(stat -c %i "$home/$plugin.sh")
            diag_reject export 9:999 "$ID" "$plugin"
            diag_reject export "$D" wrong-volume-1234 "$plugin"
            mount -o remount,ro "$M"
            diag_reject export "$D" "$ID" "$plugin"
            mount -o remount,rw "$M"
            test -z "$(ls -A "$dir")"
            diag_expect export "$plugin" ready "$transport"
            test "$(ls -A "$dir")" = "$plugin.sh"
            test "$(stat -c '%u:%a:%h' "$copy")" = 0:600:1
            copied=$(stat -c %i "$copy")
            diag_expect check "$plugin" verified "$transport"
            diag_reject export "$D" "$ID" "$plugin"
            diag_reject restore "$D" "$ID" "$plugin"
            test "$(stat -c %i "$copy")" = "$copied"
            test "$(stat -c %i "$home/$plugin.sh")" = "$orig"
            cmp "$copy" "/plugins/$plugin-$version"
            # Lose the mount between verification and the next request.
            umount "$M"
            diag_missing "$D" "$plugin"
            test -z "$(ls -A "$M")"
            check_plugin "$plugin" "$version" "$rollback"
            mount -t ext4 -o nodev,nosuid /dev/sda "$M"
            diag_expect check "$plugin" verified "$transport"
            # Only an explicit uninstall frees the destination for restore.
            printf 'remove:%s' "$plugin" | /api | grep -qF '"ok":true'
            test ! -e "$home/$plugin.sh"
            for op in check run restore remove; do
                diag_reject "$op" 9:999 "$ID" "$plugin"
                diag_reject "$op" "$D" wrong-volume-1234 "$plugin"
            done
            test ! -e "$home/$plugin.sh"
            cmp "$copy" "/plugins/$plugin-$version"
            # Corrupt one byte on this disposable disk. A bad copy must
            # neither replace a missing internal script nor be deleted.
            printf '!' | dd of="$copy" bs=1 count=1 conv=notrunc 2>/dev/null
            bad_digest=$(sha256sum "$copy")
            for op in check run restore remove; do diag_reject "$op" "$D" "$ID" "$plugin"; done
            diag_run_denied "$D" "$plugin"
            test "$(sha256sum "$copy")" = "$bad_digest"
            test ! -e "$home/$plugin.sh"
            cat "/plugins/$plugin-$version" > "$copy"
            diag_expect check "$plugin" verified "$transport"
            diag_run "$plugin" cli
            diag_run "$plugin" web
            check_preferences
            diag_expect restore "$plugin" restored "$transport"
            test "$(stat -c '%u:%a:%h' "$home/$plugin.sh")" = 0:600:1
            check_plugin "$plugin" "$version" "$rollback"
            test "$(stat -c %i "$copy")" = "$copied"
            cmp "$copy" "$home/$plugin.sh"
            diag_expect remove "$plugin" absent "$transport"
            test -z "$(ls -A "$dir")"
            check_plugin "$plugin" "$version" "$rollback"
            check_preferences
            test "$(stat -c %i "$home/preferences")" = "$pref_inode"
            echo "PASS D3 $plugin $version export, no overwrite, wrong disk, read-only, remount, corruption refusal, USB-only CLI/API runs, restore and removal"
        done
        "$V" remove-empty "$M" "$D" "$ID" "$plugin"
    done
    test -z "$(ls -A "$M/gs7-plugins")"
    umount /jffs
    mount -t ubifs ubi0:jffs /jffs
    check_preferences
    check_plugin memcheck 1.1 1
    check_plugin uptime 1.1 1
    echo "PASS D3 both restored plugins and internal preferences survived UBIFS remount"
fi
# Probe the extracted CLI itself, independently of the SDK used for /api.
# Before prepare, the new read-only check must reject the missing directory.
# Only the exact legacy unknown-command response is an allowed skip.
ddns_usb=no
if test -f /client; then
    rc=0
    probe=$("$V" ddns-check "$M" "$D" "$ID" ddns-go) || rc=$?
    case "$rc:$probe" in
        '1:{"ok":false,"error":"denied"}') ddns_usb=yes ;;
        '2:{"ok":false,"error":"usage"}') ;;
        *) echo 'Unexpected USB DDNS probe response'; exit 1 ;;
    esac
fi
if test "$ddns_usb" = yes; then
    internal=/jffs/.gs7-center/ddns-go
    external="$M/gs7-plugins/ddns-go"
    ddns_volume(){
        reply=$("$V" "$1" "$M" "$D" "$ID" ddns-go)
        echo "$reply" | grep -qF '"ok":true'
        echo "$reply" | grep -F "\"state\":\"$2\""
    }
    reject_volume(){
        if reply=$("$V" "$1" "$M" "$D" "$2" ddns-go); then
            echo "unexpected success: $1"
            exit 1
        fi
        echo "$reply" | grep -qF '"ok":false'
    }
    check_separation(){
        test "$(ls -A "$M/gs7-plugins")" = ddns-go
        test "$(ls -A "$external")" = client
        test "$(stat -c '%u:%a:%h' "$external/client")" = 0:500:1
        test "$(stat -c '%u:%a:%h' "$internal/service.json")" = 0:600:1
        test "$(sha256sum "$internal/service.json")" = "$config_digest"
        test -z "$(find "$M" -name service.json)"
    }
    # Check the extracted worker separately from the optional SDK bridge.
    # A legacy worker explicitly reports an unknown verb. An unexpected
    # rejection from a current bridge must fail the test, never skip it.
    rc=0
    probe=$("$V" ddns-import "$M" "$D" "$ID" ddns-go </dev/null) || rc=$?
    case "$rc:$probe" in
        '1:{"ok":false,"error":"denied"}') offline=yes ;;
        '2:{"ok":false,"error":"usage"}') offline=no ;;
        *) echo 'Unexpected USB upload probe response'; exit 1 ;;
    esac
    if test "$offline" = yes && test -x /api; then
        test -z "$(ls -A "$internal")"
        operate prepare ddns-go '"state":"ready"'
        test -z "$(ls -A "$external")"
        # With no network or curl fixture, reject a full-length corrupt
        # first upload before any valid file exists on the disk.
        upload_client "begin-usb fixture $D $ID" commit-usb failed damaged
        test -z "$(ls -A "$external")"
        test -z "$(ls -A "$internal")"
        test "$(stat -c %s /tmp/.gs7-center-jobs/ddns-package)" -lt 4096
        for expected in installed failed; do
            upload_client "begin-usb fixture $D $ID" commit-usb "$expected"
            printf 'ddns:commit-usb %s' "$job" | /api | grep -qF '"ok":false'
            test "$(stat -c %s /tmp/.gs7-center-jobs/ddns-package)" -lt 4096
            test -z "$(ls -A "$internal")"
            test "$(ls -A "$external")" = client
            test "$(stat -c '%u:%a:%h' "$external/client")" = 0:500:1
            if test "$expected" = installed; then
                installed_inode=$(stat -c %i "$external/client")
            else
                test "$(stat -c %i "$external/client")" = "$installed_inode"
            fi
            operate ddns-check ddns-go '"state":"verified"'
            check_settings missing
        done
        operate ddns-remove ddns-go '"state":"absent"'
        test -z "$(ls -A "$external")"
        operate remove-empty ddns-go '"state":"absent"'
        test ! -e "$external"
        echo 'PASS P6-08 offline 84-chunk USB upload, damaged input rejected, device verification, no internal client, no overwrite and cleanup'
    else
        echo 'SKIP offline USB upload: legacy CLI or no SDK bridge'
    fi
    # Probe with no destination directory. Older CLIs reject the verb.
    direct=no
    rc=0
    probe=$("$V" ddns-install "$M" "$D" "$ID" ddns-go) || rc=$?
    case "$rc:$probe" in
        '1:{"ok":false,"error":"denied"}') direct=yes ;;
        '2:{"ok":false,"error":"usage"}') echo 'SKIP USB direct install: legacy CLI' ;;
        *) echo 'Unexpected USB direct install probe response'; exit 1 ;;
    esac
    if test "$direct" = yes; then
        # This initramfs has no network or stock curl. Check the actual
        # worker arguments and dropped identity before serving pinned bytes.
        test ! -e /usr/sbin/curl
        cat >/usr/sbin/curl <<'MOCK'
#!/bin/sh
set -eu
test "$(id -u)" = 48731
test "$(id -g)" = 48731
grep -q '^NoNewPrivs:.*1' /proc/self/status
test "$#" = 20
test "$*" = '-q --fail --silent --location --proto =https --proto-redir =https --max-redirs 4 --connect-timeout 8 --max-time 50 --max-filesize 4319464 --cacert /rom/etc/ssl/certs/ca-certificates.crt -- https://github.com/jeessy2/ddns-go/releases/download/v6.18.2/ddns-go_6.18.2_linux_arm64.tar.gz'
exec /bin/cat /release
MOCK
        chmod 755 /usr/sbin/curl
        test -z "$(ls -A "$internal")"
        operate prepare ddns-go '"state":"ready"'
        operate ddns-install ddns-go '"state":"ready"'
        test -z "$(ls -A "$internal")"
        check_settings missing
        operate ddns-check ddns-go '"state":"verified"'
        original=$(stat -c %i "$external/client")
        reject_volume ddns-install "$ID"
        test "$(stat -c %i "$external/client")" = "$original"
        configure_client
        check_settings ready
        config_digest=$(sha256sum "$internal/service.json")
        check_separation
        operate ddns-start ddns-go '"state":"running_usb"'
        "$ctl" status | grep '"state":"running"'
        "$ctl" stop
        test "$(ls -A "$internal")" = service.json
        operate ddns-remove ddns-go '"state":"absent"'
        operate remove-empty ddns-go '"state":"absent"'
        test ! -e "$external"
        test "$(sha256sum "$internal/service.json")" = "$config_digest"
        "$ctl" clear
        check_settings missing
        test -z "$(ls -A "$internal")"
        rm /usr/sbin/curl
        echo 'PASS P6-08 direct install to ext4 via mock curl, no internal client, no overwrite, USB start/stop and cleanup'
    fi
    "$ctl" install </client
    configure_client
    # Compare the same UBIFS after a sync and remount in both states.
    # This measures the guest only. Compression makes logical size misleading.
    free_jffs(){
        sync
        umount /jffs
        mount -t ubifs ubi0:jffs /jffs
        "$V" status | sed -n 's/.*"jffsFreeKiB":\([0-9]*\).*/\1/p'
    }
    before_kib=$(free_jffs)
    config_digest=$(sha256sum "$internal/service.json")
    reject_volume ddns-export "$ID"
    test ! -e "$external"
    "$V" prepare "$M" "$D" "$ID" ddns-go 10879138 67108864
    reject_volume ddns-export wrong-volume-1234
    test -z "$(ls -A "$external")"
    ddns_volume ddns-export ready
    check_separation
    "$ctl" verify
    if test -x /api; then
        operate ddns-check ddns-go '"state":"verified"'
        echo 'PASS P6-08 USB DDNS verification via asynchronous center handler'
    else
        ddns_volume ddns-check verified
    fi
    reject_volume ddns-remove wrong-volume-1234
    "$ctl" start
    reject_volume ddns-start "$ID"
    "$ctl" status | grep '"state":"running"'
    "$ctl" stop
    "$ctl" remove
    test ! -e "$internal/client"
    after_kib=$(free_jffs)
    test "$after_kib" -gt "$before_kib"
    echo "P6-08 guest JFFS free KiB before=$before_kib after=$after_kib delta=$((after_kib-before_kib))"
    check_separation

    # Change the final bytes without changing the file size or final mode.
    # The only modified target is the VM copy on the disposable ext4 disk.
    chmod 600 "$external/client"
    printf VM-TEST | dd of="$external/client" bs=1 seek=10879131 conv=notrunc 2>/dev/null
    chmod 500 "$external/client"
    test "$(stat -c %s "$external/client")" = 10879138
    reject_volume ddns-check "$ID"
    reject_volume ddns-start "$ID"
    reject_volume ddns-restore "$ID"
    check_settings ready
    test ! -e "$internal/client"
    check_separation
    chmod 600 "$external/client"
    cat /client > "$external/client"
    chmod 500 "$external/client"
    ddns_volume ddns-check verified
    reject_volume ddns-start wrong-volume-1234
    ddns_volume ddns-start running_usb
    sleep 1
    client_memory usb
    "$ctl" status | grep '"state":"running"'
    awk '$4=="0A"{exit 1}' /proc/net/tcp /proc/net/tcp6
    test ! -e "$internal/client"
    reject_volume ddns-start "$ID"
    if response=$("$ctl" clear); then exit 1; fi
    echo "$response" | grep '"error":"busy"'
    check_separation
    # No swap has been created. A normal unmount must succeed while the
    # supervisor uses its sealed copy. Never force or lazily detach the disk.
    awk 'END{exit NR!=1}' /proc/swaps
    umount "$M"
    "$ctl" status | grep '"state":"running"'
    check_direct_status usb-unmounted
    bounded_restart usb-unmounted
    # Exercise an explicit stop of a live external instance too. An
    # idempotent stop after exhausting the restart limit is insufficient.
    reject_volume ddns-start "$ID"
    mount -t ext4 -o nodev,nosuid /dev/sda "$M"
    check_separation
    ddns_volume ddns-start running_usb
    awk 'END{exit NR!=1}' /proc/swaps
    umount "$M"
    "$ctl" status | grep -q '"state":"running"'
    "$ctl" stop
    client_memory stopped
    test ! -e "$internal/client"
    check_settings ready
    echo 'PASS manual restart and stop after USB remount and clean unmount'
    if test "$direct" = yes; then
        sed 's/example\.invalid/offline.invalid/' "$internal/service.json" | "$ctl" configure
        updated=$(sha256sum "$internal/service.json")
        test "$updated" != "$config_digest"
        grep -qF 'offline.invalid' "$internal/service.json"
        config_digest=$updated
        check_settings ready
        test "$(ls -A "$internal")" = service.json
        echo 'PASS P6-08 updated configuration with neither USB nor internal client'
    fi
    reject_volume ddns-start "$ID"
    reject_volume ddns-restore "$ID"
    test -z "$(ls -A "$M")"
    test ! -e "$internal/client"
    mount -t ext4 -o nodev,nosuid /dev/sda "$M"
    check_separation
    echo 'PASS P6-08 live service releases disk, missing volume does not write back'
    check_settings ready
    test ! -e "$internal/client"
    ddns_volume ddns-restore restored
    "$ctl" verify
    check_separation
    ddns_volume ddns-remove absent
    test -z "$(ls -A "$external")"
    "$V" remove-empty "$M" "$D" "$ID" ddns-go
    test ! -e "$external"
    "$ctl" start
    "$ctl" status | grep '"state":"running"'
    "$ctl" stop
    "$ctl" clear
    check_settings missing
    "$ctl" remove
    test -z "$(ls -A "$internal")"
    echo 'PASS P6-08 USB DDNS export, identity, corruption, singleton, USB-only start, restore and cleanup'
else
    echo 'SKIP P6-08 USB DDNS: no client fixture or older volume helper'
fi
# Read-only snapshots must match this particular volume, independently
# of the system-wide counters. Only an exact legacy response may skip.
swap_path="$M/gs7-plugins/gs7-swap/swap-v1"
rc=0
probe=$("$V" swap-info "$M" "$D" "$ID") || rc=$?
case "$rc:$probe" in
    '0:{"ok":true,"state":"absent","sizeMiB":0}') swap_info=yes; sizes='16 32 64 128' ;;
    '2:{"ok":false,"error":"usage"}') swap_info=no; sizes=16; echo 'SKIP swap-info: legacy CLI' ;;
    *) echo 'Unexpected swap-info response'; exit 1 ;;
esac
check_swap(){
    if test "$swap_info" = no; then return 0; fi
    wanted=$(printf '{"ok":true,"state":"%s","sizeMiB":%s}' "$1" "$2")
    # Preserve the final newline across command substitution.
    actual=$("$V" swap-info "$M" "$D" "$ID" && printf .)
    test "$actual" = "$(printf '%s\n.' "$wanted")"
    if test -x /api; then
        volume_job "swap-info fixture $D $ID"
        test "$result" = "$wanted"
        printf 'volume:poll %s' "$ticket" | /api | grep -qF '"ok":false'
    fi
}
reject_swap_info(){
    rc=0
    actual=$("$V" swap-info "$M" "$D" "$1") || rc=$?
    test "$rc:$actual" = '1:{"ok":false,"error":"denied"}'
    if test -x /api; then
        volume_job "swap-info fixture $D $1"
        test "$result" = '{"ok":true,"state":"failed","error":"denied"}'
    fi
}
# Ensure the larger disposable disk still rejects an impossible budget.
if "$V" prepare "$M" "$D" "$ID" too-large 268435456 67108864; then exit 1; fi
test ! -e "$M/gs7-plugins/too-large"
check_swap absent 0
test ! -e "$M/gs7-plugins/gs7-swap"
mkdir /cg
mount -t cgroup2 none /cg
echo +memory >/cg/cgroup.subtree_control
mkdir /cg/probe
for mib in $sizes; do
    operate swap-prepare "$mib" '"state":"ready"'
    check_swap inactive "$mib"
    if test "$swap_info" = yes && test "$mib" = 16; then
        # Modify only the disposable, inactive file. Reject a bad signature
        # without rewriting it, then restore the original byte before swapon.
        awk 'END{exit NR!=1}' /proc/swaps
        printf X | dd of="$swap_path" bs=1 seek=4086 conv=notrunc 2>/dev/null
        reject_swap_info "$ID"
        test "$(dd if="$swap_path" bs=1 skip=4086 count=10 2>/dev/null)" = XWAPSPACE2
        printf S | dd of="$swap_path" bs=1 seek=4086 conv=notrunc 2>/dev/null
        check_swap inactive "$mib"
    fi
    operate swap-on "$mib" '"state":"active"'
    cat /proc/swaps
    awk -v path="$swap_path" -v kib="$((mib*1024-4))" 'NR==2 && $1==path && $2=="file" && $3==kib {ok=1}END{exit !ok || NR!=2}' /proc/swaps
    "$V" status | grep '"activeSwaps":1'
    check_swap active "$mib"
    if test "$swap_info" = yes; then reject_swap_info wrong-volume-1234; fi
    if test -x /api; then
        printf volume:status | /api | grep '"activeSwaps":1'
        operate swap-remove "$mib" '"error":"active"'
    fi
    if "$V" swap-remove "$M" "$D" "$ID" "$mib"; then exit 1; fi
    read_before=$(awk '{print $3}' /sys/block/sda/stat)
    written_before=$(awk '{print $7}' /sys/block/sda/stat)
    /page-test
    read_after=$(awk '{print $3}' /sys/block/sda/stat)
    written_after=$(awk '{print $7}' /sys/block/sda/stat)
    echo "VM block sectors: read=$((read_after-read_before)) written=$((written_after-written_before))"
    test "$read_after" -gt "$read_before"
    test "$written_after" -gt "$written_before"
    check_swap active "$mib"
    operate swap-off "$mib" '"state":"inactive"'
    "$V" status | grep '"activeSwaps":0'
    check_swap inactive "$mib"
    operate swap-remove "$mib" '"state":"absent"'
    check_swap absent 0
    test ! -e "$swap_path"
    if test "$swap_info" = yes; then
        echo "PASS swap-info $mib MiB inactive, active, wrong marker refused, page round trip, inactive and absent"
    fi
done
if test -x /api; then
    printf volume:status | /api | grep '"activeSwaps":0'
    echo "PASS asynchronous center API and kernel swap"
fi
if test ! -f /plugins/diag-required; then umount /jffs; fi
test ! -e "$M/gs7-plugins/gs7-swap/swap-v1"
test "$(cat "$M/.gs7-volume-id")" = "$ID"
umount "$M"
if "$V" prepare "$M" "$D" "$ID" example 1 0; then exit 1; fi
test ! -e "$M/gs7-plugins"
# Only this virtual disk, after swap-off and removal. Simulate loss of
# the backing device with an idle mounted filesystem. No physical passthrough.
mount -t ext4 -o nodev,nosuid /dev/sda "$M"
"$V" prepare "$M" "$D" "$ID" example 1 0
if test -f /plugins/diag-required; then
    "$V" prepare "$M" "$D" "$ID" uptime 8388608 67108864
    diag_expect export uptime ready
    diag_expect check uptime verified
fi
sync
test "$(awk 'END{print NR}' /proc/swaps)" = 1
echo 1 >/sys/block/sda/device/delete
test ! -e /sys/dev/block/"$D"
if test -f /plugins/diag-required; then
    diag_missing "$D" uptime
    check_plugin uptime 1.1 1
    check_plugin memcheck 1.1 1
    umount /jffs
    echo "PASS D3 virtual device loss after export, internal scripts and preferences intact"
fi
if "$V" check "$M" "$D" "$ID" example 1 0; then exit 1; fi
if "$V" prepare "$M" "$D" "$ID" other 1 0; then exit 1; fi
"$V" status | grep '"activeSwaps":0'
echo "PASS disconnected virtual disk, no active swap"
echo GS7_VM_PASS
trap - EXIT
poweroff -f
