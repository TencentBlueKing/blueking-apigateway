# Core API

## Verification

Run from `src/core-api` with the Go version in `go.mod`. For code, configuration
or build changes, run affected package tests, `make lint` and `make test`.
Inspect edits from lint (`--fix`). [CI](../../.github/workflows/core-api.yml)
also builds and scans the service. Match the test flags for focused runs.

```bash
go test -mod=vendor -gcflags=all=-l ./pkg/service -count=1
```

- `make init` installs development tools and Git hooks. Run `make dep` after
  dependency changes or for missing or stale vendor files. It runs `go mod tidy`
  and regenerates `vendor/`. Review changes to `go.mod` and `go.sum`.
- After interface changes, run `make mock` with `mockgen` on PATH (installed in
  `bin/`). Regenerate Swagger with `make doc` after annotation or public API changes.

## Compatibility

- Check DAO fields and query semantics against Dashboard models and migrations.
  Check [gateway definitions](../dashboard/apigateway/apigateway/data/apigw-definitions/)
  when public routes change. Keep SQL in the DAO layer.
- [Router groups](pkg/server/router.go) differ in authentication and logging.
  Only micro-gateway uses `APILogger`. It records full non-200 response bodies.
  Open v1 uses legacy `result/code/message/data` responses. Open v2 and
  micro-gateway use `data` or `error`.
- Permission and public-key queries map `sql.ErrNoRows` to 404. Event reporting
  maps all service errors to system errors. Check both service and cache tests
  for ingestion changes. [Report](pkg/service/publish_event.go) rejects release
  histories older than an hour. It checks an in-process cache before inserting
  and caches success afterward. Duplicate keys can still return DAO errors.
- [CacheWithFallback.Get](pkg/cacheimpls/cache_with_fallback.go) can serve stale
  values on retrieval errors except `sql.ErrNoRows`. Typed getters use only the
  primary cache. Preserve the APISIX client cache window when changing the
  early return in [AppPermissionService.Query](pkg/service/app_permission.go).
- `apigateway_core_api_request_duration_milliseconds` currently records
  [microseconds](pkg/middleware/metrics.go). Check dashboards and alerts before
  changing units or names.
- [KMS](pkg/config/kms.go) overrides the auth secret and database credentials
  before validation. Failures stop startup when enabled. Keep production MySQL
  TLS verification enabled.
