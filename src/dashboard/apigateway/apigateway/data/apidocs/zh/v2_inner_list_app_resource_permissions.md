### 描述

查询目标应用已申请的资源权限。结果按网关名称、资源名称排序，不分页。


### 输入参数

#### 请求参数

| 参数名称              | 参数类型    | 必选 | 描述                  |
|-------------------|---------|----|---------------------|
| target_app_code   | string  | 是  | 待查询权限的目标应用编码，最长 32 个字符，以小写字母开头，仅支持小写字母、数字、下划线和连字符 |
| expire_days_range | int     | 否  | 兼容参数，传入时必须为非负整数。当前仅校验取值，不按过期时间筛选 |


### 响应示例

```json
{
  "data": [
    {
      "id": 1,
      "name": "test",
      "gateway_name": "test",
      "gateway_display_name": "蓝鲸 API 网关",
      "gateway_id": 4,
      "description": "",
      "description_en": "",
      "expires_in": null,
      "permission_level": "normal",
      "permission_status": "owned",
      "permission_action": "",
      "doc_link": ""
    }
  ]
}
```

### 响应参数说明

| 字段    | 类型   | 描述                               |
| ------- | ------ | ---------------------------------- |
| data    | array  | 结果数据，详细信息请见下面说明     |

#### data

| 参数名称              | 参数类型   | 描述   |
|-------------------|--------|------|
| id                | int    | 资源ID |
| name              | string | 资源名称 |
| gateway_name      | string | 网关名称 |
| gateway_display_name | string | 所属网关的展示名 |
| gateway_id        | int/null | 网关 ID，找不到对应网关时为 `null` |
| description       | string | 资源描述 |
| description_en    | string/null | 资源英文描述 |
| expires_in        | int/null | 剩余有效秒数，永久有效或无需权限时为 `null` |
| permission_level  | string | 权限级别 |
| permission_status | string | 权限状态 |
| permission_action | string | 权限操作 |
| doc_link          | string | 文档地址 |
