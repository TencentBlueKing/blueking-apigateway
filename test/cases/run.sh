#!/bin/bash

if [[ -z ${E2E_KUBE_CONTEXT:-} ]] || ! command -v kubectl >/dev/null; then
    echo "Set E2E_KUBE_CONTEXT to the isolated test cluster and make kubectl available." >&2
    exit 1
fi

# create data file
if [ ! -f data_1K.dat ]
then
    dd if=/dev/zero of=data_1K.dat  bs=1024  count=1
fi

if [ ! -f data_41M.dat ]
then
    dd if=/dev/zero of=data_41M.dat  bs=42991616  count=1
fi

ENV_ARGS=(--env "${1:-local}")
if [[ ${1:-} == *.bru ]]; then
    ENV_ARGS=(--env-file "$1")
fi
if (( $# )); then
    shift
fi

APIGW_E2E_FIXTURE_DIR=$(mktemp -d) || exit 1
export APIGW_E2E_FIXTURE_DIR
# A parent shell must never turn the cluster collection into the release subset.
export APIGW_E2E_MODE=cluster

cleanup() {
    local result=$?
    rm -f "$APIGW_E2E_FIXTURE_DIR/report.json"
    if [[ -f "$APIGW_E2E_FIXTURE_DIR/inputs.json" ]] &&
        ! bash fixtures/run.sh cleanup "$APIGW_E2E_FIXTURE_DIR"; then
        echo "Fixture cleanup failed. Retry with: bash fixtures/run.sh cleanup $APIGW_E2E_FIXTURE_DIR" >&2
        exit 1
    fi
    rm -f "$APIGW_E2E_FIXTURE_DIR/inputs.json"
    rmdir "$APIGW_E2E_FIXTURE_DIR"
    exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Respect an explicit reporter path. The default report lives only for verification.
report="$APIGW_E2E_FIXTURE_DIR/report.json"
report_args=(--reporter-json "$report" --reporter-skip-all-headers --reporter-skip-body)
args=("$@")
for i in "${!args[@]}"; do
    case "${args[i]}" in
        --) break ;;
        --reporter-json)
            report=${args[i+1]:-}
            if [[ $report == -* ]]; then
                report=
            fi
            ;;
        --reporter-json=*) report=${args[i]#*=} ;;
        *) continue ;;
    esac
    if [[ -z $report ]]; then
        echo "--reporter-json requires a file path." >&2
        exit 1
    fi
    report_args=()
done

# Pass an absolute path to keep a file named "requests" distinct from the list command.
if [[ $report != /* ]]; then
    report=$PWD/$report
fi
bru run . -r --sandbox developer --disable-cookies --bail "${ENV_ARGS[@]}" "${report_args[@]}" "$@" &&
    node verify-bruno.js "$report"
