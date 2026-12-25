# Dashboard

Run commands from `src/dashboard` with `uv run` for Python tools. Django runs
from `apigateway/`. Package paths below are relative to `apigateway/apigateway/`.

## Verification

- Follow [TESTING.md](TESTING.md) for setup, test selection, full gates and reuse.
  To match CI, activate EE with `uv run make edition-ee` before lint and tests.
  Setting `EDITION` alone does not activate an overlay. Check the interpreter
  with `uv run python --version` when setting up.
- Python changes require `uv run make lint-check`. `make lint` modifies files.
  See the [lint guide](lint/AGENTS.md) for custom rules and check coverage.
- For dependency changes run `make uv.lock` and `uv lock --check`.
  The optional `make init` also installs developer tools and Git hooks.
- Cover affected workflows, permissions, transactions, audit and side effects.
  For moves between `biz/` and `service/`, run focused tests for both layers
  and affected callers. Service package or export changes also require
  [the public API contract tests](apigateway/apigateway/tests/integration/service/test_public_api_contract.py).

## Ownership

- `apis/` shapes HTTP requests and responses. `biz/` coordinates use cases across
  domains, including which writes commit together and when side effects run.
  `controller/` compiles and distributes releases.
- `service/` provides reusable operations, including multi-model queries. Keep
  workflow decisions with the use case. `service.release.PublishValidator` is
  a legacy exception. Model managers own single-model queries.
- For plugin catalog, binding or conversion changes, see the
  [plugin checklist](apigateway/apigateway/apis/web/plugin/AGENTS.md).
- Preserve credential encryption on write and masking on display. Keep both
  plaintext secrets and encrypted payloads out of responses, logs, exceptions,
  audit events and publish history.
