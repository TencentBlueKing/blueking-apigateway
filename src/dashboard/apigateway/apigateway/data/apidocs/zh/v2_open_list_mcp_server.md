### 描述

MCP Server 将网关某个环境中已发布的资源作为工具提供给客户端。本接口只返回公开且已启用的 MCP Server，所属网关和环境也必须已启用。

调用本接口需要应用凭证，无需申请本接口的资源权限。查询结果不代表已获得目标 MCP Server 的调用权限。

- **搜索**时，给 `keyword` 传入单个关键词，如“作业平台”、`bk-job` 或 `cmdb`。接口对服务名称、标题、描述、标签、资源名和工具名做模糊匹配，不区分大小写。建议使用系统名、网关名或业务关键词，避免输入“帮我在主机上执行脚本”这样的整句。没有结果时，可换用英文或同义词，例如将“告警”换成 `alarm` 或“监控”。
- 使用 `keyword=job&is_official=true` 可搜索蓝鲸官方提供的作业平台 MCP Server。官方标志取决于服务是否关联已启用的 `Official` 分类，`gateway.is_official` 表示所属网关是否为官方网关。
- **结果**按更新时间从新到旧排列。如果 `offset` 加上本页条数小于 `data.count`，还有下一页。
- **安装**时，仅在用户要求安装所选服务后，按 `install.prompt` 使用当前客户端的配置格式连接 `url`。优先使用公开客户端 OAuth2 授权。支持个人令牌时，也可使用已获该服务授权的令牌设置 `Authorization: Bearer <personal_token>`。两种方式均未开启时，通过 `detail_url` 查看应用接入配置和权限申请入口。
- **多租户**模式下，`install.headers` 包含当前请求的 `X-Bk-Tenant-Id` 和用于透传该头的 `X-Bkapi-Allowed-Headers`。确认目标租户与请求租户一致后，将这些头加入客户端配置。

可使用结果中的 `gateway.name` 继续查询该网关的 API。

### 输入参数

#### 请求参数

| 参数名称 | 参数类型 | 必选 | 描述                           |
| -------- | -------- | ---- |------------------------------|
| keyword  | string   | 否   | 搜索关键字，模糊匹配 MCPServer 名称、标题、描述、标签、资源名或工具名；为空时返回全部 |
| category | string   | 否   | 分类名称，精确过滤 MCPServer 所属分类      |
| is_official | boolean | 否 | `true` 仅返回官方服务，`false` 仅返回非官方服务，不传或传空则不限制 |
| limit    | int      | 否   | 最大返回条目数量，默认为 10              |
| offset   | int      | 否   | 相对于完整未分页数据的起始位置，默认为 0        |


### 响应示例

```json
{
  "data": {
    "count": 1,
    "results": [
      {
        "id": 2,
        "name": "test",
        "title": "测试服务",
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
          {"name": "Official", "display_name": "官方"},
          {"name": "ai", "display_name": "AI"}
        ],
        "stage": {
          "id": 3,
          "name": "prod"
        },
        "gateway": {
          "id": 2,
          "display_name": "bk-esb",
          "name": "bk-esb",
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

### 响应参数说明

| 字段    | 类型   | 描述                               |
| ------- | ------ | ---------------------------------- |
| data    | object | 结果数据，详细信息请见下面说明     |


#### data

| 参数名称 | 参数类型 | 描述 |
| --- | --- | --- |
| count | int | 匹配的 MCP Server 总数 |
| results | array | 当前页的 MCP Server 列表 |

#### data.results[]

| 参数名称             | 参数类型    | 描述                                                     |
|------------------|---------|--------------------------------------------------------|
| id               | int     | mcp_server ID                                          |
| name             | string  | mcp_server 名称                                          |
| title            | string  | mcp_server 中文名/显示名称                                    |
| description      | string  | mcp_server 描述                                          |
| is_public        | boolean | mcp_server 是否公开                                        |
| is_official | boolean | MCP Server 是否关联已启用的 `Official` 分类 |
| labels           | array   | mcp_server 标签                                          |
| resource_names   | array   | mcp_server 资源名称                                        |
| tool_names       | array   | mcp_server 工具名称，与 resource_names 一一对应              |
| status           | int     | mcp_server 状态（0：已停用，1：启用中）                             |
| protocol_type    | string  | MCP 协议类型（sse：SSE 协议，streamable_http：Streamable HTTP 协议） |
| oauth2_public_client_enabled   | boolean | 是否开启 OAuth2 公开客户端模式，开启后将会对 bk_app_code=public 的应用进行授权                                         |
| oauth2_personal_client_enabled   | boolean | 是否开启 OAuth2 个人客户端模式，开启后将会对 bk_app_code=personal 的应用进行授权                                         |
| categories      | array  | mcp_server 分类列表，每项包含 name（英文标识）和 display_name（显示名称） |
| tools_count      | int     | mcp_server 工具数量                                        |
| url              | string  | mcp_server 访问 URL，根据最低权限级别自适应返回普通 URL 或应用态 URL |
| detail_url       | string  | mcp_server 网关站点详情地址                                    |
| install | object | 当前 MCP Server 的安装信息 |
| install.headers | object | 安装所需的附加请求头，不含凭证，单租户模式下为 `{}` |
| install.prompt | string | 根据协议和认证方式生成的英文安装指引 |
| updated_by       | string  | 更新人                                                    |
| created_by       | string  | 创建人                                                    |
| updated_time     | string  | 更新时间                                                   |
| created_time     | string  | 创建时间                                                   |
| gateway          | object  | mcp_server 网关信息                                        |
| stage            | object  | mcp_server 环境信息                                        |


#### data.results[].gateway

| 参数名称          | 参数类型    | 描述           |
|---------------|---------|--------------|
| id            | int     | 网关 ID        |
| name          | string  | 网关名称         |
| display_name | string | 网关展示名，1.25 返回网关名称 `name` |
| maintainers   | array   | 网关管理员        |
| is_official   | boolean | 是否为官方网关      |


#### data.results[].stage

| 参数名称          | 参数类型    | 描述    |
|---------------|---------|-------|
| id            | int     | 环境 ID |
| name          | string  | 环境名称  |

