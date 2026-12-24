### 描述

按 ID 查询指定网关下保存的 MCP Server 详细配置。仅网关关联应用可调用，无需用户认证。
服务未启用、未公开、没有授权应用或所属环境未发布、已停用时仍可查询。

### 输入参数

#### 路径参数

| 参数名称 | 参数类型 | 必选 | 描述 |
| --- | --- | --- | --- |
| gateway_name | string | 是 | 网关名 |
| mcp_server_id | int | 是 | 从 v2_sync_list_mcp_servers 返回结果中获取的 MCP Server ID |

### 请求参数示例

```json
{
  "gateway_name": "demo",
  "mcp_server_id": 12
}
```

### 响应示例

```json
{
  "data": {
    "id": 12,
    "name": "demo-prod-hosts",
    "stage": {"id": 2, "name": "prod"},
    "title": "",
    "description": "查询业务主机",
    "is_public": false,
    "status": 0,
    "protocol_type": "streamable_http",
    "labels": ["ops"],
    "resource_names": ["get_host_list"],
    "tool_names": ["list_hosts"],
    "oauth2_public_client_enabled": false,
    "oauth2_personal_client_enabled": true,
    "raw_response_enabled": true,
    "category_names": ["DevOps"],
    "tools_count": 1,
    "url": "https://bkapi.example.com/api/bk-apigateway/prod/api/v2/mcp-servers/demo-prod-hosts/mcp/",
    "created_time": "2026-06-01 10:00:00",
    "updated_time": "2026-06-02 10:00:00",
    "target_app_codes": ["bk_itsm"],
    "prompts": [],
    "user_custom_doc": "## 使用说明"
  }
}
```

### 响应参数说明

| 字段 | 类型 | 描述 |
| --- | --- | --- |
| data | object | MCP Server 详细配置 |

#### data

| 参数名称 | 参数类型 | 描述 |
| --- | --- | --- |
| id | int | MCP Server ID |
| name | string | MCP Server 完整名称 |
| stage | object | 所属环境，包含 id（整数）和 name（环境名） |
| title | string | 原始展示名，可能为空字符串 |
| description | string | 服务描述，历史数据可能为 null |
| is_public | bool | 是否公开 |
| status | int | 0：停用，1：启用 |
| protocol_type | string | 连接协议，sse 或 streamable_http |
| labels | array[string] | 标签列表 |
| resource_names | array[string] | 保存的网关资源名列表 |
| tool_names | array[string] | 与 resource_names 按位置对应的工具名列表 |
| oauth2_public_client_enabled | bool | 是否开启 OAuth2 公开客户端模式 |
| oauth2_personal_client_enabled | bool | 是否开启 OAuth2 个人客户端模式 |
| raw_response_enabled | bool | 是否返回原始响应 |
| category_names | array[string] | 已启用分类的英文标识列表 |
| tools_count | int | 工具数量 |
| url | string | 访问地址，不代表服务当前可调用 |
| created_time | string | 创建时间 |
| updated_time | string | 更新时间 |
| target_app_codes | array[string] | 未过期的主动授权应用，按应用编码升序排列，不含申请审批通过的应用及 OAuth2 内置应用 public、personal |
| prompts | array[object] | 关联的 Prompt 配置，无关联时为 `[]` |
| user_custom_doc | string | 自定义使用文档，未配置时为空字符串 |

应用未关联网关返回 403。网关不存在、服务不存在或服务不属于指定网关均返回 404。

### 回写 definition.yaml

按 `stage.name` 定位 `stages[]` 中的环境，更新该环境的 `mcp_servers[]` 条目。
仅去掉 `name` 开头完整的 `{gateway_name}-{stage_name}-` 前缀一次，例如 `demo-prod-hosts` 写为 `hosts`。
若前缀不匹配或短名为空，请人工确认，不要直接同步为新服务。
不要写入只读字段 `id`、`stage`、`tools_count`、`url`、`created_time`、`updated_time`、`prompts`、`user_custom_doc`。

`target_app_codes` 用于追加主动授权，不是全部有权限的应用清单；移除数组中的应用不会撤销已有权限。
写回时仍需满足同步接口的校验要求，包括描述非空、资源列表非空、环境发布及资源 Schema 要求。
