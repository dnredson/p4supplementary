#!/usr/bin/env bash
set -euo pipefail
# OVA Docker 24.0.5 supports API 1.43; do not upgrade daemon.
export DOCKER_API_VERSION="${DOCKER_API_VERSION:-1.43}"
cd "$(dirname "$0")"
[[ ${1:-} == --accept-adapter ]] || { echo "Use --accept-adapter only after inspecting upstream and build diffs"; exit 1; }
[[ -f build/generated.p4 ]] || { echo "Run python3 prepare.py"; exit 1; }
python3 -c 'from pathlib import Path; import json,hashlib; p=Path("build"); m=json.loads((p/"prepared_sha256.json").read_text()); assert all(hashlib.sha256((p/k).read_bytes()).hexdigest()==v for k,v in m.items()), "Build modified; regenerate"'
[[ $EUID == 0 ]] || { echo 'Run sudo bash setup.sh inside the dedicated OVA'; exit 1; }
HOST_IMAGE=sha256:9f3f0f2902d10f6bc8e9848537899c453e7632c909995d440c85e5ec0c65ee44; SWITCH_IMAGE=${SWITCH_IMAGE:-dnredson/p4d}
for c in p4fh-h1 p4fh-s1 p4fh-s2 p4fh-h2; do
 if docker inspect "$c" >/dev/null 2>&1; then echo "Existing $c; stop and inspect, or run cleanup.sh explicitly"; exit 1; fi
done
for v in fhh1 fhs1a fhs1b fhs2a fhs2b fhh2; do if ip link show "$v" >/dev/null 2>&1; then echo "Existing interface $v; abort"; exit 1; fi; done
for img in "$HOST_IMAGE" "$SWITCH_IMAGE"; do docker image inspect "$img" >/dev/null; done
mkdir -p build
rm -f build/setup_complete.json
# Check the actual image content against the extracted historical files before launching.
check_cid=$(docker create --entrypoint /bin/true "$HOST_IMAGE")
tmp=$(mktemp -d)
trap 'docker rm "$check_cid" >/dev/null 2>&1 || true; rm -rf "$tmp"' EXIT
docker cp "$check_cid":/geradores/. "$tmp/"
for f in generator.py receiver.py custom.json; do cmp "upstream/$f" "$tmp/$f"; done
docker image inspect "$HOST_IMAGE" > build/flowforge_image_inspect.json
docker image inspect "$SWITCH_IMAGE" > build/switch_image_inspect.json
# Use the actual P4Docker compiler and its named shared volume, before starting topology.
[[ $(docker inspect -f '{{.State.Running}}' compiler) == true ]] || { echo 'Start the existing compiler container first'; exit 1; }
docker inspect compiler > build/compiler_inspect.json
python3 - <<'PYCOMP'
import json
m=json.load(open('build/compiler_inspect.json'))[0]['Mounts']
assert any(x.get('Type')=='volume' and x.get('Name')=='shared' and x.get('Destination')=='/codes' and x.get('RW') for x in m), 'Expected compiler shared volume mounted read-write at /codes'
PYCOMP
docker exec compiler p4c-bm2-ss --version | tee build/compiler_version.txt
CODE_DIR=$(docker exec compiler mktemp -d /codes/p4fh-XXXXXXXX)
[[ "$CODE_DIR" =~ ^/codes/p4fh-[A-Za-z0-9]+$ ]] || { echo 'Unexpected compiler directory'; exit 1; }
printf '%s\n' "$CODE_DIR" > build/shared_code_dir.txt
docker cp build/generated.p4 "compiler:$CODE_DIR/generated.p4"
docker exec compiler p4c-bm2-ss --p4v 16 -o "$CODE_DIR/generated.json" "$CODE_DIR/generated.p4" 2>&1 | tee build/compiler.log
docker cp "compiler:$CODE_DIR/generated.json" build/generated.json
python3 -c 'import json; json.load(open("build/generated.json"))'
sha256sum build/generated.p4 build/generated.json > build/compiler_sha256.txt
for c in p4fh-h1 p4fh-h2; do docker run -d --user 0:0 --name "$c" --label p4ff.owner=flowforge-historical-adapter --network none -v "$PWD:/experiment" --entrypoint /bin/sh "$HOST_IMAGE" -c 'while :; do sleep 3600; done'; done
for c in p4fh-s1 p4fh-s2; do docker run -d --user 0:0 --name "$c" --label p4ff.owner=flowforge-historical-adapter --network none --privileged -v "$PWD:/experiment:ro" -v shared:/codes:ro --entrypoint /bin/sh "$SWITCH_IMAGE" -c 'while :; do sleep 3600; done'; done
pid(){ docker inspect -f '{{.State.Pid}}' "$1"; }
link(){ ip link add "$1" type veth peer name "$3"; ip link set "$1" netns "$(pid "$2")"; ip link set "$3" netns "$(pid "$4")"; }
iface(){ nsenter -t "$(pid "$1")" -n ip link set dev "$2" address "$3"; nsenter -t "$(pid "$1")" -n ip link set dev "$2" up; }
link fhh1 p4fh-h1 fhs1a p4fh-s1
link fhs1b p4fh-s1 fhs2a p4fh-s2
link fhs2b p4fh-s2 fhh2 p4fh-h2
iface p4fh-h1 fhh1 02:00:00:00:01:02
iface p4fh-s1 fhs1a 02:00:00:00:01:01
iface p4fh-s1 fhs1b 02:00:00:00:12:01
iface p4fh-s2 fhs2a 02:00:00:00:12:02
iface p4fh-s2 fhs2b 02:00:00:00:02:01
iface p4fh-h2 fhh2 02:00:00:00:02:02
# No kernel IP addresses on test interfaces: raw traffic only, no TCP RSTs.
# Check both switch containers see exactly the compiled bytes from the shared volume.
EXPECTED_JSON=$(sha256sum build/generated.json | cut -d ' ' -f1)
for c in p4fh-s1 p4fh-s2; do
 actual=$(docker exec "$c" sha256sum "$CODE_DIR/generated.json" | cut -d ' ' -f1)
 [[ "$actual" == "$EXPECTED_JSON" ]] || { echo "Shared pipeline checksum mismatch: $c"; exit 1; }
