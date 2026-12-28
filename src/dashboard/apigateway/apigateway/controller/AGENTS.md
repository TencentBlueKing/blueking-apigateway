# Gateway publication

[Release tasks](tasks/release.py) pass the release to the
[distributor](distributor/etcd.py). The [transformer](transformer.py) builds
Services, Routes and release markers in memory before registry sync starts.
Gateway SSL and proto conversion remain unimplemented. Sync can partially
write etcd. Preserve publish events and the task's handling of exceptions
and `(False, message)` failures.

## Conversion

- [AI Services](convertor/service.py) use proxy plugins without a Service
  upstream. At publication, apply provider endpoints, remove storage-only fields
  and convert timeout seconds to milliseconds. Stage bindings skip the
  resource-kind check. Filter them by [plugin compatibility](../service/plugin/compatibility.py)
  during AI Service conversion.
  Log skipped codes and gateway/Stage IDs without plugin configuration.
- Generate controller-managed AI and OAuth2 plugins from controller state.
  Keep `revoke_flag` through conversion so [publish-only version checks](../apps/data_plane/constants.py)
  do not prevent revocation.
- Standard and AI [routes](convertor/route.py) share `_build_oauth2_plugins`.
  Combine the current gateway switch at publication with snapshot flags from
  [get_released_resource_oauth2_app_flags](../core/managers.py). Any binding of
  `bk-access-token-source` excludes the app channel. Only public/personal
  clients trigger the OAuth2 publish gate. On older data planes, a resource
  with only the app channel falls back to legacy authentication.

## Rollback

[The sync command](management/commands/sync_releases_to_gateway_parallel.py)
selects active gateways. An empty name list does not narrow the selection.
With `--released-since`, either `ReleaseHistory.created_time` or
`Release.updated_time` must reach the cutoff.
Keep dry-run stdout empty for zero matches and check parsed names before
syncing. Database candidates can miss routes. Follow the
[restore procedure](../../../../../docs/design/resource-oauth2-app-access-design.md)
in section 7.4, including the raw etcd scan. Check the
[runbook tests](../tests/integration/controller/management/commands/test_sync_releases_to_gateway_parallel.py).

Cover standard conversion and affected AI, version, plugin and revoke branches
in [controller tests (unit)](../tests/unit/controller/) and [controller tests (integration)](../tests/integration/controller/). For task or distributor changes,
cover synchronization, events, failure propagation and data-plane selection.
