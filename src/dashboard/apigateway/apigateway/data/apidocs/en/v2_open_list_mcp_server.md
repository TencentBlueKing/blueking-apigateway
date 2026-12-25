### Description

An MCP server exposes the APIs released to a gateway stage as tools. This endpoint lists public MCP servers. The server, its gateway and its stage must all be active.

- **Search** with a single `keyword`. The search matches part of a server name, title, description, label, resource name or tool name, ignoring case. Use a system name, gateway name or business term such as `bk-job`, `cmdb` or `alarm`. Avoid full sentences like “run a script on my hosts”. If nothing matches, try a synonym or the Chinese name, such as “作业平台” for `job`.
- **Results** appear in order of most recent update. Another page is available if `offset` plus the number of results on this page is less than `data.count`.
- **Connect** using the returned `url`. When `oauth2_public_client_enabled` is `true`, clients can use OAuth2 directly. For app credentials, set the `X-Bkapi-Authorization` header. See `detail_url` for client configuration and permission requests.

Use `gateway.name` to look up the gateway's APIs.

### Input parameters

#### Query parameters

| Name | Type | Required | Description |
| --- | --- | --- | --- |
| keyword | string | No | Search term. Leave empty to list all matching servers. |
| category | string | No | Exact category name |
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
        "labels": [],
        "resource_names": [],
        "tool_names": [],
        "status": 1,
        "protocol_type": "sse",
        "oauth2_public_client_enabled": false,
        "oauth2_personal_client_enabled": false,
        "categories": [
          {
            "name": "official",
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
        "url": "https://mcp.example.com/test/sse",
        "detail_url": "https://apigateway.example.com/mcp-server/2",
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
| updated_by | string | Last editor |
| created_by | string | Creator |
| updated_time | string | Last update time |
| created_time | string | Creation time |
| gateway | object | Gateway ID, name, display name, maintainers and official status |
| stage | object | Stage ID and name |
