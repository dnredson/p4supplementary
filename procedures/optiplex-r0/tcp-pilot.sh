#!/bin/bash
set -Eeuo pipefail
export DOCKER_API_VERSION=1.43
root=${P4D_ROOT:?Set P4D_ROOT to the verified pack}
stage=${P4D_STAGE:?Set P4D_STAGE to a fresh stage}
cd "$root"
exec > >(tee "$stage/audit/tcp-pilot.log") 2>&1
monitor(){ while true; do date -Is; ps -eo pid=,comm= | awk '$2 ~ /codex/ {print;found=1} END{if(!found)print "NO_CODEX"}'; sleep 5; done; }
monitor > "$stage/audit/tcp-codex-monitor.txt" &
mon=$!
vmstat -t 5 > "$stage/audit/tcp-vmstat.txt" &
vm=$!
cleanup(){ kill "$mon" "$vm" 2>/dev/null || true; }
trap 'rc=$?; cleanup; printf "%s\n" "$rc" > "$stage/audit/tcp-controller.exit"' EXIT
if ps -eo comm= | grep -i codex; then echo 'BLOCKED: Codex active'; exit 1; fi
date -Is > "$stage/audit/tcp-start.txt"
docker exec ntcp-host1 python3 -c 'from scapy.all import IP,ICMP,sr1
for i in range(3):
 r=sr1(IP(dst="10.0.2.2")/ICMP(seq=i),timeout=2,verbose=False)
 assert r and r.ttl==62 and r[ICMP].type==0
 print(r.summary(),"ttl=",r.ttl)'
bash rodar_tcp.sh functional | tee "$stage/audit/tcp-functional-preflight.log"
run=$(sed -n 's/^Run directory: //p' "$stage/audit/tcp-functional-preflight.log")
test -n "$run"
echo "$run" > "$stage/tcp-run-path.txt"
bash rodar_tcp.sh pilot "$run"
for rate in 100 200 300 400; do
 cp -a "$run/$rate/receiver.log" "$run/$rate/receiver-original.txt"
 cp -a "$run/$rate/generator.log" "$run/$rate/generator-original.txt"
done
cp -a "$run" "$stage/pilot-tcp/"
sha256sum -c "$stage/audit/native-implementation-before.sha256" > "$stage/audit/native-implementation-after-tcp.txt"
docker exec ntcp-host1 sha256sum /geradores/generator.py /geradores/receiver.py /geradores/custom.json > "$stage/audit/native-image-sources-after-tcp.sha256"
cmp "$stage/audit/native-image-sources-before.sha256" "$stage/audit/native-image-sources-after-tcp.sha256"
ps -eo pid,ppid,comm,args > "$stage/audit/processes-after-tcp.txt"
date -Is > "$stage/audit/tcp-end.txt"
echo 'ALL FOUR NATIVE TCP PILOTS COMPLETE'
