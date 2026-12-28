#!/bin/bash

if [[ -z ${E2E_KUBE_CONTEXT:-} ]] || ! command -v kubectl >/dev/null; then
    echo "Set E2E_KUBE_CONTEXT to the isolated test cluster and make kubectl available." >&2
    exit 1
fi

ENV_ARGS=(--env "${1:-local}")
if [[ ${1:-} == *.bru ]]; then
    file=$1
    if [[ $file != /* ]]; then file=$PWD/$file; fi
    ENV_ARGS=(--env-file "$file")
fi
if (( $# )); then
    shift
fi

runner=$(cd -P "$(dirname "$0")" && pwd) || exit 1
fixture="$runner/fixtures/run.sh"
APIGW_E2E_FIXTURE_DIR=$(mktemp -d) || exit 1
export APIGW_E2E_FIXTURE_DIR
# A parent shell must never turn the cluster collection into the release subset.
export APIGW_E2E_MODE=cluster

cleanup() {
    local result=$?
    rm -f "$APIGW_E2E_FIXTURE_DIR/report.json"
    if [[ -f "$APIGW_E2E_FIXTURE_DIR/inputs.json" ]] &&
        ! bash "$fixture" cleanup "$APIGW_E2E_FIXTURE_DIR"; then
        printf 'Fixture cleanup failed. Retry with: bash %q cleanup %q\n' "$fixture" "$APIGW_E2E_FIXTURE_DIR" >&2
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
    if [[ $report != /* ]]; then report=$PWD/$report; fi
    if [[ ${args[i]} == --reporter-json ]]; then
        args[i+1]=$report
    else
        args[i]="--reporter-json=$report"
    fi
    report_args=()
done

# Bruno resolves the collection from its working directory. Keep user paths relative to the caller.
cd "$runner/../cases" || exit 1
# create data file
if [ ! -f data_1K.dat ]
then
    dd if=/dev/zero of=data_1K.dat  bs=1024  count=1
fi

if [ ! -f data_41M.dat ]
then
    dd if=/dev/zero of=data_41M.dat  bs=42991616  count=1
fi

bru run . -r --sandbox developer --disable-cookies --bail "${ENV_ARGS[@]}" "${report_args[@]}" "${args[@]}" &&
    node verify-bruno.js "$report"
