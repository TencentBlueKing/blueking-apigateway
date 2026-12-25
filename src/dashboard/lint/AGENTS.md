# Dashboard lint

Run from `src/dashboard`. Keep new Dashboard-specific checks, configuration and
scope selection under `lint/`. Register them through [check.sh](check.sh) or a
runner it calls. The [global runner](ruff/check_global.sh) discovers Ruff TOMLs
in `ruff/global/`. Use `ruff/scoped/` for narrower checks. Both inherit
[pyproject.toml](../pyproject.toml). Check edition coverage and exclusions,
including ignored TE sources, when changing scope.

| Entry point | Coverage |
| --- | --- |
| [Ruff hook](../../../.pre-commit-config.yaml) | Fixes staged Python files and runs `check.sh`. Only the global runner uses the supplied paths. |
| `uv run make lint` | Formats and fixes files, runs `check.sh`, ty, import-linter and OpenAPI checks. |
| `uv run make lint-check` | CI checks without fixes, including the separate MCP permission display-name check. Use `uv run ruff format --check` on affected paths for formatting evidence. |

The [Makefile](../Makefile) wires the separate checks. OpenAPI exceptions live in
[config.yaml](openapi/config.yaml). See [API data](../apigateway/apigateway/data/AGENTS.md)
for coverage limits and [publish locks](../TESTING.md#发布锁约束) for the global rule.

[Test layer rules](check_test_layers.py) check test placement, imports and
explicit fixture, client and mock usage in the main and tracked EE sources.
External editions linked or copied into `editions/` are checked through the active overlay
in `tests/`. Activate each affected edition before checking it. Its tests must
use the same layer directories and explicit database declarations.
See [test boundaries](../TESTING.md#测试分层) for the runtime checks and review criteria.

For custom check changes run
`uv run make test-fast TEST_WORKERS=0 TEST_PATHS='apigateway/tests/unit/lint apigateway/tests/integration/lint'`.
For scope changes verify that an in-scope violation fails and a valid or
out-of-scope case passes.
