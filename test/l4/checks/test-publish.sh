#!/usr/bin/env bash
# Exercise the real MySQL schema and two Dashboard connections on a disposable project.
set -euo pipefail
cd -P "$(dirname "$0")/.."
export L4_ID
L4_ID="publish-$(od -An -N8 -tx1 /dev/urandom | tr -d ' \n')"
project="agwl4-$(pwd -P | cksum | cut -d' ' -f1)-$L4_ID"
./run.sh up release
trap './run.sh down' EXIT
./run.sh test
docker exec -i "$project-dashboard-1" python -u - < checks/publish.py
bash checks/background.sh "$project"
