# MCP persistence and release tasks

- Use `MCPServer.update_resource_names()` and `delete_resource_names()` to
  preserve resource/tool alias pairs. Direct assignment to `resource_names` fails.
- [Publication](../../biz/release/gateway_releaser.py) chains distribution,
  an attempt to add candidate permissions (`delete_stale=False`), then the
  [callback](../../controller/tasks/release.py) that waits for final success.
  The first publish can precreate a Release. The Stage lock serializes permission
  tasks, but a logged failure can leave grants incomplete.
- After success, [tasks.py](tasks.py) reconciles against the current Release.
  Keep the version and newer-publish checks before removing stale grants.
- `sync_mcp_server_after_release()` waits for
  [wait_release_ready](../../service/release/wait.py). After the success event,
  the Release must match the expected version and the Stage must be active.
  Failure or timeout skips the write.

Cover alias parsing, locking, sequencing, readiness and stale tasks across version
changes in [app tests (unit)](../../tests/unit/apps/mcp_server/) and [app tests (integration)](../../tests/integration/apps/mcp_server/). Permission mapping changes
also need [business tests](../../tests/integration/biz/mcp_server/).
