### 描述

查询指定网关下的 MCP Server 列表。仅网关关联应用可调用，无需用户认证。
默认包含所有环境下的服务，包括未启用、未公开、没有授权应用以及环境已停用或未发布的服务。
结果按更新时间倒序排列，时间相同时按 ID 倒序排列。

### 输入参数

#### 路径参数

| 参数名称 | 参数类型 | 必选 | 描述 |
| --- | --- | --- | --- |
| gateway_name | string | 是 | 网关名 |

#### 请求参数

| 参数名称 | 参数类型 | 必选 | 描述 |
| --- | --- | --- | --- |
| stage_name | string | 否 | 精确匹配环境名 |
| status | int | 否 | 0：停用，1：启用，不传则不限 |
| keyword | string | 否 | 模糊匹配完整名称、展示名、描述或标签 |
| limit | int | 否 | 每页条数，默认 10，范围 1～100 |
| offset | int | 否 | 起始偏移量，默认 0，不能为负数 |

### 请求参数示例

```json
{
  "stage_name": "prod",
  "status": 0,
  "keyword": "hosts",
  "limit": 10,
  "offset": 0
}
```

### 响应示例

```json
{
  "data": {
    "count": 1,
    "results": [
      {
        "id": 12,
        "name": "demo-prod-hosts",
        "title": "",
        "stage": {"id": 2, "name": "prod"},
        "status": 0,
        "updated_time": "2026-06-02 10:00:00"
      }
    ]
  }
}
```

### 响应参数说明

| 字段 | 类型 | 描述 |
| --- | --- | --- |
| data | object | 分页结果 |
| data.count | int | 符合筛选条件的服务总数 |
| data.results | array[object] | 本页服务列表 |

#### data.results

| 参数名称 | 参数类型 | 描述 |
| --- | --- | --- |
| id | int | MCP Server ID，用于查询详情 |
| name | string | 完整名称，回写 definition.yaml 时须去掉 `{gateway_name}-{stage_name}-` 前缀 |
| title | string | 原始展示名，可能为空字符串 |
| stage | object | 所属环境，包含 id（整数）和 name（环境名） |
| status | int | 0：停用，1：启用 |
| updated_time | string | 更新时间 |

列表仅返回摘要。导出全部配置时，请遍历所有分页，按每项的 `id` 调用 `v2_sync_retrieve_mcp_server` 获取详细配置。
参数非法返回 400，应用未关联网关返回 403，网关不存在返回 404。
