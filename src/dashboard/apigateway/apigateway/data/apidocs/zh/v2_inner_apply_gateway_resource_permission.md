### 描述

为目标应用申请网关或资源权限。成功时返回 HTTP 201。


### 输入参数

#### 路径参数

| 参数名称            | 参数类型 | 必选 | 描述                  |
|-----------------| -------- | ---- |---------------------|
| gateway_name    | string   | 是   | 网关名称                |

#### 请求参数

| 参数名称 | 参数类型 | 必选 | 描述 |
|---|---|---|---|
| target_app_code | string | 是 | 申请权限的目标应用编码 |
| resource_ids | array[int] | 否 | 资源 ID 列表，`grant_dimension` 为 `resource` 时必填且不能为空 |
| reason | string | 否 | 申请理由 |
| expire_days | int | 否 | 权限有效期（天），可选 0、180、360，默认 180，0 表示永久 |
| grant_dimension | string | 是 | 授权维度，`api` 表示按网关，`resource` 表示按资源 |

### 请求参数示例

```json
{
  "target_app_code": "test-app",
  "resource_ids": [],
  "reason": "",
  "expire_days": 180,
  "grant_dimension": "api"
}
```


### 响应示例

```json
{
  "data": {
    "record_id": 6,
    "itsm_ticket_id": "102025051310362600001802",
    "itsm_ticket_url": "https://itsm.example.com/#/ticket/102025051310362600001802",
    "approval_url": "https://itsm.example.com/#/ticket/102025051310362600001802"
  }
}

```

### 响应参数说明

| 字段    | 类型     | 描述                               |
| ------- |--------| ---------------------------------- |
| data    | object | 结果数据，详细信息请见下面说明     |

#### data

| 参数名称          | 参数类型   | 描述         |
|---------------|--------|------------|
| record_id     | int    | 权限申请单的单据ID |
| itsm_ticket_id | string | 关联的 ITSM 工单 ID，未关联时为空字符串 |
| itsm_ticket_url | string | ITSM 工单地址，未关联工单或未配置地址模板时为空字符串 |
| approval_url | string | 权限审批 URL；优先返回 ITSM 工单地址，否则返回 `{DASHBOARD_FE_URL}/{gateway_id}/permission/apply` |

