# Dashboard APIs

Preserve each caller's response and error format, especially legacy `open`
versus Web and v2. Use `RequestValidationError` for client-safe business
validation errors with the existing field keys and HTTP 400 behavior.
Check identifier ownership, permissions and tenant scope together. Batch reads
for lists. Read runtime settings through `django.conf.settings`.

For AI backends, Open and v2 Sync accept literal credentials. Web uses an
instances array even for one instance. Only the [Web adapter](web/ai_backend/adapter.py)
restores a matching mask for the same backend, stage, instance name, provider,
destination origin and auth header. Preserve [presentation errors](web/ai_backend/presentation.py)
when stored fields cannot be represented.

## Coverage

- Test every affected surface and its intentional differences. For registration
  or documentation changes, follow the [API data guide](../data/AGENTS.md).
- For a new endpoint or any client-visible contract or behavior change, add or
  update the affected E2E cases in the same change. Assert business outcomes
  for success and relevant failures. Run those cases and report results or
  identify blocked endpoints and scenarios with reasons.
- For v2 use the [Bruno suite](../../../../../test/README.md#api-v2-业务回归).
  Update the existing `.bru` for a covered method and path or add a native
  request for a new one. Keep assertions in the request. Use Bruno variables
  between workflow steps and register those steps in the ordered v2 plan.
  Standalone cases run separately within the same collection.
