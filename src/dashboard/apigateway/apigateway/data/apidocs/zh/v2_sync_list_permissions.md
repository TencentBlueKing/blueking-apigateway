### 描述

按授权维度分页查询网关权限。必须指定 `grant_dimension`，可通过 `bk_app_code` 筛选应用。

### 输入参数

#### 路径参数

| 参数名称 | 参数类型 | 参数位置 | 描述 |
| -------- | -------- | -------- | ---- |
| gateway_name | string | path | 网关名称 |


#### 请求参数

| 参数名称 | 参数类型 | 必选 | 描述 |
| -------- | -------- | ---- | ---- |
| bk_app_code | string | 否 | 应用编码 |
| grant_dimension | string | 是 | 授权维度，`gateway` 为网关，`resource` 为资源 |
| limit | integer | 否 | 每页返回的最大记录数，默认 10 |
| offset | integer | 否 | 跳过的记录数，默认 0 |

### 请求参数示例

```text
?grant_dimension=gateway&limit=10&offset=0
```

### 响应示例

```json
{
    "data": {
        "count": 1,
        "results": [
            {
                "bk_app_code": "bk_apigateway",
                "expires": "2100-01-01T00:00:00Z",
                "grant_dimension": "gateway",
                "id": 1
            }
        ]
    }
}
```

### 响应参数说明

| 字段    | 类型   | 描述                               |
| ------- | ------ | ---------------------------------- |
| data    | object | 结果数据，详细信息请见下面说明     |

data

| 参数名称    | 参数类型 | 描述       |
| ----------- | -------- | ---------- |
| count       | int      | 总数       |
| results     | array    | 权限列表   |

results[]

| 参数名称    | 参数类型 | 描述       |
| ----------- | -------- | ---------- |
| bk_app_code | string   | 应用编码   |
| expires     | string   | 过期时间   |
| grant_dimension | string   | 授权维度   |
| id          | int      | 权限记录 ID     |
| resource_id | int      | 资源 ID(resource 维度时存在)     |
| resource_name | string   | 资源名称 (resource 维度时存在)  |
