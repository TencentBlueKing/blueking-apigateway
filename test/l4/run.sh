#!/usr/bin/env bash
set -euo pipefail
cd -P "$(dirname "$0")"
build="$PWD/.build"
id=${L4_ID:-local}
if [[ ! $id =~ ^[a-z0-9][a-z0-9-]{0,31}$ ]]; then
    echo 'L4_ID must be 1-32 lowercase letters, digits or hyphens, starting with a letter or digit.' >&2
    exit 2
fi
COMPOSE_PROJECT_NAME="agwl4-$(pwd -P | cksum | cut -d' ' -f1)-$id"
export COMPOSE_PROJECT_NAME
reports="$build/reports/$COMPOSE_PROJECT_NAME"
compose=(docker compose -p "$COMPOSE_PROJECT_NAME" -f compose.yaml)
# One build per worktree. Independent projects may use it concurrently.
mkdir -p "$build"
exec 8>"$build/prepare.lock" 9>"$build/$COMPOSE_PROJECT_NAME.lock"
if [[ ${1:-} == prepare ]]; then
    flock -n 8 || { echo 'The L4 build is in use.' >&2; exit 1; }
else
    flock -sn 8 || { echo 'L4 preparation is in progress.' >&2; exit 1; }
    flock -n 9 || { echo "Project $COMPOSE_PROJECT_NAME is busy." >&2; exit 1; }
fi

state="$build/$COMPOSE_PROJECT_NAME.mode"
pending="$build/$COMPOSE_PROJECT_NAME.pending"
mode=${2:-release}
case "${1:-}" in
    test|url)
        if [[ ! -s $state ]]; then
            echo "No ready environment. Start $COMPOSE_PROJECT_NAME with ./run.sh up first." >&2
            exit 1
        fi
        mode=$(<"$state")
        ;;
    # Include optional containers and volumes even after an interrupted startup.
    down|logs) mode=full ;;
esac
case "$mode" in
    release) ;;
    acceptance) compose+=(-f overlays/frontend-mcp.yaml) ;;
    full|fast)
        compose+=(-f overlays/full.yaml -f overlays/frontend-mcp.yaml)
        if [[ $mode == fast ]]; then compose+=(-f overlays/fast.yaml); fi
        ;;
    *) echo 'Choose release, acceptance, full or fast.' >&2; exit 2 ;;
esac

# Hash and copy the same working files, including new non-ignored modules.
source_archive() {
    git ls-files -z --cached --others --exclude-standard -- "$@" |
        while IFS= read -r -d '' file; do
            if [[ -f $file ]]; then printf '%s\0' "$file"; fi
        done | tar --no-recursion --null --mtime=@0 -cf - -T -
}

source_digest() {
    (
        cd ../../src
        source_archive operator core-api dashboard/{apigateway,editionctl.toml,pyproject.toml,uv.lock} | sha256sum
    )
}

fast_build() {
    local image
    image=$("${compose[@]}" config --format json | python3 -c 'import sys,json;print(json.load(sys.stdin)["services"]["apisix"]["image"])')
    CGO_ENABLED=0 python3 prepare/fast.py "$image" "$digest" "$@"
}

require_build() {
    digest=$(source_digest)
    if [[ ! -f $build/ready || $(<"$build/ready") != "$digest" ||
          ! -x $build/runner/node_modules/.bin/bru || ! -f $build/dashboard/apigateway/manage.py ||
          ! -x $build/micro-gateway-operator || ! -x $build/bk-apigateway-core-api ]]; then
        echo "Missing or stale L4 build. Run ./run.sh prepare $mode." >&2
        exit 1
    fi
    bash prepare/db.sh check
    if [[ $mode == fast ]]; then fast_build check; fi
    if [[ $mode != release ]]; then bash prepare/frontend-mcp.sh check; fi
}

prepare() {
    active=$(docker ps -aq --filter "label=com.docker.compose.project.working_dir=$PWD")
    if [[ -n $active ]]; then
        echo 'Stop all L4 projects in this worktree before replacing the shared build.' >&2
        exit 1
    fi
    rm -f "$build/ready"
    digest=$(source_digest)
    images=$("${compose[@]}" --profile check config --images | sort -u)
    for image in $images; do
        docker image inspect "$image" >/dev/null 2>&1 || docker pull "$image"
    done
    (cd ../../src/operator && CGO_ENABLED=0 go build -o "$build/micro-gateway-operator" .)
    (cd ../../src/core-api && CGO_ENABLED=0 go build -o "$build/bk-apigateway-core-api" .)
    (
        cd ../../src/dashboard
        UV_PROJECT_ENVIRONMENT="$build/venv" uv sync --locked --no-dev --compile-bytecode
        # Never activate the EE overlay in the developer's source tree.
        copy=$(mktemp -d "$build/dashboard.XXXXXXXX")
        trap 'rm -rf "$copy"' EXIT
        source_archive apigateway editionctl.toml | tar x -C "$copy"
        cd "$copy"
        "$build/venv/bin/editionctl" activate --linker-type copy EE > "$build/edition.log" 2>&1 || {
            tail "$build/edition.log" >&2
            exit 1
        }
        "$build/venv/bin/python" -m compileall -q -s "$copy/apigateway" -p /app "$copy/apigateway"
        rm -rf "$build/dashboard"
        mv "$copy" "$build/dashboard"
    )
    npm install --prefix "$build/runner" --ignore-scripts --no-audit --no-fund --no-save @usebruno/cli@3.4.2
    if [[ $digest != "$(source_digest)" ]]; then
        echo 'Application files changed during prepare. Run it again.' >&2
        exit 1
    fi
    bash prepare/db.sh
    if [[ $mode == fast ]]; then fast_build; fi
    if [[ $mode != release ]]; then bash prepare/frontend-mcp.sh; fi
    echo "$digest" > "$build/ready"
}

