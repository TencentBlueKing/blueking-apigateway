### 描述

主动授权，给应用添加访问网关资源的权限。支持按网关维度或按资源维度授权。

- **网关维度 (gateway)**：授权整个网关的所有资源（包括后续新建资源），无需传 `resource_names`。
- **资源维度 (resource)**：请通过 `resource_names` 指定资源名称。只授权当前网关中匹配的资源。省略该参数、传空数组或所有名称均未匹配时，不授予任何权限，仍返回 HTTP 201。

OAuth2 内置应用 `public` 和 `personal` 的权限由系统管理，不支持通过此接口授权。


### 输入参数

#### 路径参数

| 参数名称         | 参数类型 | 必选 | 描述   |
|--------------| -------- | ---- | ------ |
| gateway_name | string   | 是   | 网关名 |

#### 请求参数

| 参数名称        | 参数类型 | 必选 | 描述                                                                                     |
| --------------- | -------- | ---- |----------------------------------------------------------------------------------------|
| target_app_code | string   | 是   | 待授权应用的 bk_app_code，最长 32 个字符 |
| expire_days     | int      | 否   | 过期时间，单位天；0或不提供时表示永久权限                                                                  |
| grant_dimension | string   | 是   | `gateway` 按网关授权，`resource` 按资源授权。兼容旧值 `api`，等同于 `gateway` |
| resource_names  | array[string] | 否 | 按资源授权时，请提供至少一个有效的资源名称 |

### 请求参数示例

#### 按网关维度授权

```json
{
    "target_app_code": "bk-sops",
    "expire_days": 360,
    "grant_dimension": "gateway"
}
```

#### 按资源维度授权

```json
{
    "target_app_code": "bk-sops",
    "expire_days": 180,
    "grant_dimension": "resource",
    "resource_names": ["get_user", "create_user"]
}
```


### 响应示例

HTTP 201 表示请求已处理，响应不包含实际授权数量。

```json
{
    "data": null
}
```
