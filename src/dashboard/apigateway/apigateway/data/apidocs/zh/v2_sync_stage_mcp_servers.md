### 描述

同步指定环境的 MCP Server，不存在则创建，存在则更新。每个 MCP Server 都要指定 `status`。

如果环境正在发布，接口先返回 `action=pending` 和 `id=0`。后台任务等待该发布就绪后才会执行创建或更新。发布失败、超过等待时间或被更新版本替代时，本次待处理请求不会写入。

如果环境正在下架，或者网关下架已完成且仍停用，接口返回 `400 FAILED_PRECONDITION`。请恢复发布后重试。

如果数据面已加载新版本，控制面尚未切换且已经超出可等待的范围，接口返回 `400 FAILED_PRECONDITION`。请确认发布状态后重试。


### 输入参数

#### 路径参数

| 参数名称         | 参数类型 | 必选 | 描述  |
|--------------| -------- | ---- |-----|
| gateway_name | string   | 是   | 网关名 |
| stage_name   | string   | 是   | 环境名 |

#### 请求参数

| 参数名称             | 参数类型       | 必选 | 描述                                                |
|------------------| -------------- | ---- |---------------------------------------------------|
| `mcp_servers`    | array[object]      | 是   | MCP Server 配置列表                                   |


mcp_servers 参数说明
每个 mcp_serve 配置对象包含：

| 参数名称       | 参数类型          | 必选 | 描述                                                                     |
|------------|---------------|----|------------------------------------------------------------------------|
| `name`     | string        | 是  | MCP Server 名字 例如： `"mcp1"`(系统会默认转换为 {gateway_name}-{stage-name}-{name}) |
| `title`    | string        | 否  | MCP Server 中文名/显示名称                                                    |
| `description` | string        | 是  | MCP Server 描述                                                           |
| `labels`   | array[string] | 否  | MCP Server 标签                                                          |
| `resource_names` | array[string] | 是  | MCP Server 关联的资源名称列表，不能为空或包含重复值 |
| `tool_names` | array[string] | 否  | MCP Server 工具名称列表，默认等于 resource_names。如果需要对资源进行重命名，可设置此字段，长度必须与 resource_names 一致，且不能重复                                                              |
| `is_public` | bool          | 否  | 是否公开，默认不公开                                                             |
| `status`   | integer          | 是  | 1 表示启用，0 表示停用 |
| `protocol_type` | string       | 否  | MCP 协议类型：sse（默认）、streamable_http                                       |
| `target_app_codes`   | array[string]          | 否  | 主动授权的应用列表                                                              |
| `oauth2_public_client_enabled`     | bool                   | 否  | 是否开启 OAuth2 公开客户端模式，开启后将会对 bk_app_code=public 的应用进行授权，默认不开启                     |
| `oauth2_personal_client_enabled`     | bool                   | 否  | 是否开启 OAuth2 个人客户端模式，开启后将会对 bk_app_code=personal 的应用进行授权，默认不开启                     |
| `raw_response_enabled`     | bool                   | 否  | 是否返回原始响应，开启后 mcp-proxy 将直接返回 API 响应结果，不添加 request_id 等额外信息，默认不开启（Dashboard 创建 MCP Server 时默认开启）                     |
| `category_names`   | array[string]          | 否  | MCP Server 分类名称列表，不传则不更新分类；仅支持已启用的分类。`Official`、`Featured` 仅官方网关可设置，非官方网关传入会被忽略。当前支持的分类：`Uncategorized`（未分类）、`Official`（官方资源）、`Featured`（精选推荐）、`Monitoring`（监控告警）、`ConfigManagement`（配置管理）、`DevOps`（持续交付）、`Emergency`（故障管理）、`Database`（数据服务）、`Automation`（运维自动化）、`Observability`（可观测性）、`Security`（安全合规）、`ResourceOptimize`（资源优化）、`ChaosEngineering`（混沌工程）、`Network`（网络管理）                                                              |


### 请求参数示例

```json
{
  "mcp_servers": [
    {
      "labels": [
        "tag1",
        "tag2"
      ],
      "name": "server1",
      "title": "服务1",
      "resource_names": [
        "resource1",
        "resource2"
      ],
      "tool_names": [
        "tool1",
        "tool2"
      ],
      "is_public": true,
      "description": "description",
      "status": 1,
      "protocol_type": "sse",
      "target_app_codes": [
        "app1",
        "app2"
      ],
      "oauth2_public_client_enabled": false,
      "oauth2_personal_client_enabled": false,
      "raw_response_enabled": false,
      "category_names": [
        "Official"
      ]
    }
  ]
}
```



### 响应示例

```json
{
    "data": [
      {
         "name": "gateway-stage-server1",
          "action": "created",
          "id": 1
      }
      
    ]
}
```


#### 响应参数说明


| 字段    | 类型   | 描述                               |
| ------- | ------ | ---------------------------------- |
| data    | array[object] | 各 MCP Server 的同步结果 |

data

| 参数名称   | 参数类型 | 描述               |
|--------| -------- |------------------|
| id     | integer  | MCP Server ID，等待同步时为 0 |
| name   | string   | MCP Serve name   |
| action | string   | `created` 已创建，`updated` 已更新，`pending` 等待同步 |
