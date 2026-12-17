#!/bin/bash
set -euo pipefail
export DOCKER_API_VERSION=1.43 LC_ALL=C
mkdir "$1"
cd "$1"
{ date -u; uname -srvm; lscpu; free -h; uptime; cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq || echo cpufreq-unavailable; vmstat 1 4; } >vm.log 2>&1
ps -eo pid,ppid,comm,stat,ni,psr,pcpu,pmem --sort=-pcpu >processes.log
docker ps -a --format '{{.Names}} {{.Status}}' >containers.log
docker stats --no-stream --format '{{.Name}},{{.CPUPerc}},{{.MemUsage}},{{.PIDs}}' >stats.csv
for c in ntcp-host1 ntcp-host2 ntcp-sw1 ntcp-sw2; do
 docker inspect -f '{{.Name}} {{.Id}} {{.Image}} {{.State.StartedAt}} {{.HostConfig.NanoCpus}} {{.HostConfig.CpuQuota}} {{.HostConfig.CpusetCpus}} {{.HostConfig.Memory}}' "$c" >>identity.log
 docker exec "$c" cat /proc/net/dev >>interfaces.log
done
for c in ntcp-sw1 ntcp-sw2; do
 docker exec "$c" sha256sum /codes/native-tcp/standard.{p4,json} >>hashes.log
 docker exec -i "$c" simple_switch_CLI --thrift-port 50001 <<<'table_dump MyIngress.ipv4_lpm' >"$c.log"
done
docker exec ntcp-host1 sha256sum /geradores/generator.py >>hashes.log
docker exec ntcp-host2 sha256sum /tmp/receiver_tcp.py >>hashes.log
for c in ntcp-host1 ntcp-host2; do
 docker exec -i "$c" python3 - <../inspecionar.py >"$c.txt"
done
