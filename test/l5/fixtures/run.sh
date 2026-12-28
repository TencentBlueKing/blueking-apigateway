#!/usr/bin/env bash
set -euo pipefail

case "$1" in
    prepare|cleanup) ;;
    *) echo "Usage: bash fixtures/run.sh prepare|cleanup RUN_DIRECTORY" >&2; exit 2 ;;
esac

fixture="$(dirname "$0")/../../cases/fixtures/dashboard.py"
deployment=${E2E_DASHBOARD_DEPLOYMENT:-bk-apigateway-dashboard}
cat "$2/inputs.json" "$fixture" |
    kubectl --context="${E2E_KUBE_CONTEXT:?Set the isolated test cluster context}" \
        --namespace="${E2E_KUBE_NAMESPACE:-default}" --request-timeout=60s \
        exec -i "deployment/$deployment" -- bash /app/bin/env.sh python manage.py shell -c \
        "import sys; sys.argv.extend(('$1', sys.stdin.readline())); exec(sys.stdin.read())"
