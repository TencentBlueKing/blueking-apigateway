# MCP Proxy

## Verification

Run from `src/mcp-proxy` with the Go version in `go.mod`. For code, configuration
or build changes, run focused specs, `make build`, `make lint` and `make test`.
Lint runs without auto-fixes. Report unavailable checks. [CI](../../.github/workflows/mcp-proxy.yml)
runs separate build and integration jobs. A focused run can target one package.

```bash
./bin/ginkgo -r -mod=vendor ./pkg/infra/proxy/...
```

- `make init` installs tools including the matching Ginkgo version. For missing
  or stale vendor files run `make dep`. It tidies modules and regenerates
  `vendor/`. Review changes to `go.mod` and `go.sum`.
- `make test` includes integration specs. The [suite](tests/integration/integration_suite_test.go)
  skips them if the service is unavailable. Check the actual target and report
  executed and skipped specs. The test client honors
  [MCP_PROXY_URL](tests/integration/helper_test.go), while `make integration`
  always checks readiness on localhost port 8889.
- When Docker is available, run `make integration` for routing, authentication,
  tool calls, metrics, request IDs or fixture changes. The [Compose stack](tests/integration/docker-compose.yml)
  uses host ports 3307, 8080 and 8889. The [recipe](Makefile) removes containers
  and volumes with `down -v` before startup and after success. Use
  `make integration-down` for leftovers from this run. Update `tests/integration/init.sql`
  when the required schema or fixture data changes.

## Model and protocol contracts

- Check consumed fields against Dashboard MCP models, sync API and gateway
  definitions. To update DAO mappings, edit the models, rebuild and run
  `./bk-apigateway-mcp-proxy gen -c config.yaml` against a suitable database
  to [generate DAOs](pkg/entity/model/migrate.go) under `pkg/repo/`.
- Select OpenAPI operations by original resource name and expose the configured
  alias. Keep conversion and loading tests aligned. [checkNeedLoad](pkg/mcp/mcp.go)
  currently reloads on version, protocol or raw response changes, or a missing
  desired tool name. Deselection alone or swapping aliases within the same name
  set skips reload. Previously loaded tools can remain. Prompts still refresh.
  Removing a server must close sessions and clear its cache.
- Set [serverInfo.description](pkg/infra/proxy/proxy.go) at SDK server creation,
  capped at 2048 Unicode code points. Description edits and clears take effect
  when the SDK server is recreated. Tool descriptions come from
  the versioned OpenAPI spec.
- A protocol change recreates the SDK server. Empty protocol defaults to SSE.
  Streamable HTTP is stateless. Keep [cross-protocol tests](tests/integration/protocol_cross_test.go)
  aligned. User and application routes use separate
  [SSE handlers](pkg/infra/proxy/proxy.go) and restore gateway-stripped path
  prefixes from their respective URL templates.

## Calls and telemetry

- Preserve [request ID propagation](docs/request_id_propagation.md), including
  HTTP fallbacks when SDK context lacks IDs. Keep logs and metric prefixes
  compatible with Dashboard search and [queries](../dashboard/apigateway/apigateway/service/prometheus/).
  Both [route groups](pkg/server/router.go) verify the gateway JWT before
  `APILogger` runs. Account for this boundary when checking failure logs.
  The tool handler logs successful calls.
- Verify incoming gateway JWTs separately from signing inner JWTs at tool call
  time. [KMS](pkg/config/kms.go) overrides the encryption key and DB credentials
  when enabled. Failure stops startup. Keep secrets out of logs.
- The shared outbound transport initializes once. Later configuration changes
  do not update it. Preserve timeouts and TLS verification for public endpoints.
