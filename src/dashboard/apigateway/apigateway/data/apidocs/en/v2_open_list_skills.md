### Description

Searches the Skill marketplace.

Only Skills in use are returned: built-in Skills, and gateway Skills whose gateway is active and visible to the tenant of the calling app (a global gateway or a gateway of the same tenant). When keyword is not empty, it is matched case-insensitively against the name, display name, description, tag names, and the gateway names and API names called by the current version; a Skill is returned if any of them matches.

Use the returned `skill_id` to call the "download Skill" API.

### Input parameters

#### Request parameters

| Name     | Type   | Required | Description                                                                                                                     |
|----------|--------|----------|---------------------------------------------------------------------------------------------------------------------------------|
| keyword  | string | No       | Search keyword; all Skills are returned when it is empty                                                                         |
| tag      | string | No       | Tag name, case-insensitive exact match                                                                                           |
| type     | string | No       | Type: `platform` for built-in Skills, `gateway` for gateway Skills; all types when omitted                                       |
| order_by | string | No       | Order: `-published_time` most recently published first (default), `-download_count` most downloaded first, `name` by name |
| limit    | int    | No       | Maximum number of items to return, default 10                                                                                    |
| offset   | int    | No       | Starting position in the full unpaginated data, default 0                                                                        |

### Response example

```json
{
  "data": {
    "count": 1,
    "results": [
      {
        "skill_id": "p_bk-apigateway-skill-creator",
        "type": "platform",
        "name": "bk-apigateway-skill-creator",
        "display_name": "APIGateway Skill Creator",
        "description": "Turns a workflow that calls APIs through BlueKing API Gateway into a gateway Skill ...",
        "tags": ["apigateway", "skill-creator"],
        "gateway": null,
        "version": "1.0.0",
        "published_time": "2026-12-04 12:00:00 +0800",
        "related_gateways": [],
        "download_count": 12
      }
    ]
  }
}
```

### Response parameters

| Field | Type   | Description                                |
|-------|--------|--------------------------------------------|
| data  | object | Result data, see the description below     |

#### data

| Name    | Type  | Description                  |
|---------|-------|------------------------------|
| count   | int   | Total count                  |
| results | array | Skills on the current page   |

#### data.results[]

| Name             | Type   | Description                                                                                  |
|------------------|--------|----------------------------------------------------------------------------------------------|
| skill_id         | string | External Skill ID: `p_{name}` for built-in Skills, `g_{gateway_name}_{name}` for gateway Skills |
| type             | string | Type: `platform` for built-in Skills, `gateway` for gateway Skills                           |
| name             | string | Canonical name, also the top-level directory name of the downloaded package                  |
| display_name     | string | Display name                                                                                 |
| description      | string | Description                                                                                  |
| tags             | array  | Tags                                                                                         |
| gateway          | object | Owning gateway, `null` for built-in Skills                                                   |
| version          | string | Current version                                                                              |
| published_time   | string | Publish time of the current version                                                          |
| related_gateways | array  | Gateways called by the current version, each in the same format as `gateway`                 |
| download_count   | int    | Download count                                                                               |

#### data.results[].gateway

| Name         | Type   | Description                                       |
|--------------|--------|---------------------------------------------------|
| name         | string | Gateway name                                      |
| display_name | string | Gateway display name, the gateway name when empty |
