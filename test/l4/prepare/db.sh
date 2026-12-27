#!/usr/bin/env bash
set -euo pipefail
# Build a clean, migrated snapshot with no published gateways or test data.
project="agwseed-$(pwd -P | cksum | cut -d' ' -f1)"
db=(docker compose -p "$project" -f compose.yaml)
key=$(
    {
        docker image inspect mysql:8.0 --format '{{.Id}}'
        # Migrations import live fields and helpers outside migrations/ as well.
        # editionctl lists linked files in variable order. Hash the files themselves.
        find .build/dashboard/apigateway -type f ! -name '*.pyc' ! -name .gitignore \
            ! -name edition-metadata.json -print0 | LC_ALL=C sort -z | xargs -0 sha256sum
        sha256sum ../../src/dashboard/uv.lock config/dashboard.env prepare/db.sh init/bootstrap.py
        "${db[@]}" config --format json | python3 -c 'import sys,json; m=json.load(sys.stdin)["services"]["mysql"]; print(m["command"],m["environment"])'
    } | sha256sum
)
mkdir -p .build/seed
if [[ -s .build/seed/mysql.tar.gz && -f .build/seed/key && $(<.build/seed/key) == "$key" ]]; then
    if [[ ${1:-} != check ]]; then echo "Reusing migrated MySQL snapshot"; fi
    exit 0
fi
if [[ ${1:-} == check ]]; then
    echo 'Run ./run.sh prepare to refresh the migrated MySQL snapshot.' >&2
    exit 1
fi
existing=$("${db[@]}" ps -aq)
if [[ -n $existing ]]; then
    echo "Remove the previous $project project before preparing a new snapshot" >&2
    exit 1
fi
trap '"${db[@]}" down --volumes --timeout 5' EXIT
umask 077
# Build with the original entrypoint, without reading any previous snapshot.
"${db[@]}" -f - up --pull never --wait --wait-timeout 120 mysql <<'YAML'
services:
  mysql:
    entrypoint: [docker-entrypoint.sh, mysqld]
YAML
# shellcheck disable=SC2016 # Expand MYSQL_ROOT_PASSWORD only inside the container.
"${db[@]}" exec -T mysql sh -c 'MYSQL_PWD=$MYSQL_ROOT_PASSWORD mysql -uroot' <<'SQL'
CREATE DATABASE bk_esb CHARACTER SET utf8mb4;
GRANT ALL ON bk_esb.* TO 'bk_apigateway'@'%';
SQL
"${db[@]}" run --rm --no-deps -T -e ENABLE_ESB=true dashboard python -u /l4/bootstrap.py migrate
# Only capture data files once mysqld is completely stopped.
container=$("${db[@]}" ps -q mysql)
"${db[@]}" stop --timeout 60 mysql
test "$(docker inspect -f '{{.State.ExitCode}}' "$container")" = 0
docker run --rm --network none --volumes-from "$container:ro" --entrypoint tar mysql:8.0 \
    -C /var/lib/mysql --exclude=./auto.cnf -cf - . | gzip -1 > .build/seed/mysql.tar.gz.tmp
mv .build/seed/mysql.tar.gz.tmp .build/seed/mysql.tar.gz
echo "$key" > .build/seed/key
