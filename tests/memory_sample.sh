#!/bin/sh
# Explicit local sampling only. No writes, service calls or network access.
# Usage: sh memory_sample.sh COUNT INTERVAL_SECONDS > samples.jsonl
set -eu
export LC_ALL=C
usage() {
    echo 'usage: sh memory_sample.sh COUNT(2..100000) INTERVAL_SECONDS(1..86400)' >&2
    exit 2
}
[ "$#" = 2 ] || usage
if [ "$1" = --fixture ]; then
    # One local synthetic procfs snapshot for offline tests.
    [ -d "$2" ] || usage
    proc=$(cd "$2" && pwd -P)
    count=1
    period=0
else
    proc=/proc
    count=$1
    period=$2
    for n in "$count" "$period"; do
        case $n in ''|0*|*[!0-9]*|???????*) usage ;; esac
    done
    [ "$count" -ge 2 ] && [ "$count" -le 100000 ] && [ "$period" -le 86400 ] || usage
fi
while [ "$count" -gt 0 ]; do
    set --
    for file in uptime meminfo vmstat; do
        if [ -r "$proc/$file" ] && [ -f "$proc/$file" ]; then
            set -- "$@" "$proc/$file"
        fi
    done
    # Preserve decimal counter text. BusyBox awk may lose precision when
    # formatting a large cumulative counter as a floating point number.
    awk '
    function take(key, value, valid) {
        if (++seen[key] == 1 && valid) data[key] = value
        else data[key] = "null"
    }
    function item(key) {return seen[key] ? data[key] : "null"}
    FILENAME ~ /\/uptime$/ {take("uptime_s", $1, $1 ~ /^(0|[1-9][0-9]*)([.][0-9]+)?$/)}
    FILENAME ~ /\/meminfo$/ && $1 ~ /^(MemAvailable|SwapTotal|SwapFree):$/ {
        take(substr($1,1,length($1)-1), $2, NF==3 && $3=="kB" && $2 ~ /^(0|[1-9][0-9]*)$/)
    }
    FILENAME ~ /\/vmstat$/ && $1 ~ /^(pswpin|pswpout|oom_kill)$/ {
        take($1, $2, NF==2 && $2 ~ /^(0|[1-9][0-9]*)$/)
    }
    END {
        printf "{\"uptime_s\":%s,\"MemAvailable\":%s,\"SwapTotal\":%s,\"SwapFree\":%s,\"pswpin\":%s,\"pswpout\":%s,\"oom_kill\":%s}\n", \
            item("uptime_s"),item("MemAvailable"),item("SwapTotal"),item("SwapFree"),item("pswpin"),item("pswpout"),item("oom_kill")
    }' "$@" </dev/null
    count=$((count-1))
    if [ "$count" -gt 0 ]; then sleep "$period"; fi
done