up() {
    mkdir -p "$reports"
    rm -f "$state" "$pending"
    "${compose[@]}" up -d --pull never --wait --wait-timeout 120
    if [[ $mode == full || $mode == fast ]]; then
        "${compose[@]}" exec -T dashboard python -u /l4/bootstrap.py full
    else
        "${compose[@]}" exec -T dashboard python -u /l4/bootstrap.py
    fi
    echo "$mode" > "$state"
    if [[ $mode != release ]]; then
        local base
        base=$(url)
        echo "Open $base/__l4/login"
    fi
}

url() {
    if [[ $mode == release ]]; then
        echo 'Use acceptance, full or fast for browser access.' >&2
        return 1
    fi
    local address
    address=$("${compose[@]}" port frontend 80)
    echo "http://$address"
}

fixture() {
    "${compose[@]}" exec -T dashboard python /l4/fixture.py "$1" "$run_id"
}

# The Docker runner can outlive the shell (and its flock) after SIGKILL.
runners() {
    docker ps -aq --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME" \
        --filter 'label=com.docker.compose.service=runner'
}

write_result() {
    printf '{"mode":"%s","run_id":"%s","commit":"%s","dirty":%s,"apisix_image_id":"%s","wait_tasks":%s,"verified":%s,"exit_code":%s}\n' \
        "$mode" "$run_id" "$revision" "$dirty" "$image_id" "$wait_tasks" "$verified" "$1" > "$report/meta.json.tmp"
    mv "$report/meta.json.tmp" "$report/meta.json"
}

finish_check() {
    local result=$?
    trap - EXIT
    # A signal may interrupt the subshell after a successful command.
    if [[ $verified != true && $result == 0 ]]; then result=1; fi
    if [[ $mode == full || $mode == fast ]]; then
        rm -f "$report/fixtures.json" "$report/cookie"
        fixture cleanup || result=1
    fi
    write_result "$result"
    rm -f "$pending"
    exit "$result"
}

check() (
    umask 077
    case ${L4_WAIT_TASKS:-0} in
        0) wait_tasks=false ;;
        1) wait_tasks=true ;;
        *) echo 'L4_WAIT_TASKS must be 0 or 1.' >&2; exit 2 ;;
    esac
    active=$(runners)
    if [[ -n $active || -f $pending ]]; then
        echo "Project $COMPOSE_PROJECT_NAME has an active or interrupted runner. Use ./run.sh down first." >&2
        exit 1
    fi
    run_id=$(od -An -N10 -tx1 /dev/urandom | tr -d ' \n')
    export L4_REPORT_DIR="$mode-$run_id"
    report="$reports/$L4_REPORT_DIR"
    revision=$(git rev-parse HEAD)
    dirty=false
    if [[ -n $(git status --porcelain -- ../../src ..) ]]; then dirty=true; fi
    image_id=$(docker inspect --format '{{.Image}}' "$("${compose[@]}" ps -q apisix)")
    mkdir "$report"
    echo "L4 $mode report: $report"
    verified=false
    write_result null
    touch "$pending"
    trap finish_check EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    trap 'exit 129' HUP
    if [[ $mode == full || $mode == fast ]]; then
        output=$(fixture prepare)
        sed -n 's/^APIGW_E2E_COOKIE=//p' <<< "$output" > "$report/cookie"
        sed -n 's/^APIGW_E2E_FIXTURES=//p' <<< "$output" > "$report/fixtures.json"
        test -s "$report/cookie"
        test -s "$report/fixtures.json"
    fi
    "${compose[@]}" run --rm --no-deps -T --name "$COMPOSE_PROJECT_NAME-runner" \
        --user "$(id -u):$(id -g)" runner
    if [[ $mode == release || $mode == acceptance ]]; then
        "${compose[@]}" exec -T dashboard python -u /l4/bootstrap.py "$(cat "$report/gateway.txt")"
    else
        fixture verify-itsm
    fi
    bash checks/background.sh "$COMPOSE_PROJECT_NAME"
    verified=true
)

down() {
    local runner
    runner=$(runners)
    # Stop one-off jobs before removing their network, including an orphaned runner.
    while read -r container; do
        if [[ -n $container ]]; then
            docker rm -f "$container" >/dev/null || test -z "$(runners)"
        fi
    done <<< "$runner"
    "${compose[@]}" down --volumes --timeout 3
    rm -f "$state" "$pending" "$reports"/*/{fixtures.json,cookie}
}

case "${1:-}" in
    prepare) prepare ;;
    up|run)
        existing=$(docker ps -aq --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME")
        if [[ -n $existing ]]; then
            echo "Project $COMPOSE_PROJECT_NAME already exists. Use test, down or another L4_ID." >&2
            exit 1
        fi
        require_build
        # Only tear down a project this invocation owns. Keep successful 'up' for debugging.
        trap down EXIT
        trap 'exit 130' INT
        trap 'exit 143' TERM
        trap 'exit 129' HUP
        up
        if [[ $1 == run ]]; then check; else trap - EXIT; fi
        ;;
    test)
        require_build
        mkdir -p "$reports"
        running=$("${compose[@]}" ps -q dashboard)
        if [[ -z $running ]]; then
            echo "Start $COMPOSE_PROJECT_NAME with ./run.sh up first." >&2
            exit 1
        fi
        check
        ;;
    url) url ;;
    down) down ;;
    logs) "${compose[@]}" logs --tail 80 ;;
    *) echo 'Usage: ./run.sh prepare|up|run [release|acceptance|full|fast] or ./run.sh test|url|logs|down' >&2; exit 2 ;;
esac
