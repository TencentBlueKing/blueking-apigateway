#!/usr/bin/env bash
# Check the whole project lifetime, including bootstrap. Do not print log payloads.
set -euo pipefail
project=$1
if [[ ${L4_WAIT_TASKS:-0} == 1 ]]; then
    docker exec -i "$project-dashboard-1" python -u - < checks/wait_tasks.py
fi
for service in celery operator core-api; do
    worker="$project-$service-1"
    [[ $(docker inspect -f '{{.State.Running}} {{.RestartCount}}' "$worker") == 'true 0' ]] || {
        echo "$service stopped or restarted in $project" >&2
        exit 1
    }
    docker logs "$worker" 2>&1 | awk -v service="$service" -v wait_tasks="${L4_WAIT_TASKS:-0}" '
        /(^|[[:space:]])(ERROR|CRITICAL)([[:space:]]|:)|Traceback \(most recent call last\)|raised unexpected:|[Tt]imeout after [0-9]+s/ { errors++ }
        /"level":"(error|fatal|panic)"|^\[GIN\].*\| 5[0-9][0-9] \|/ { errors++ }
        /Task [^ ]+\[[^]]+\] received/ { received[$2]++ }
        /Task [^ ]+\[[^]]+\] succeeded in / { succeeded[$2]++ }
        /\/release\/[0-9]+\/events\// && /\\"status\\":\\"failure\\"/ { errors++ }
        END {
            if (service == "celery") {
                for (id in received) {
                    tasks++
                    if (wait_tasks && received[id] != succeeded[id]) errors++
                }
                print "Celery task IDs received:", tasks + 0
                if (!tasks) errors++
            }
            if (!NR || errors) {
                print "Missing or failed service logs. Inspect docker logs " worker > "/dev/stderr"
                exit 1
            }
        }
    ' worker="$worker"
done
apisix="$project-apisix-1"
[[ $(docker inspect -f '{{.State.Running}} {{.RestartCount}}' "$apisix" 2>/dev/null) == 'true 0' ]] || {
    echo "apisix stopped or restarted in $project" >&2
    exit 1
}
if ! docker logs "$apisix" 2>&1 | python3 checks/apisix_logs.py; then
    echo "APISIX log check failed. Inspect docker logs $apisix" >&2
    exit 1
fi
# Even a deadlock recovered by a transaction retry must fail this check.
# shellcheck disable=SC2016
count=$(docker exec -i "$project-mysql-1" sh -c 'MYSQL_PWD=$MYSQL_ROOT_PASSWORD mysql -uroot -N' <<'SQL'
SELECT count FROM information_schema.innodb_metrics WHERE name = 'lock_deadlocks';
SQL
)
echo "Celery, Operator and Core API log checks passed. InnoDB deadlocks: $count"
[[ $count == 0 ]]
