### 描述

按 ID 查询当前用户可见的 MCP Server。应用需要获得本接口的资源权限，调用时同时提供应用和用户凭证。

使用 `v2_open_list_user_mcp_server` 返回的 `id` 查询详情。用户可查看公开的 MCP Server，也可查看自己担任所属网关管理员的非公开 MCP Server。其他用户查询非公开的 MCP Server 时返回 404。MCP Server、所属网关和环境均须启用。

原先通过 `GET /api/v2/open/mcp-servers/{mcp_server_id}/` 查询非公开 MCP Server 的调用方，请改用本接口。

安装时请使用与列表一致的 `install.prompt` 和 `install.headers`。本接口保留 `guideline` 使用指南。

### 输入参数

#### 路径参数

| 参数名称        | 参数类型 | 必选 | 描述           |
| -------------- | ------- | ---- | -------------- |
| mcp_server_id  | int     | 是   | mcp_server ID  |


### 响应示例

```json
{
  "data": {
    "id": 2,
    "name": "test",
    "title": "测试服务",
    "description": "这是一个测试 MCP Server",
    "is_public": true,
    "labels": ["AI", "工具"],
    "categories": [
      {"name": "Official", "display_name": "官方资源"},
      {"name": "Monitoring", "display_name": "监控告警"}
    ],
    "status": 1,
    "protocol_type": "sse",
    "oauth2_public_client_enabled": false,
    "oauth2_personal_client_enabled": false,
    "url": "https://mcp.example.com/prod/api/v2/mcp-servers/test/sse/",
    "install": {
      "headers": {},
      "prompt": "Do not install automatically. This server requires application credentials. Refer the user to https://apigateway.example.com/mcp-market-details/2/ for permissions and manual setup."
    },
    "guideline": "## 使用指南\n...",
    "tools": [
      {
        "id": 1,
        "name": "tool1",
        "tool_name": "custom_tool1",
        "description": "工具1描述",
        "method": "POST",
        "path": "/api/v1/tool1/",
        "schema": {
          "requestBody": {
            "content": {
              "application/json": {
                "schema": {
                  "type": "object",
                  "properties": {
                    "name": {"type": "string"}
                  }
                }
              }
            }
          }
        },
        "verified_user_required": false,
        "verified_app_required": true,
        "resource_perm_required": true,
        "allow_apply_permission": true,
        "labels": ["标签1"]
      }
    ],
    "prompts": [
      {
        "id": 1,
        "name": "prompt1",
        "code": "prompt_code_1",
        "content": "这是 prompt 内容",
        "updated_time": "2025-09-01 00:00:00",
        "updated_by": "admin",
        "labels": ["AI"],
        "is_public": true,
        "space_code": "default",
        "space_name": "默认空间"
      }
    ],
    "prompts_count": 1,
    "maintainers": ["admin"],
    "user_custom_doc": "",
    "updated_time": "2025-09-01 00:00:00 +0800",
    "created_time": "2025-09-01 00:00:00 +0800"
  }
}
```

### 响应参数说明

| 字段    | 类型   | 描述                           |
| ------- | ------ | ------------------------------ |
| data    | object | 结果数据，详细信息请见下面说明 |


#### data

| 参数名称         | 参数类型 | 描述                                                         |
| ---------------- | -------- | ------------------------------------------------------------ |
| id               | int      | mcp_server ID                                                |
| name             | string   | mcp_server 名称                                              |
| title            | string   | mcp_server 中文名/显示名称                                   |
| description      | string   | mcp_server 描述                                              |
| is_public        | boolean  | mcp_server 是否公开                                          |
| labels           | array    | mcp_server 标签                                              |
| categories       | array    | mcp_server 分类列表，每项包含 name（英文标识）和 display_name（显示名称） |
| status           | int      | mcp_server 状态（0：已停用，1：启用中）                      |
| protocol_type    | string   | MCP 协议类型（sse：SSE 协议，streamable_http：Streamable HTTP 协议） |
| oauth2_public_client_enabled   | boolean  | 是否开启 OAuth2 公开客户端模式，开启后将会对 bk_app_code=public 的应用进行授权                                         |
| oauth2_personal_client_enabled   | boolean  | 是否开启 OAuth2 个人客户端模式，开启后将会对 bk_app_code=personal 的应用进行授权                                         |
| url              | string   | mcp_server 访问 URL，根据最低权限级别自适应返回普通 URL 或应用态 URL |
| install | object | 当前 MCP Server 的安装信息 |
| install.headers | object | 安装所需的附加请求头，不含凭证，单租户模式下为 `{}` |
| install.prompt | string | 根据协议和认证方式生成的英文安装指引 |
| guideline        | string   | mcp_server 使用指南                                          |
| tools            | array    | mcp_server 工具列表                                          |
| prompts          | array    | mcp_server Prompts 列表                                      |
| prompts_count    | int      | mcp_server Prompts 数量                                      |
| maintainers      | array    | mcp_server 维护者                                            |
| user_custom_doc  | string   | 用户自定义文档                                               |
| updated_time     | string   | 更新时间                                                     |
| created_time     | string   | 创建时间                                                     |


#### data.tools

| 参数名称               | 参数类型 | 描述                   |
| ---------------------- | -------- | ---------------------- |
| id                     | int      | 资源 ID                |
| name                   | string   | 资源名称               |
| tool_name              | string   | 工具名称（重命名后的名称） |
| description            | string   | 资源描述               |
| method                 | string   | 资源前端请求方法       |
| path                   | string   | 资源前端请求路径       |
| schema                 | object   | 工具的 OpenAPI Schema 定义，详见 data.tools.schema |
| verified_user_required | boolean  | 是否需要认证用户       |
| verified_app_required  | boolean  | 是否需要认证应用       |
| resource_perm_required | boolean  | 是否验证应用访问资源的权限 |
| allow_apply_permission | boolean  | 是否需要申请权限       |
| labels                 | array    | 资源标签列表           |


#### data.tools.schema

工具的 OpenAPI Schema 定义，遵循 [OpenAPI 3.0 Specification](https://swagger.io/specification/) 格式。
包含该工具（资源）的请求参数、请求体、响应等 Schema 描述，可用于自动生成工具调用的参数结构。

| 参数名称      | 参数类型 | 描述                                                                 |
| ------------- | -------- | -------------------------------------------------------------------- |
| parameters    | array    | 路径参数、查询参数等，每个元素包含 name、in、schema、required 等字段  |
| requestBody   | object   | 请求体定义，包含 content（如 application/json）及其 schema            |
| responses     | object   | 响应定义（可选），包含各状态码对应的 schema                          |

> **说明**：schema 内容取决于资源版本中定义的 OpenAPI Schema，若资源未定义 Schema 则返回空对象 `{}`。


#### data.prompts

| 参数名称     | 参数类型 | 描述                          |
| ------------ | -------- | ----------------------------- |
| id           | int      | Prompt ID（第三方平台的唯一标识） |
| name         | string   | Prompt 名称                   |
| code         | string   | Prompt 标识码                 |
| content      | string   | Prompt 内容（私有 Prompt 不返回内容） |
| updated_time | string   | Prompt 更新时间               |
| updated_by   | string   | Prompt 更新人                 |
| labels       | array    | Prompt 标签列表               |
| is_public    | boolean  | Prompt 是否公开               |
| space_code   | string   | Prompt 所在空间标识           |
| space_name   | string   | Prompt 所在空间名称           |
