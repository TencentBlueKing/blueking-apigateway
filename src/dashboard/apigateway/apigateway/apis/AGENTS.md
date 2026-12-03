# API Layer Guide

## Surface and boundary contracts

`api-layers` in `pyproject.toml` enforces independence between `apis.web`,
`apis.open`, `apis.v2.open`, `apis.v2.inner`, and `apis.v2.sync`.

- `apis.web` serves `dashboard-front` and may use Web-specific DTOs.
- `apis.open` is the legacy open API with compatibility response formats.
- `apis.v2.open` is the public v2 open API.
- `apis.v2.inner` serves BlueKing internal callers.
- `apis.v2.sync` serves gateway automation and SDK sync clients.

### Boundary rules

- Do not import another surface's views, serializers or helpers. Keep local
  shaping and compatibility in that surface; extract only shared lower-layer
  behavior.
- Serializers own transport validation and input/output definitions. Views own
  request context, lower-layer calls and response assembly.
- Keep shared validator classes in `apis/validators.py` and shared validation
  functions in `apis/validate.py`. Keep serializer-specific checks on the
  owning serializer.
- Use other top-level API modules for non-validation logic that belongs at the
  API boundary, such as request or response handling. Keep business workflow
  sequencing in `biz`.
- Use `RequestValidationError` for business validation failures with client-safe
  messages. Include the existing field keys when relevant. DRF handles it during
  serializer validation, and the global exception handler preserves HTTP 400 for
  errors raised during request handling or saving.
- Shape queries or batch lower-layer reads instead of per-row serializer lookups.
- Validate identifier ownership alongside permission classes and tenant scope.
  An input gap alone does not establish an authorization bypass.
- Preserve `OKJsonResponse` / `FailJsonResponse` and legacy
  `V1OKJsonResponse` / `V1FailJsonResponse` contracts at their existing boundaries.
- Keep client-visible security errors sanitized; record diagnostic exceptions
  through the existing logger without credential material.
- Keep serializer schema names unique. Existing `Meta.ref_name` overrides are
  supported by drf-spectacular for compatibility.
- Read runtime configuration through `django.conf.settings`. Parse environment
  variables and define defaults in `apigateway/conf/` during settings
  initialization. The `api-settings-only` import contract forbids API modules
  from directly importing `apigateway.common.env` or `environ`; indirect imports
  through lower layers remain allowed. Ruff `TID251` also forbids `os.getenv`
  and `os.environ` in API Python files, including aliased imports and access.
  Both checks run through `uv run make lint-check` using `pyproject.toml`;
  configuration files remain outside the Ruff environment ban.

The temporary `ENABLE_BK_AIDEV_MCP_APPLY_RECORDS_COMPAT` setting defaults to
`False`. Only requests authenticated as `bk_aidev` with this setting enabled
receive the unpaginated MCP permission application record array. Other requests
retain `data: {count, results}`. Changing its environment variable requires
restarting the Dashboard processes so settings are initialized again.

Open and v2 Sync AI backend input uses normalized storage configuration; submitted
secret values are literal. Web masked-secret restoration belongs only to
`web/ai_backend/adapter.py`: it requires an existing matching mask and unchanged
provider/destination origin and auth-header identity. Web configuration CRUD accepts and returns an instances array, including for a
single instance. It does not accept the legacy flat configuration or negotiate
an output format. Match masked credentials by stable instance name within the
same Backend and Stage, never by array position. Web represents at most one auth header per
instance; preserve nonrepresentable-config errors in
`web/ai_backend/presentation.py` instead of silently dropping valid stored fields.

## API consistency and coverage

Open API changes that affect registrations or documentation also require
`apigateway/apigateway/data/AGENTS.md`; it owns consistency paths and commands.
Tests mirror `tests/apis/<surface>/`; URL tests normally use `view_name` and
`resp.json()`. Cover every affected surface and retain intentional differences.

### End-to-end coverage

- When adding an API endpoint or changing its client-visible contract or
  behavior, add or update the affected E2E cases in the same change. Cover
  success and relevant failure cases, and assert the observable business outcome.
- For API v2, use the existing
  [Bruno suite](../../../../../test/README.md#api-v2-业务回归). Update the
  existing `.bru` request for a covered method and path. Add a native `.bru`
  request for a new method and path. Keep business assertions in the request
  file and use Bruno variables to pass data between requests in a workflow.
  Add workflow steps to the ordered API v2 plan so the full collection runs
  them through the standard E2E entrypoint.
- Run the affected E2E cases and report the results. If coverage or verification
  is blocked, identify the affected endpoints or scenarios and explain why.
