#!/usr/bin/env bash
set -euo pipefail

cd /cases
extra=()
if [[ ${APIGW_E2E_MODE:-} == compose ]]; then
    # Build upload payloads inside the disposable runner, not the shared checkout.
    work=$(mktemp -d)
    cp -R bruno.json collection.bru apisix dashboard dashboard-front "$work/"
    cd "$work"
    cp /l4/native-disable-history.bru dashboard/03-v2-native/
    truncate -s 1K data_1K.dat
    truncate -s 41M data_41M.dat
    export APIGW_E2E_FIXTURE_DIR=/reports
    requests=(. -r)
    suite=full
    extra=(--env-var "v2_dashboard_cookie=$(cat /reports/cookie)" --env-var "v2_permission_timeout_ms=$L4_PERMISSION_TIMEOUT_MS")
else
    export APIGW_E2E_MODE=release
    request_list=$(node /l4/verify-bruno.js requests)
    mapfile -t requests <<< "$request_list"
    suite=release
fi

bru run "${requests[@]}" "${extra[@]}" --sandbox developer --disable-cookies --bail \
    --env-file "/l4/$suite.bru" --reporter-json /reports/bruno.json \
    --reporter-skip-all-headers --reporter-skip-body
node /l4/verify-bruno.js /reports/bruno.json /reports/gateway.txt /reports/summary.json
