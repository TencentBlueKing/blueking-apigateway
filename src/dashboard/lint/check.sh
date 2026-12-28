#!/bin/sh
set -e

sh lint/ruff/check_global.sh "$@"
ruff check --config=lint/ruff/scoped/no-legacy-response.toml --force-exclude --ignore-noqa apigateway/apigateway
python3 lint/check_gateway_not_exist.py
python3 lint/check_test_layers.py
