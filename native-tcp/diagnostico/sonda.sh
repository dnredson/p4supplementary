#!/bin/bash
set -euo pipefail
export DOCKER_API_VERSION=1.43
mkdir sonda
for file in ntcp-probe.csv ntcp-elapsed.ns probe_tx.py; do
 docker exec ntcp-host1 test ! -e "/tmp/$file"
done
docker exec ntcp-host2 test ! -e /tmp/probe_rx.py
docker cp probe_tx.py ntcp-host1:/tmp/probe_tx.py
docker cp probe_rx.py ntcp-host2:/tmp/probe_rx.py
sed 's|/tmp/receiver_tcp.py|/tmp/probe_rx.py|g;s|python3 generator.py|python3 /tmp/probe_tx.py|g' funcoes.sh >sonda/funcoes.sh
source sonda/funcoes.sh
cd sonda
measure 100 10 100
docker cp ntcp-host1:/tmp/ntcp-probe.csv .
docker cp ntcp-host1:/tmp/ntcp-elapsed.ns .
