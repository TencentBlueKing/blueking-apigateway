# Core models and projections

## AI backends

[BackendConfig.config](models.py) encrypts AI configuration on write and
decrypts on read. Use `get_config_for_display()` to mask credential headers.
For provider changes, check enum choices, the [provider registry](ai_backend.py),
[normalized configuration](backend_config.py), Web adapters, connectivity,
publication, tests and API documentation.

## OAuth2 app access

- All Stages releasing a version share its `ReleasedResource` projections.
  [get_released_resource_oauth2_app_flags](managers.py) derives flags solely
  from the snapshot for projection writes, refresh and route conversion.
  Scope and lookup combine them with the current `Gateway.oauth2_app_enabled`.
- Keep migration `0059` self-contained and retain its database defaults for
  writes by a rolled-back Dashboard. See the [upgrade and rollback procedures](../../../../../docs/design/resource-oauth2-app-access-design.md)
  in sections 6 and 7.4.
- [sync_released_resource](management/commands/sync_released_resource.py)
  with `--oauth2-app-flags` only visits versions referenced by current Releases.
  It creates rows only when a version has no projections. If nine of ten rows
  exist, it refreshes just those nine. This mode returns before normal
  `--force` handling, which deletes and rebuilds projections.

Cover affected model and manager constraints, kinds, configuration, encryption
and masking in [core tests (unit)](../tests/unit/core/) and [core tests (integration)](../tests/integration/core/). Contract changes also need the
affected API, service and controller tests. For migrations run
`uv run make test-migrations` and check affected ordinary behavior as described
in [TESTING.md](../../../TESTING.md). Fast tests exclude migrations.
