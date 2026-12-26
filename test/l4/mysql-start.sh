#!/bin/sh
set -eu
# Only restore into new project volumes. Normal container restarts retain state.
if [ ! -d /var/lib/mysql/mysql ]; then
    tar -xzf /seed/mysql.tar.gz -C /var/lib/mysql
fi
exec docker-entrypoint.sh mysqld "$@"
