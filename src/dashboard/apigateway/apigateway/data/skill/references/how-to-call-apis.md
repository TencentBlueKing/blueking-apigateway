# 调用方式

本文件说明怎么把一次调用发出去、怎么读结果。调哪些资源、参数取什么值，看 SKILL.md。有 bk-cli 时用 bk-cli，没有时直接发 HTTP，步骤和取值都一样。

## 通用规则

- 只传调用说明里列出的参数，步骤说明明确要求传的除外。
- 有 `requestBody` 时发 JSON 正文，`properties` 为空时发 `{}`；没有 `requestBody` 就不发正文。
- 认证凭据不向用户要，不写进参数，也不出现在回复里。认证方式不按参数名猜，按「认证」一节选。

## 使用 bk-cli

```bash
bk-cli api <gateway_name> <method> '<path>' --stage <stage_name> \
  --path '{"id": 123}' \
  --query '{"keyword": "示例", "limit": 10}' \
  --header 'X-Custom:取值' \
  --body '{"name": "示例", "enabled": true}'
```

按调用说明填值，用不到的选项删掉：

| 调用说明 | bk-cli |
| --- | --- |
| `gateway_name`、`method`、`path` | 依次作为三个位置参数 |
| `stage_name` | `--stage`，不写时为 `prod` |
| `in: path` | `--path`，键名等于路径里的 `{参数名}`；也可以直接把值写进路径 |
| `in: query` | `--query` |
| `in: header` | `--header '名字:取值'`，每个请求头写一次 |
| `requestBody` | `--body '<JSON>'`，或 `--body @body.json` 读文件、`--body -` 读标准输入 |

- 值保持 JSON 类型：字符串加双引号，数字、布尔值、对象、数组原样写。
- `--path` 的值只能是字符串、数字或布尔值，会按单个路径段转义，`/` 会变成 `%2F`。
- `--query` 传原值，bk-cli 会做 URL 编码。数组和对象会整体作为一段 JSON 文本传给一个参数；接口要求逗号分隔或重复键时，自己先拼成字符串。
- 有 `--body` 时 `Content-Type: application/json` 由 bk-cli 设置，不要用 `--header` 改。

## 不使用 bk-cli

请求地址是下面的模板填上网关名、环境和接口清单里的路径：

```text
{{ gateway_url_template }}
```

例如接口清单里是 bk-sops、prod、`GET /get_task_list/{bk_biz_id}/`，业务 ID 为 2 时，按调用方提供的凭据选一种写法：

```bash
# access_token
curl -H 'X-Bkapi-Authorization: {"access_token":"<access_token>"}' \
  '{{ example_url }}'

# 个人令牌
curl -H 'Authorization: Bearer <个人令牌>' \
  '{{ example_url }}'
```

- `in: query` 的参数拼在 URL 上，值要自己做 URL 编码；`in: header` 的参数作为同名请求头。
- 有正文时加 `Content-Type: application/json`。

## 认证

按接口清单的认证列选凭据，一次调用只用一种。目标网关的调用文档另有规定时，以文档为准。

- 使用 bk-cli：自动使用当前 context 保存的凭据，不要自己加认证头。凭据不满足接口清单的要求时，请用户换 context 或重新执行 `bk-cli auth login`。
- access_token：放在 `X-Bkapi-Authorization`，值是只含 `access_token` 的 JSON，不要和 `bk_app_code`、`bk_app_secret`、`bk_token` 混传。「用户认证」为「是」时要用带用户身份的 access_token；只要求「应用认证」时用应用身份的即可。
- 个人令牌：只能调用「OAuth2 personal client」为「是」的资源。放在 `Authorization: Bearer <个人令牌>`，不带 `X-Bkapi-Authorization`。

## 返回内容

SKILL.md 里的字段路径（如 `data.task_id`）都相对网关响应体。

使用 bk-cli 时，请求发出后 stdout 是一层 JSON，下文叫“外壳”：`status` 是 HTTP 状态码，`headers` 是网关返回的 `X-Bkapi-*` 等响应头，`data` 是响应体。

```json
{
  "ok": true,
  "status": 200,
  "headers": {"X-Bkapi-Request-Id": "..."},
  "data": {"result": true, "data": {"task_id": 10000}}
}
```

上例的 `data.task_id` 是外壳里的 `data.data.task_id`。不使用 bk-cli 时没有外壳，`data.task_id` 就是 HTTP 响应体里的 `data.task_id`，外壳的 `status`、`headers` 对应 HTTP 状态码和响应头。

按顺序判断：

1. bk-cli 退出码不是 0：请求没有发出去，比如没有凭据、参数写错或网络不通。这时 stdout 为空，stderr 是 `{"ok": false, "error": {"code": ..., "message": ..., "hint": ...}}`。把 `error.message` 告诉用户并停止。
2. HTTP 状态码不是 2xx：停止。bk-cli 这时 `ok` 为 false，退出码仍是 0。
   - 状态码 403 且响应头 `X-Bkapi-Error-Code` 为 `1640301`：应用没有网关接口权限，按 [permissions.md](permissions.md) 申请。网关的错误码同时在响应头 `X-Bkapi-Error-Code` 和响应体 `code` 里。
   - 其他情况：把响应体的 `message` 告诉用户，没有时用响应头 `X-Bkapi-Error-Message`。
3. 响应体表示失败，比如 `result` 为 false：把 `message` 告诉用户并停止。各系统的判断方式以 SKILL.md「异常处理」为准。

接口返回无业务权限（如 IAM 错误码 `9900403`）时，要到业务系统申请，不是网关接口权限，见 [permissions.md](permissions.md)。
