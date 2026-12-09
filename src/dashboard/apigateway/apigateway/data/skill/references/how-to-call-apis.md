# 调用方式

本文件说明怎么发出调用、怎么读结果。调哪些资源、参数取什么值，看 SKILL.md。有 bk-cli 时用 bk-cli，没有时直接发 HTTP。

## 通用规则

- 只传调用说明里列出的参数，步骤说明明确要求传的除外。
- 有 `requestBody` 时发 JSON 正文：schema 是对象时由 `properties` 组成（`properties` 为空时发 `{}`）；是数组等非对象类型时按取值原样发送（如 `["a", "b"]`）。没有 `requestBody` 就不发正文。
- 认证凭据不向用户要，不写进参数，也不出现在回复里。

## 使用 bk-cli

### 认证

查看自带指引：`bk-cli skills read bk-cli-shared --raw`

### 调用

查看自带指引：`bk-cli api -h` 或 `bk-cli skills read bk-cli-api --raw`

### 响应说明

默认响应为封包结构，查看自带指引：`bk-cli skills read bk-cli-api --raw`。SKILL.md 里的字段路径相对网关响应体（封包中的 `data`）。

## 不使用 bk-cli

### 认证

按接口清单的认证列选凭据，一次调用只用一种；目标网关文档另有规定时以文档为准。

#### X-Bkapi-Authorization

```text
# 调用目标 API 开启: 应用认证+用户认证
X-Bkapi-Authorization: {"bk_app_code": "x", "bk_app_secret": "y", "bk_token": "z"}

# 调用目标 API 开启: 应用认证
X-Bkapi-Authorization: {"bk_app_code": "x", "bk_app_secret": "y"}

# 调用目标 API 开启: 用户认证
X-Bkapi-Authorization: {"bk_token": "z"}

# 使用 access_token，可以调用 应用认证+用户认证 或 用户认证接口
X-Bkapi-Authorization: {"access_token": "z"}
```

#### 个人令牌（Bearer token）

仅用于接口清单中「OAuth2 personal client」为「是」的资源，不带 `X-Bkapi-Authorization`：

```text
Authorization: Bearer <token>
```

### 调用

按下面模板填入网关名、环境和接口清单里的路径作为请求地址：

```text
{{ gateway_url_template }}
```

示例（`bk-sops`、`prod`、`GET /get_task_list/{bk_biz_id}/`，`bk_biz_id=2`）：

```bash
# X-Bkapi-Authorization
curl -H 'X-Bkapi-Authorization: {"access_token": "<access_token>"}' \
  '{{ example_url }}'

# 个人令牌
curl -H 'Authorization: Bearer <token>' \
  '{{ example_url }}'
```

- `in: query` 参数拼在 URL 上并做 URL 编码；`in: header` 参数作为同名请求头。
- 有正文时加 `Content-Type: application/json`。

### 响应说明

无封包，SKILL.md 里的字段路径（如 `data.task_id`）相对 HTTP 响应体。按顺序判断：

1. HTTP 状态码非 2xx：停止。
   - 状态码 403 且响应头 `X-Bkapi-Error-Code` 为 `1640301`：缺少网关接口权限，按 [permissions.md](permissions.md) 申请（错误码也在响应体 `code` 中）。
   - 其他情况：告知响应体 `message`，无则用响应头 `X-Bkapi-Error-Message`。
2. 响应体表示业务失败（如 `result` 为 false）：告知 `message` 并停止，判断方式以 SKILL.md「异常处理」为准。

无业务权限（如 IAM 错误码 `9900403`）需到业务系统申请，见 [permissions.md](permissions.md)。

## 文件响应

`responses` 的 `content` 不是 `application/json` 时，接口返回的是文件，正文不是 JSON，没有可取的字段。保存到本地后把文件路径告诉用户，不要把整个文件内容贴进回复。

- 文本文件（`text/*`，如日志）：使用 bk-cli 时，封包中的 `data` 是整个文件内容组成的字符串；不使用 bk-cli 时，HTTP 响应体即文件内容，写入本地文件即可。
- 二进制文件（如 `application/octet-stream`、`application/zip`）：不要用 bk-cli（封包会把非 UTF-8 字节替换掉，导致文件损坏）。按「不使用 bk-cli」的地址和认证方式用 curl 保存，HTTP 状态码非 2xx 时文件里是错误信息，不是要下载的内容：

```bash
curl -sS -o <文件名> -w '%{http_code}\n' -H 'X-Bkapi-Authorization: {"access_token": "<access_token>"}' '<地址>'
```
