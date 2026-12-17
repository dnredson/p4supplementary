#!/bin/bash
set -eu
cd "$(dirname "$0")"
dir=$(mktemp -d verificacao.XXXXXX)
echo "$dir"
exec > >(tee "$dir/ambiente.log") 2>&1
d() { env DOCKER_API_VERSION=1.43 docker "$@"; }
d ps -a --format '{{.Names}} {{.Image}} {{.Status}}'
d stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.NetIO}}'
d image inspect dnredson/p4flowforge dnredson/p4d --format '{{.Id}} {{.Created}} {{.RepoDigests}} {{.Config.WorkingDir}}'
d inspect compiler --format '{{range .Mounts}}{{.Name}} {{.Destination}} {{.RW}}{{end}}'
d exec compiler p4c-bm2-ss --version
d run --rm --pull never --network none --entrypoint sh dnredson/p4flowforge -c 'find / -xdev -type f \( -name generator.py -o -name receiver.py -o -name standard.p4 -o -name custom.json -o -name README.md \) -exec sha256sum {} +'
find /media/sf_VirtualBoxShared -iname script.sh -print
