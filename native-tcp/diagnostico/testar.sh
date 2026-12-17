#!/bin/bash
set -euo pipefail
export DOCKER_API_VERSION=1.43
bash ambiente.sh restaurado
for f in identity.log hashes.log ntcp-sw{1,2}.log; do cmp "inicial/$f" "restaurado/$f"; done
for h in ntcp-host1 ntcp-host2; do
 cmp "inicial/$h-full.txt" "restaurado/$h.txt"
 docker exec "$h" cat /geradores/generator.py | sed 's/\r$//' | cmp - ../original/generator.py
done
docker exec ntcp-host2 cat /tmp/receiver_tcp.py | cmp - ../receiver_tcp.py
# Reuse the pilot functions verbatim, without copying over its receiver.
sed -n '/^counters()/,/^)/p' ../medir.sh >funcoes.sh
source funcoes.sh
mkdir tcp
cd tcp
measure 100 10 100
measure 400 10 400
