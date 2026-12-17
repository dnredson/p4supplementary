#!/bin/bash
set -euo pipefail
export DOCKER_API_VERSION=1.43
for h in ntcp-host1 ntcp-host2; do
    docker exec "$h" cat /geradores/generator.py | sed 's/\r$//' | cmp - <(sed 's/\r$//' original/generator.py)
done
docker cp receiver_tcp.py ntcp-host2:/tmp/receiver_tcp.py
counters() {
    for c in ntcp-host1 ntcp-sw1 ntcp-sw2 ntcp-host2; do
        echo "$c"
        docker exec "$c" cat /proc/net/dev
    done
}
measure() (
    mkdir "$1"
    cd "$1"
    counters >before
    docker exec ntcp-host2 sh -c 'echo $$ >/tmp/rx.pid; exec python3 /tmp/receiver_tcp.py --protocol tcp --port 12345' >receiver.log 2>receiver.err &
    rx=$!
    stop_capture() {
        docker exec ntcp-host2 sh -c 'kill -INT "$(cat /tmp/rx.pid)"'
        wait "$rx"
    }
    trap stop_capture EXIT
    idx=$(docker exec ntcp-host2 cat /sys/class/net/host2-p1-sw2-p2/ifindex)
    ready() { awk -v idx="$idx" 'NR>1 && $5==idx {ok=1} END{exit !ok}' packet; }
    for i in {1..30}; do
        docker exec ntcp-host2 cat /proc/net/packet >packet
        if ready; then break; fi
        sleep 0.5
    done
    ready
    start=$(date +%s.%N)
    docker exec -w /geradores ntcp-host1 python3 generator.py --time "$2" --mean "$3" --interface host1-p1-sw1-p1 --port 12345 --protocol tcp --target 10.0.2.2 >generator.log 2>generator.err
    echo "$start $(date +%s.%N)" >time.txt
    sleep 3
    trap - EXIT
    stop_capture
    counters >after
    wc -l *.log
    cat *.err
)
case "$1" in
functional) measure functional 10 100 ;;
pilot) test -s functional/raw.csv
       for rate in 100 200 300 400; do measure "$rate" 64 "$rate"; done ;;
*) exit 2 ;;
esac
python3 processar.py "$1"
