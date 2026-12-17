#!/bin/bash
# Adapted from P4Docker tutorials/Tutorial2/tutorial2Config.sh
# Local tutorial SHA256 9031d2ec237fc6f118c46157a97dffc7a8cdf3cbd815ee06e6c0b9ee1a0536d4
set -euo pipefail
export DOCKER_API_VERSION=1.43
names=$(docker ps -a --format '{{.Names}}')
if grep -Ex 'ntcp-(host[12]|sw[12]|net)' <<< "$names"; then exit 1; fi
docker ps --format '{{.Names}} {{.Status}}'
docker volume inspect shared --format '{{.Name}}'
docker inspect compiler --format '{{range .Mounts}}{{.Name}} {{.Destination}} {{.RW}}{{end}}' | grep 'shared /codes true'
docker exec compiler p4c-bm2-ss --version 2>&1 | grep -F 1.2.4.6
docker exec compiler mkdir /codes/native-tcp
docker cp original/standard.p4 compiler:/codes/native-tcp/standard.p4
docker exec compiler sh -c 'cd /codes/native-tcp && p4c-bm2-ss --p4v 16 -o standard.json standard.p4'
docker cp compiler:/codes/native-tcp/standard.json ./standard.json

 
 echo "Start Host Container host2" 
 docker run --pull never -itd --name ntcp-host2 --network="none" --privileged -v shared:/codes --workdir /codes --entrypoint /bin/sh dnredson/p4flowforge
 alias host2="docker exec -it ntcp-host2 /bin/bash" 

 
 echo "Start Host Container host1" 
 docker run --pull never -itd --name ntcp-host1 --network="none" --privileged -v shared:/codes --workdir /codes --entrypoint /bin/sh dnredson/p4flowforge
 alias host1="docker exec -it ntcp-host1 /bin/bash" 
 
 
 echo "Start Switch Container sw1" 
 docker run --pull never -itd --name ntcp-sw1 --network="none" --privileged -v shared:/codes  --workdir /codes dnredson/p4d
 alias sw1="docker exec -it ntcp-sw1 /bin/bash" 
 alias logsw1="docker exec -it ntcp-sw1 cat /tmp/switch.log" 
sw1() { 
docker exec -it ntcp-sw1 /bin/bash 
} 
export -f sw1
logsw1() { 
docker exec -it ntcp-sw1 cat /tmp/switch.log 
} 
export -f logsw1 
 
 echo "Start Switch Container sw2" 
 docker run --pull never -itd --name ntcp-sw2 --network="none" --privileged -v shared:/codes  --workdir /codes dnredson/p4d
 alias sw2="docker exec -it ntcp-sw2 /bin/bash" 
 alias logsw2="docker exec -it ntcp-sw2 cat /tmp/switch.log" 
sw2() { 
docker exec -it ntcp-sw2 /bin/bash 
} 
export -f sw2
logsw2() { 
docker exec -it ntcp-sw2 cat /tmp/switch.log 
} 
export -f logsw2 
 
 echo "Set PID for each container "
 PIDhost2=$(docker inspect -f '{{.State.Pid}}' ntcp-host2) 
PIDhost1=$(docker inspect -f '{{.State.Pid}}' ntcp-host1) 
PIDsw1=$(docker inspect -f '{{.State.Pid}}' ntcp-sw1) 
PIDsw2=$(docker inspect -f '{{.State.Pid}}' ntcp-sw2) 

 
# Stage the veth pairs in an isolated namespace. Host PIDs identify target namespaces.
docker run --pull never --name ntcp-net --network none --pid host --privileged -d --entrypoint sleep dnredson/p4d infinity
trap 'docker stop -t 1 ntcp-net' EXIT
netcmd() { docker exec ntcp-net "$@"; }
echo "Creating VETH Peers"
 netcmd ip link add host1-p1-sw1-p1 type veth peer name sw1-p1-host1-p1 
netcmd ip link add host2-p1-sw2-p2 type veth peer name sw2-p2-host2-p1 
netcmd ip link add sw1-p2-sw2-p1 type veth peer name sw2-p1-sw1-p2 

 
 echo "Set Namespaces" 
 netcmd ip link set host1-p1-sw1-p1 netns $PIDhost1 
netcmd ip link set sw1-p1-host1-p1 netns $PIDsw1 
netcmd ip link set host2-p1-sw2-p2 netns $PIDhost2 
netcmd ip link set sw2-p2-host2-p1 netns $PIDsw2 
netcmd ip link set sw1-p2-sw2-p1 netns $PIDsw1 
netcmd ip link set sw2-p1-sw1-p2 netns $PIDsw2 

 
 echo "Set network interfaces" 
 netcmd nsenter -t $PIDhost1 -n ip addr add 10.0.1.2/24 dev host1-p1-sw1-p1 
