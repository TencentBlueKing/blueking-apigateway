#!/usr/bin/env bash
set -euo pipefail

cd /cases
extra=()
if [[ ${APIGW_E2E_MODE:-} == compose ]]; then
    # Build upload payloads inside the disposable runner, not the shared checkout.
    work=$(mktemp -d)
    cp -R bruno.json collection.bru apisix dashboard dashboard-front "$work/"
    cd "$work"
    truncate -s 1K data_1K.dat
    truncate -s 41M data_41M.dat
    export APIGW_E2E_FIXTURE_DIR=/reports
    requests=(. -r)
    suite=full
    extra=(--env-var "v2_dashboard_cookie=$(cat /reports/cookie)")
else
    request_list=$(node /l4/verify-bruno.js requests)
    mapfile -t requests <<< "$request_list"
    export APIGW_E2E_MODE=release
    suite=release
fi

rm -f -- "/reports/$suite.json" /reports/gateway.txt
bru run "${requests[@]}" "${extra[@]}" --sandbox developer --disable-cookies --bail \
    --env-file "/l4/$suite.bru" --reporter-json "/reports/$suite.json" \
    --reporter-skip-all-headers --reporter-skip-body
node /l4/verify-bruno.js "/reports/$suite.json" /reports/gateway.txt
