# Dashboard lint checks

Run the commands below from `src/dashboard` with the
[Dashboard environment](../AGENTS.md) active.
[`pyproject.toml`](../pyproject.toml) holds the base Ruff and mypy
configuration, as well as import-linter contracts and exceptions.
[`.dockerignore`](../.dockerignore) excludes the entire `lint/` directory from
Dashboard image build contexts.

## Adding custom checks

Put all new Dashboard-specific lint rules, rule configuration, and checker
scripts under `src/dashboard/lint/`. Register each new check through
[`lint/check.sh`](check.sh), either directly or through an existing runner that
it calls. Keep rule-specific commands and scope selection inside `lint/`.
Use the existing `make lint`, `make lint-check`, Ruff pre-commit hook, and CI
lint step for routine execution.

## Rule layout

- [`ruff/global/`](ruff/global/) holds one TOML per project-wide Ruff rule.
  The [global Ruff runner](ruff/check_global.sh) discovers them and checks
  the project root in Make or changed Dashboard Python paths in pre-commit.
- [`ruff/scoped/`](ruff/scoped/) holds rules with a narrower scope and scripts
  that select it. [`no-legacy-response.toml`](ruff/scoped/no-legacy-response.toml)
  enforces the Web/v2 response contract, and the MCP display-name check runs on
  designated serializer classes through `make lint-mcp-permission-display-names`
  and `make lint-check`.
- [`check_gateway_not_exist.py`](check_gateway_not_exist.py) restricts explicit
  use of the gateway-existence exception to the two approved `GatewaySyncApi`
  classes. Both API checks scan edition sources on disk, including Git-ignored
  TE sources, and exclude tests and migrations.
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
