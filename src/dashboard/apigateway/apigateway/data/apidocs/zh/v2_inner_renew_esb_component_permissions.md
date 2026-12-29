### 描述

为目标应用的 ESB 组件权限续期。

### 输入参数

#### 请求参数

| 参数名称 | 参数类型 | 必选 | 描述 |
|---|---|---|---|
| target_app_code | string | 是 | 需要续期的目标应用编码 |
| component_ids | array[int] | 是 | ESB 组件 ID 列表，至少 1 个，最多 100 个 |
| expire_days | int | 否 | 权限有效期（天），可选 0、180、360，默认 180，0 表示永久 |

### 请求参数示例

```json
{
  "target_app_code": "test-app",
  "component_ids": [1, 2],
  "expire_days": 180
}
```

### 响应

续期成功时返回 HTTP 204，无响应体。
