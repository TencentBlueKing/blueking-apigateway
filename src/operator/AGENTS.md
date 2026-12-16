# Operator

## Verification

Run from `src/operator` with the Go version in `go.mod`. For Go, configuration,
Docker or CI changes, run affected package tests, `make fmt`, `make lint` and
`make test`. Inspect edits from both formatting and lint (`--fix`). Use
`make init` to install local tools for focused runs like this one.

```bash
bin/ginkgo -v pkg/core/committer
```

- Run `make integration` for runtime wiring, real etcd watch or sync, version
  probes, Docker startup or fixture changes. It builds the image and runs
  [Docker Compose](tests/integration/docker-compose.yml). Check that specs ran,
  their results and any leftover containers. In the [recipe](Makefile), cleanup
  can mask setup failure and a failed Ginkgo run can skip cleanup.
- [CI](../../.github/workflows/operator.yaml) runs lint, a scan, unit tests and
  integration tests. For configuration changes, check both `config.yaml.tpl`
  and [configuration loading](pkg/config/config.go).
- Open resource diagnostics use `httpServer.authPassword`. [Profiling routes](pkg/server/server.go)
  use separate `httpServer.pprof` credentials on both listeners, even outside
  debug mode. Incomplete profiling credentials trigger a new pair at startup.
- Cover affected recovery, timer, retry, concurrency, write order, version/schema
  selection and virtual-stage behavior in tests.

## Watch and release semantics

- [The elected leader](pkg/core/runner/etcd.go) watches `dashboard.etcd` and writes
  to `apisix.etcd`. Keep their clients and prefixes distinct. Preserve trailing
  separators for stage prefixes and the ID truncation and hashing in `pkg/biz`.
- On compacted or future revisions, the [control-plane watcher](pkg/core/registry/apigw.go)
  resets its revision on exit. [EventAgent](pkg/core/agent/agent.go) reopens the
  watch. The [data-plane cache](pkg/core/registry/apisix.go) explicitly runs
  `fullSync` in its own recovery path.
- [Watch events and output](pkg/constant/apisix.go) support different resource
  types. SSL can appear in stage output without triggering a watch update.
  Ordinary non-global DELETE events are skipped. A `_bk_release` PUT with
  `publish_id=-2` queues deletion immediately. Other marker events, including
  raw DELETE, flush ready work without adding a timer entry.

## Synchronization

- [Commits](pkg/core/committer/committer.go) serialize stages per gateway.
  Parse and sync failures requeue up to `maxStageRetryCount`.
  After successful sync the reporter releases the channel token, even for
  skipped reports or failed probes. Preserve cancellation and token release on
  error paths. An etcd write alone cannot establish APISIX load success.
- `operator.gatewaySyncConcurrency` bounds stage syncs through writes and delays.
  [Global sync](pkg/core/synchronizer/synchronizer.go) runs exclusively and
  updates plugin metadata and the virtual stage without the stage probe.
- Preserve [write ordering](pkg/core/store/store.go). Put SSL, then services,
  wait `etcdPutInterval`, then put routes. Every non-nil put diff incurs the
  wait, even with no routes. Delete routes, then SSL. If services need deletion,
  wait `etcdDelInterval` before removing them.
