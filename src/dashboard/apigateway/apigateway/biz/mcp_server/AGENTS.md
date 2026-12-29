# MCP business workflows

- [Tool candidates](../../service/resource_version/schema.py) come from the
  Stage's released standard resources. Legacy `disabled_stages` can leave a
  valid candidate without a callable [route](../../controller/convertor/route.py).
- In [sync_permissions](mcp_server.py), resolve resource IDs from
  `resource_version.data`. An explicit candidate version takes precedence over
  the current Release. Preserve [two-phase cleanup](../../apps/mcp_server/AGENTS.md)
  and the mapping from enabled public/personal clients to MCP app grants and
  from each permitted app to a server-specific virtual app.
- Share Release loading by gateway and Stage. Key tool-dependent results such
  as `get_least_privileges_by_server()` by MCP Server ID.
- For Inner permission lists, callers filter visibility and preload `gateway`
  before [get_permissions](permission.py). The latest ticket can appear alongside an
  older handler. Preserve this [compatibility case](../../tests/integration/biz/mcp_server/test_permission.py)
  and the application, soft-delete and ITSM transitions.

Cover [business tests](../../tests/integration/biz/mcp_server/) and affected API and task
callers, including servers sharing a Stage with different tools, version
changes and permission cleanup.
