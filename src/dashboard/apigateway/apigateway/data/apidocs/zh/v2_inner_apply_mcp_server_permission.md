### 描述

为目标应用申请一个或多个 MCP Server 的访问权限。成功时返回 HTTP 200，单个申请也返回数组。

### 输入参数

#### 请求参数

| 参数名称 | 参数类型 | 必选 | 描述 |
|---|---|---|---|
| target_app_code | string | 是 | 申请权限的目标应用编码 |
| mcp_server_ids | array[int] | 是 | MCP Server ID 列表，至少 1 个，最多 50 个 |
| applied_by | string | 是 | 申请人 |
| reason | string | 是 | 申请理由 |

### 请求参数示例

```json
{
  "target_app_code": "test-app",
  "mcp_server_ids": [1],
  "applied_by": "admin",
  "reason": "test"
}
```

### 响应示例

```json
{
  "data": [
    {
      "record_id": 101,
      "bk_app_code": "test-app",
      "mcp_server_id": 1,
      "itsm_ticket_id": "102025092210362600001802",
      "approval_url": "https://itsm.example.com/#/ticket/102025092210362600001802"
    }
  ]
}
```

### 响应参数说明

| 字段 | 类型 | 描述 |
|---|---|---|
| data | array | 结果数据 |

#### data[]

| 参数名称 | 参数类型 | 描述 |
|---|---|---|
| record_id | int | 申请记录 ID |
| bk_app_code | string | 蓝鲸应用 ID |
| mcp_server_id | int | MCPServer ID |
| itsm_ticket_id | string | 关联的 ITSM 工单 ID，未关联时为空字符串 |
| approval_url | string | 权限审批 URL；当存在 ITSM 工单时返回 ITSM 单据中心链接，否则返回 MCPServer 权限审批页 URL |