done
for c in p4fh-h1 p4fh-h2; do docker exec "$c" python3 -c "import scapy, numpy, paho.mqtt.publish; from scapy.layers.http import HTTP"; done
for c in p4fh-s1 p4fh-s2; do nsenter -t "$(pid "$c")" -n ip link set lo up; done
docker exec -d p4fh-s1 sh -c 'exec simple_switch --thrift-port 9090 -i 1@fhs1a -i 2@fhs1b "$1" >/tmp/p4fh-switch.log 2>&1' sh "$CODE_DIR/generated.json"
docker exec -d p4fh-s2 sh -c 'exec simple_switch --thrift-port 9090 -i 1@fhs2a -i 2@fhs2b "$1" >/tmp/p4fh-switch.log 2>&1' sh "$CODE_DIR/generated.json"
for c in p4fh-s1 p4fh-s2; do
 ok=0; for i in $(seq 1 30); do if printf 'show_tables\n' | docker exec -i "$c" simple_switch_CLI --thrift-port 9090 >"build/$c-tables.log" 2>&1 && grep -q meuProtocolo_table "build/$c-tables.log"; then ok=1; break; fi; sleep 1; done
 [[ $ok == 1 ]] || { docker exec "$c" cat /tmp/p4fh-switch.log; exit 1; }
 mac=02:00:00:00:12:02; [[ $c != p4fh-s2 ]] || mac=02:00:00:00:02:02
 printf 'table_add MyIngress.ipv4_lpm ipv4_forward 10.0.2.2 => %s 2\ntable_add MyIngress.meuProtocolo_table meuProtocolo_action 123 => %s 2\ntable_add MyIngress.tcp_table tcp_action 12345 => %s 2\ntable_dump MyIngress.tcp_table\ntable_dump MyIngress.ipv4_lpm\ntable_dump MyIngress.meuProtocolo_table\n' "$mac" "$mac" "$mac" | docker exec -i "$c" simple_switch_CLI --thrift-port 9090 | tee "build/$c-rules.log"
 if grep -Ei 'error|invalid|exception' "build/$c-rules.log"; then exit 1; fi
done
python3 -c 'import json,sys; from pathlib import Path; Path("build/setup_complete.json").write_text(json.dumps({"shared_code_dir":sys.argv[1],"compiled_sha256":sys.argv[2]},indent=2))' "$CODE_DIR" "$EXPECTED_JSON"
echo 'Setup complete. Run sudo python3 campaign.py --probe --out results/probe --accept-adapter'
