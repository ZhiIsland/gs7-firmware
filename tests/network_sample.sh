#!/bin/sh
# Passive samples only. The requested interface is never written to the report.
set -eu
export LC_ALL=C
usage() {
    echo 'usage: sh network_sample.sh INTERFACE COUNT(2..100000) INTERVAL_SECONDS(1..86400)' >&2
    exit 2
}
[ "$#" -ge 3 ] || usage
fixture=no
if [ "$1" = --fixture ]; then
    # Offline: one synthetic filesystem root per sample. No fallback to /proc.
    fixture=yes
    shift
    iface=$1
    shift
    count=$#
    period=0
    for root do [ -d "$root" ] || usage; done
else
    [ "$#" = 3 ] || usage
    iface=$1
    count=$2
    period=$3
    for n in "$count" "$period"; do
        case $n in ''|0*|*[!0-9]*|???????*) usage ;; esac
    done
    [ "$count" -ge 2 ] && [ "$count" -le 100000 ] && [ "$period" -le 86400 ] || usage
fi
case $iface in ''|[!a-zA-Z0-9]*|*[!a-zA-Z0-9_.-]*) usage ;; esac
[ "${#iface}" -le 15 ] || usage

previous=''
while [ "$count" -gt 0 ]; do
    root=''
    if [ "$fixture" = yes ]; then
        root=$(CDPATH= cd "$1" && pwd -P)
        shift
        [ -n "$root" ] && [ "$root" != / ] || usage
    fi
    # CPU totals exclude guest/guest_nice, which are already counted.
    current=$(awk '
        $1=="cpu" {
            if (++seen!=1 || NF<9) exit
            for (i=2;i<=9;i++) {
                if ($i !~ /^(0|[1-9][0-9]*)$/ || $i+0>9007199254740991) exit
                ticks=ticks (i==2?"":" ") $i
            }
            valid=1
        }
        END {if (seen==1 && valid) print ticks}
    ' "$root/proc/stat" 2>/dev/null || :)
    # Do not pass fixture names through awk program text. Split counters as
    # strings so that a large kernel uint64 survives without rounding.
    ROOT_DIR="$root" IFACE="$iface" awk -v old="$previous" -v now="$current" '
    function scalar(path,    value,extra,valid) {
        valid=((getline value < path)==1 && (getline extra < path)==0)
        close(path)
        return valid ? value : ""
    }
    function counter(key,    value) {
        value=scalar(root "/sys/class/net/" ENVIRON["IFACE"] "/statistics/" key)
        if (value !~ /^(0|[1-9][0-9]*)$/ || length(value)>20 ||
            (length(value)==20 && ("x" value)>"x18446744073709551615")) return "null"
        return value
    }
    function busy(    before,after,i,d,total,idle) {
        if (split(old,before," ")!=8 || split(now,after," ")!=8) return "null"
        for (i=1;i<=8;i++) {
            d=after[i]-before[i]
            if (d<0) return "null"
            total+=d
            if (i==4 || i==5) idle+=d
        }
        return total>0 ? sprintf("%.2f",100*(total-idle)/total) : "null"
    }
    function live(name) {
        return (rc==0 && seen[name]==1 && state[name]!="") ? state[name] : "null"
    }
    BEGIN {
        root=ENVIRON["ROOT_DIR"]
        path=root "/proc/modules"
        while ((rc=(getline line < path))>0) {
            n=split(line,parts," ")
            name=parts[1]
            if (name!="mtkhnat" && name!="mtk_wed") continue
            seen[name]++
            if (n<6 || parts[2] !~ /^[0-9]+$/) continue
            if (parts[5]=="Live") state[name]="true"
            if (parts[5]=="Loading" || parts[5]=="Unloading") state[name]="false"
        }
        close(path)
        path=root "/proc/uptime"
        uptime=scalar(path)
        sub(/[ \t].*$/, "", uptime)
        if (uptime !~ /^(0|[1-9][0-9]*)([.][0-9]+)?$/) uptime="null"
        highest="null"
        for (i=1;i<ARGC;i++) {
            path=ARGV[i]
            if (path !~ /\/thermal_zone[0-9]+\/temp$/) continue
            v=scalar(path)
            if (v ~ /^-?(0|[1-9][0-9]*)$/ && v+0>=-40000 && v+0<=175000 &&
                (highest=="null" || v+0>highest+0)) highest=v
        }
        printf "{\"uptime_s\":%s,\"mtkhnat_live\":%s,\"mtk_wed_live\":%s,",uptime,live("mtkhnat"),live("mtk_wed")
        printf "\"cpu_busy_pct\":%s,\"thermal_max_mC\":%s,",busy(),highest
        printf "\"rx_packets\":%s,\"rx_errors\":%s,\"rx_dropped\":%s,",counter("rx_packets"),counter("rx_errors"),counter("rx_dropped")
        printf "\"tx_packets\":%s,\"tx_errors\":%s,\"tx_dropped\":%s}\n",counter("tx_packets"),counter("tx_errors"),counter("tx_dropped")
        exit
    }' "$root"/sys/class/thermal/thermal_zone[0-9]*/temp </dev/null
    previous=$current
    count=$((count-1))
    if [ "$period" -gt 0 ] && [ "$count" -gt 0 ]; then sleep "$period"; fi
done