netcmd nsenter -t $PIDhost1 -n ip link set dev host1-p1-sw1-p1 address 00:00:00:00:01:02 
netcmd nsenter -t $PIDhost1 -n ip link set host1-p1-sw1-p1 up 
netcmd nsenter -t $PIDsw1 -n ip addr add 10.0.1.1/24 dev sw1-p1-host1-p1 
netcmd nsenter -t $PIDsw1 -n ip link set dev sw1-p1-host1-p1 address 00:00:00:00:01:01 
netcmd nsenter -t $PIDsw1 -n ip link set sw1-p1-host1-p1 up 
netcmd nsenter -t $PIDhost2 -n ip addr add 10.0.2.2/24 dev host2-p1-sw2-p2 
netcmd nsenter -t $PIDhost2 -n ip link set dev host2-p1-sw2-p2 address 00:00:00:00:02:02 
netcmd nsenter -t $PIDhost2 -n ip link set host2-p1-sw2-p2 up 
netcmd nsenter -t $PIDsw2 -n ip addr add 10.0.2.1/24 dev sw2-p2-host2-p1 
netcmd nsenter -t $PIDsw2 -n ip link set dev sw2-p2-host2-p1 address 00:00:00:00:02:01 
netcmd nsenter -t $PIDsw2 -n ip link set sw2-p2-host2-p1 up 
netcmd nsenter -t $PIDsw1 -n ip addr add 10.0.3.1/24 dev sw1-p2-sw2-p1 
netcmd nsenter -t $PIDsw1 -n ip link set dev sw1-p2-sw2-p1 address 00:00:00:00:03:01 
netcmd nsenter -t $PIDsw1 -n ip link set sw1-p2-sw2-p1 up 
netcmd nsenter -t $PIDsw2 -n ip addr add 10.0.3.2/24 dev sw2-p1-sw1-p2 
netcmd nsenter -t $PIDsw2 -n ip link set dev sw2-p1-sw1-p2 address 00:00:00:00:03:02 
netcmd nsenter -t $PIDsw2 -n ip link set sw2-p1-sw1-p2 up 
netcmd nsenter -t $PIDhost1 -n ip link set host1-p1-sw1-p1 promisc on 
docker exec ntcp-sw1 ip link set sw1-p1-host1-p1 promisc on 
netcmd nsenter -t $PIDhost2 -n ip link set host2-p1-sw2-p2 promisc on 
docker exec ntcp-sw2 ip link set sw2-p2-host2-p1 promisc on 
docker exec ntcp-sw1 ip link set sw1-p2-sw2-p1 promisc on 
docker exec ntcp-sw2 ip link set sw2-p1-sw1-p2 promisc on 

 
 echo "Setting default route for hosts (Check the code for custom routes) " 
 
 
 echo "By default, this script will set the host default gateway to the switch interface connected to the host" 
 #By default, this script will set the host default gateway to the switch interface connected to the host 
#Change this lines to set custon routes 
netcmd nsenter -t $PIDhost1 -n ip route add default via 10.0.1.1
 netcmd nsenter -t $PIDhost2 -n ip route add default via 10.0.2.1
 docker exec ntcp-sw1 sh -c 'echo 0 > /proc/sys/net/ipv4/ip_forward' 
docker exec ntcp-sw1 sh -c 'nohup simple_switch  --thrift-port 50001  -i 1@sw1-p1-host1-p1 -i 2@sw1-p2-sw2-p1 native-tcp/standard.json --log-console >> /tmp/switch.log 2>&1 </dev/null &' 
sleep 2
docker exec ntcp-sw1 sh -c 'echo "table_add MyIngress.ipv4_lpm ipv4_forward 10.0.1.2  => 00:00:00:00:01:02 1" | simple_switch_CLI --thrift-port 50001'  
docker exec ntcp-sw1 sh -c 'echo "table_add MyIngress.ipv4_lpm ipv4_forward 10.0.2.2 =>  00:00:00:00:03:02 2" | simple_switch_CLI --thrift-port 50001'  
docker exec ntcp-sw2 sh -c 'echo 0 > /proc/sys/net/ipv4/ip_forward' 
docker exec ntcp-sw2 sh -c 'nohup simple_switch  --thrift-port 50001  -i 1@sw2-p1-sw1-p2 -i 2@sw2-p2-host2-p1 native-tcp/standard.json --log-console >> /tmp/switch.log 2>&1 </dev/null &' 
sleep 2
docker exec ntcp-sw2 sh -c 'echo "table_add MyIngress.ipv4_lpm ipv4_forward 10.0.1.2  => 00:00:00:00:03:01 1" | simple_switch_CLI --thrift-port 50001'  
docker exec ntcp-sw2 sh -c 'echo "table_add MyIngress.ipv4_lpm ipv4_forward 10.0.2.2 =>  00:00:00:00:02:02 2" | simple_switch_CLI --thrift-port 50001'  

for sw in ntcp-sw1 ntcp-sw2; do
    docker exec "$sw" cat /codes/native-tcp/standard.json | cmp - standard.json
    docker exec -i "$sw" simple_switch_CLI --thrift-port 50001 <<< 'table_dump MyIngress.ipv4_lpm'
done
netcmd nsenter -t "$PIDhost1" -n ip neigh replace 10.0.1.1 lladdr 00:00:00:00:01:01 nud permanent dev host1-p1-sw1-p1
netcmd nsenter -t "$PIDhost2" -n ip neigh replace 10.0.2.1 lladdr 00:00:00:00:02:01 nud permanent dev host2-p1-sw2-p2
netcmd nsenter -t "$PIDhost1" -n ip route get 10.0.2.2
netcmd nsenter -t "$PIDhost2" -n ip route get 10.0.1.2
for pid in "$PIDhost1" "$PIDhost2"; do
    netcmd nsenter -t "$pid" -n ip neigh show
    netcmd readlink "/proc/$pid/ns/time"
done
docker exec ntcp-host1 python3 -c '
from scapy.all import IP, ICMP, sr1
for i in range(3):
    reply = sr1(IP(dst="10.0.2.2")/ICMP(seq=i), timeout=2, verbose=False)
    assert reply and reply.src == "10.0.2.2" and reply[ICMP].type == 0 and reply.ttl == 62
    print(reply.summary(), "ttl=", reply.ttl)'
