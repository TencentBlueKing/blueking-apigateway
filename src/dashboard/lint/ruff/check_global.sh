#!/bin/sh
set -e

for config in lint/ruff/global/*.toml; do
    printf 'Checking Ruff rules in %s\n' "$config"
    ruff check --config="$config" --force-exclude -- "$@"
done
