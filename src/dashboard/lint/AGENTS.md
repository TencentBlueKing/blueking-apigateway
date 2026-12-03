# Dashboard lint checks

This directory holds custom Dashboard checks and their configuration. Run the
commands below from `src/dashboard` with the [Dashboard environment](../AGENTS.md)
active. [`pyproject.toml`](../pyproject.toml) holds the base Ruff and mypy
configuration, as well as import-linter contracts and exceptions.
[`.dockerignore`](../.dockerignore) excludes the entire `lint/` directory from
Dashboard image build contexts.

## Rule layout

- [`ruff/global/`](ruff/global/) holds one TOML file per project-wide Ruff
  rule. The [shared runner](ruff/check_global.sh) discovers each TOML and runs
  it separately. `make lint` and `make lint-check` pass the project root.
  The Ruff pre-commit hook passes only changed Dashboard Python paths.
- [`ruff/scoped/`](ruff/scoped/) holds rules that need a narrower scope
  and the scripts that select it. The MCP display-name check runs on the
  designated serializer classes through `make lint-mcp-permission-display-names`
  and `make lint-check`.
- Ruff TOMLs in both directories inherit the base config via
  `extend = "../../../pyproject.toml"`. Set rule-specific options and
  exemptions for the intended scope. The [stage publish-lock notes](../TESTING.md#发布锁约束)
  describe how the project-wide lock rule interacts with the API-only checks.
- [`openapi/`](openapi/) holds the API consistency checker and its adjacent
  [`config.yaml`](openapi/config.yaml). Update that file for known exceptions,
  backend exclusions, and pagination parameter names. The
  [API data guide](../apigateway/apigateway/data/AGENTS.md) describes the
  registration and documentation scope.

## Run checks

- `uv run make lint-check` runs Ruff, mypy, import-linter, and OpenAPI
  consistency checks without modifying source files. For formatting evidence,
  use `uv run ruff format --check` with the affected Python paths.
- `uv run make lint` formats and auto-fixes files. Use it when those edits
  are intended.
- `uv run make lint-openapi` runs the OpenAPI check alone.
  `uv run make lint-openapi-help` lists the available options.
- For changes to custom checks, run
  `uv run make test-fast TEST_WORKERS=0 TEST_PATHS=apigateway/tests/lint`.
  When changing a rule's scope, verify that an in-scope violation fails and
  a valid or out-of-scope case passes.
