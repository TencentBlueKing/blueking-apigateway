### Description

An MCP server exposes the APIs released to a gateway stage as tools. This endpoint lists public MCP servers. The server, its gateway and its stage must all be active.

This endpoint requires app credentials. No separate permission grant is needed to list servers. Listing a server does not grant access to its tools.

- **Search** with a single `keyword`. The search matches part of a server name, title, description, label, resource name or tool name, ignoring case. Use a system name, gateway name or business term such as `bk-job`, `cmdb` or `alarm`. Avoid full sentences like “run a script on my hosts”. If nothing matches, try a synonym or the Chinese name, such as “作业平台” for `job`.
- **Official servers** can be found with `keyword=job&is_official=true`. The filter checks the active `Official` category on the server. `gateway.is_official` describes the gateway separately.
- **Results** appear in order of most recent update. Another page is available if `offset` plus the number of results on this page is less than `data.count`.
- **Install** the selected server only when the user requests it. Follow `install.prompt` to connect to `url` in the current client. Prefer OAuth2 public client authorization when available. If personal tokens are supported, you can also set `Authorization: Bearer <personal_token>` with a token authorized for this server. If neither method is enabled, visit `detail_url` for app configuration and permission requests.
- **Multi-tenant deployments** return the request's `X-Bk-Tenant-Id` and the forwarding header `X-Bkapi-Allowed-Headers` in `install.headers`. Verify the target tenant matches the request tenant before adding these headers to the client.

Use `gateway.name` to look up the gateway's APIs.

### Input parameters

#### Query parameters

| Name | Type | Required | Description |
| --- | --- | --- | --- |
| keyword | string | No | Search term. Leave empty to list all matching servers. |
| category | string | No | Exact category name |
| is_official | boolean | No | `true` for official servers, `false` for non-official servers. Omit or leave empty for both. |
| limit | int | No | Maximum number of results per page. Defaults to 10. |
| offset | int | No | Number of results to skip. Defaults to 0. |

### Response example

```json
{
  "data": {
    "count": 1,
    "results": [
      {
        "id": 2,
        "name": "test",
        "title": "Example server",
        "description": null,
        "is_public": true,
        "is_official": true,
        "labels": [],
        "resource_names": [],
        "tool_names": [],
        "status": 1,
        "protocol_type": "sse",
        "oauth2_public_client_enabled": false,
        "oauth2_personal_client_enabled": false,
        "categories": [
          {
            "name": "Official",
            "display_name": "Official"
          }
        ],
        "stage": {
          "id": 3,
          "name": "prod"
        },
        "gateway": {
          "id": 2,
          "display_name": "Example gateway",
          "name": "example",
          "maintainers": [
            "admin"
          ],
          "is_official": true
        },
        "tools_count": 0,
        "url": "https://mcp.example.com/prod/api/v2/mcp-servers/test/sse/",
        "detail_url": "https://apigateway.example.com/mcp-market-details/2/",
        "install": {
          "headers": {},
          "prompt": "Do not install automatically. This server requires application credentials. Refer the user to https://apigateway.example.com/mcp-market-details/2/ for permissions and manual setup."
        },
        "updated_by": "admin",
        "created_by": "admin",
        "updated_time": "2025-09-01 00:00:00 +0800",
        "created_time": "2025-09-01 00:00:00 +0800"
      }
    ]
  }
}
```

### Response parameters

| Field | Type | Description |
| --- | --- | --- |
| data.count | int | Total number of matching servers |
| data.results | array | Servers on the current page |

#### data.results[]

| Field | Type | Description |
| --- | --- | --- |
| id | int | MCP server ID |
| name | string | Server name |
| title | string | Display name |
| description | string | Server description. May be `null` if unset. |
| is_public | boolean | Whether the server is public |
| is_official | boolean | Whether the server belongs to the active `Official` category |
| labels | array | Server labels |
| resource_names | array | Gateway resource names |
| tool_names | array | Tool names in the same order as `resource_names` |
| status | int | 1 for active, 0 for disabled |
| protocol_type | string | `sse` or `streamable_http` |
| oauth2_public_client_enabled | boolean | Whether the server supports OAuth2 public clients |
| oauth2_personal_client_enabled | boolean | Whether the server supports OAuth2 personal clients |
| categories | array | Categories with a name and display name |
| tools_count | int | Number of tools |
| url | string | Connection URL for the required access level |
| detail_url | string | Server details page |
| install | object | Installation information for this server |
| install.headers | object | Additional headers without credentials. Empty (`{}`) in single-tenant mode |
| install.prompt | string | English installation instructions based on the transport and authentication options |
| updated_by | string | Last editor |
| created_by | string | Creator |
| updated_time | string | Last update time |
| created_time | string | Creation time |
| gateway | object | Gateway ID, name, display name, maintainers and official status |
| stage | object | Stage ID and name |
