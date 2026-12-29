#!/usr/bin/env bash
# Exercise the real make target without building an image or starting containers.
set -euo pipefail

cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export PATH="$tmp:$PATH" TRACE="$tmp/trace"

cat > "$tmp/docker" <<'STUB'
#!/usr/bin/env bash
set -eu
if [[ $1 == build || "$1 $2" == "compose version" ]]; then exit 0; fi
[[ $COMPOSE_PROJECT_NAME == operator-integration-* && $OPERATOR_IMAGE == operator-test:local ]]
case "$1 $2" in
    "compose up")   echo up >> "$TRACE"; exit "$UP" ;;
    "compose down") echo down >> "$TRACE"; exit "$DOWN" ;;
    *) exit 99 ;;
esac
STUB

cat > "$tmp/ginkgo" <<'STUB'
#!/usr/bin/env bash
set -eu
[[ " $* " == *" --fail-on-empty "* && " $* " == *" --require-suite "* ]]
echo test >> "$TRACE"
exit "$SPECS"
STUB
chmod +x "$tmp/docker" "$tmp/ginkgo"

check_run() {
    local expected=$1 calls=$2 result=0
    export UP=$3 SPECS=$4 DOWN=$5
    : > "$TRACE"
    LC_ALL=C make --no-print-directory integration IMG=operator-test:local \
        DOCKER_COMPOSE="docker compose" GINKGO="$tmp/ginkgo" \
        > "$tmp/output" 2>&1 || result=$?

    # GNU Make returns 2 on recipe failure and prints the shell's exit status.
    if [[ $(< "$TRACE") == "$calls" ]]; then
        if (( expected == 0 && result == 0 )); then
            return
        fi
        if (( expected != 0 && result != 0 )) && grep -q "Error $expected$" "$tmp/output"; then
            return
        fi
    fi
    printf 'Expected status %s and calls:\n%s\nActual calls and output:\n' "$expected" "$calls" >&2
    cat "$TRACE" "$tmp/output" >&2
    return 1
}

check_run 7  $'up\ndown'       7 0 0
check_run 9  $'up\ntest\ndown' 0 9 0
check_run 11 $'up\ntest\ndown' 0 0 11
check_run 9  $'up\ntest\ndown' 0 9 11
check_run 0  $'up\ntest\ndown' 0 0 0
