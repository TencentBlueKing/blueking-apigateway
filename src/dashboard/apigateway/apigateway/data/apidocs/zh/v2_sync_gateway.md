### 描述

同步网关。网关不存在时创建，已存在时更新。更新公开网关时请显式传入 `"is_public": true`，否则网关将变为不公开。


### 输入参数

#### 路径参数

| 参数名称         | 参数类型 | 必选 | 描述   |
|--------------| -------- | ---- | ------ |
| gateway_name | string   | 是   | 网关名。创建 AI 网关时须以 `bkai-` 开头；非 AI 网关不能使用 `bkai-` 前缀 |

#### 请求参数

| 参数名称    | 参数类型 | 必选 | 描述                   |
| ----------- | -------- |----| ---------------------- |
| display_name | string/null | 否 | 网关展示名，最长 64 字符；创建时不填或为空默认为 name，更新时不填保持不变，传空值恢复为 name |
| display_name_en | string/null | 否 | 英文展示名，最长 64 字符，以英文字母开头，仅支持英文字母、数字、空格和横杠；不填或为空表示清空 |
| description | string | 否 | 网关描述，最长 512 个字符 |
| description_en | string/null | 否 | 网关英文描述，最长 512 个字符 |
| maintainers | array[string] | 否 | 网关管理员，更新时仅新增管理员 |
| is_public | boolean | 否 | 网关是否公开。新建或更新时省略均设为 `false` |
| status | integer | 否 | 新建网关状态，1 启用（默认），0 停用。更新时忽略 |
| data_planes | array[string] | 否 | 新建网关绑定的数据面名称列表，每个名称最长 32 个字符。省略或传空列表时按部署配置选择 |
| api_type | integer | 否 | 兼容字段，1 为官方，10 为普通。优先使用 `is_official` |
| is_official | boolean | 否 | 是否为官方网关。与 `api_type` 均省略时，新建默认为 `false`，更新时保留原值 |
| user_config | object | 否 | 默认用户认证配置。可选布尔字段 `from_bk_token` 和 `from_username` 分别控制是否使用 bk_token 和用户名认证 |
| allow_delete_sensitive_params | boolean | 否 | 转发到后端时是否删除请求中的敏感参数，默认 `true` |
| kind        | string   | 否  | 网关类型：`normal`（默认）或 `ai`；仅创建时生效 |
| oauth2_app_enabled | boolean | 否 | 是否开启 OAuth 应用通道（Bearer 入口接受用户委托 token 与应用 token）。建议设为 `true`，以使用完整的 bkauth OAuth2 token 认证。新建时默认 `true`，更新时不传则保留当前值。修改后需重新发布才在数据面生效 |


两个展示名字段分别唯一，不区分大小写，并会去除首尾空白。

网关名取自路径参数 `gateway_name`，请求体无需传 `name`。此接口不会保存 `doc_maintainers`，请勿通过该字段更新文档维护人员。

### 请求参数示例

```json
{
    "display_name": "示例网关",
    "display_name_en": "Example Gateway",
    "description": "just for test",
    "maintainers": ["admin"],
    "is_public": true,
    "is_official": false,
    "kind": "normal",
    "oauth2_app_enabled": true
}
```


### 响应示例

```json
{
    "data": {
        "id": 1,
        "display_name": "示例网关",
        "name": "demo",
        "kind": "normal",
        "is_official": false
    }
}
```

### 响应参数说明

| 字段    | 类型   | 描述                               |
| ------- | ------ | ---------------------------------- |
| data    | object | 结果数据，详细信息请见下面说明     |

data

| 参数名称    | 参数类型 | 描述                                     |
| ----------- | -------- | ---------------------------------------- |
| id          | int      | 网关ID                                   |
| name        | string   | 网关名称                                 |
| display_name | string | 网关展示名 |
| kind        | string   | 网关类型：`normal`、`programmable` 或 `ai` |
| is_official | boolean  | 是否为官方网关                           |
