### 描述

轻校验网关 Skill 的声明文件 `declaration.yaml`，供 Skill Creator 等工具在打包上传前自查。

只校验 YAML 和声明字段，与网页上传预检中「声明字段」这一步使用同一套规则和文案：
- YAML 语法；不能使用锚点和别名；顶层必须是键值对；
- 未知字段、必填字段、各字段的格式和长度；
- `uses` 的格式、`${{ }}` 引用的写法、`type` 的类型写法。

不校验网关、环境、资源是否存在和可编排，也不校验版本号是否高于线上版本；这些仍以上传预检为准。

注意：
- 校验通过返回 HTTP 200，`data` 为空对象。
- 声明不通过返回 HTTP 400，`error.details` 一次列出全部字段错误。
- YAML 解析失败时 `error.details` 只有一条，`field` 为 `null`，`message` 中带有出错的行号和列号。
- 请求本身不合法（缺少 `declaration`、为空、是数组或对象、超过 2097152 个字符）时也返回 HTTP 400，但没有 `error.details`；可按 `error.details` 是否非空区分。

### 输入参数

#### 请求参数

| 参数名称    | 参数类型 | 必选 | 描述                                           |
|-------------|----------|------|------------------------------------------------|
| declaration | string   | 是   | `declaration.yaml` 的原文，不超过 2097152 个字符 |

### 请求参数示例

```json
{
    "declaration": "name: demo-check\ndisplay_name: 示例\n..."
}
```

用 bk-cli 调用时，可以把文件内容转成 JSON 后从标准输入传入：

```bash
jq -Rs '{declaration: .}' < demo-check/declaration.yaml \
  | bk-cli api bk-apigateway POST '/api/v2/open/skills/declaration/check/' --body -
```

### 响应示例

校验通过（HTTP 200）：

```json
{
    "data": {}
}
```

声明有多个字段错误（HTTP 400）：

```json
{
    "error": {
        "code": "INVALID_ARGUMENT",
        "message": "Skill 声明校验不通过",
        "details": [
            {
                "code": "INVALID_DECLARATION",
                "message": "版本号应为 major.minor.patch，如 1.0.0：1.0",
                "file": "declaration.yaml",
                "field": "version"
            },
            {
                "code": "INVALID_DECLARATION",
                "message": "未知字段",
                "file": "declaration.yaml",
                "field": "orchestration.steps[0].if"
            },
            {
                "code": "INVALID_DECLARATION",
                "message": "应为 <网关>/<资源>@<环境>：bk-sops-get_task_status",
                "file": "declaration.yaml",
                "field": "orchestration.steps[1].uses"
            }
        ],
        "data": {}
    }
}
```

YAML 解析失败（HTTP 400）：

```json
{
    "error": {
        "code": "INVALID_ARGUMENT",
        "message": "Skill 声明校验不通过",
        "details": [
            {
                "code": "INVALID_DECLARATION",
                "message": "YAML 解析失败：mapping values are not allowed here in \"<unicode string>\", line 2, column 4: b: [1 ^",
                "file": "declaration.yaml",
                "field": null
            }
        ],
        "data": {}
    }
}
```

### 响应参数说明

校验通过时：

| 字段 | 类型   | 描述     |
|------|--------|----------|
| data | object | 空对象 |

校验不通过时：

| 字段  | 类型   | 描述                           |
|-------|--------|--------------------------------|
| error | object | 错误信息，详细信息请见下面说明 |

#### error

| 名称    | 类型   | 说明                         |
|---------|--------|------------------------------|
| code    | string | 错误码，固定为 `INVALID_ARGUMENT` |
| message | string | 错误说明                     |
| details | array  | 声明的全部错误               |
| data    | object | 空对象                       |

#### error.details[]

| 名称    | 类型   | 说明                                                                                     |
|---------|--------|------------------------------------------------------------------------------------------|
| code    | string | 错误码，固定为 `INVALID_DECLARATION`                                                     |
| message | string | 错误说明；自定义规则会带上错误的值                                                       |
| file    | string | 文件名，固定为 `declaration.yaml`                                                        |
| field   | string | 字段路径，数组下标写成 `[n]`，如 `orchestration.steps[1].uses`；不对应字段的错误为 `null` |
