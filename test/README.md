test
=============

存放测试相关的脚本/测试用例等

该目录在部署后，可以执行用以验证功能正确性，相当于集成测试

## run

### config file

准备好

`./cases/environments/e2e.bru`

```
cp cases/environments/dev.bru cases/environments/e2e.bru
vim cases/environments/e2e.bru
```

注意需要生成一个 access_token, 进入 bkssm 容器内

```bash
$ curl -H "X-Bk-App-Code:bk_apigateway" -H "X-Bk-App-Secret:358627d8-d3e8-4522-8f16-b5530776bbb8" http://0.0.0.0:5000/api/v1/auth/access-tokens  -d '
{
  "grant_type": "authorization_code",
  "id_provider": "bk_login",
  "bk_token": "bkcrypt%24gAAAAABoiwnmlllMUYyjdzJUSaL_fH33Xer-KBJHHygVMGK6V_IS12Eudi9V9QuigT2VejBuEsZgztE4zla2eCycplTZ0Ji7Jo06TSveRw0YHmCtH5eYExE%3D"
}'

{
  "code": 0,
  "message": "ok",
  "data": {
    "access_token": "yBnxr6qWvk35FikZMWz2LEkatnxyiL",
    "refresh_token": "ekzDlfS9p7E1SNjNaCLCDtRQ30NBkD",
    "expires_in": 43200,
    "identity": {
      "username": "admin",
      "user_type": "bkuser"
    }
  }
}
```

### run

in bash

```
cd cases && ./run.sh e2e
```

via docker

```
docker build --tag apigateway_test .
docker run --rm apigateway_test:latest
```

### OAuth2 应用通道

`sync/run.sh` 会导入两个网关：`oauth2-app`（应用通道开关打开）和 `oauth2-app-off`（开关关闭）。
`oauth2_app_enabled` 只有 v2 同步接口支持，所以这两个网关使用 apigw-manager 5.x 导入。
对应用例在 `cases/apisix/08-plugins/023-bk-oauth2-app-access/` 和 `cases/dashboard/02-inner-api/25~31`。
`smoke` 等用 apigw-manager 4.x 导入的网关没有传开关，默认开启应用通道，`001-bk-auth` 等现有用例同时验证旧凭证在这类路由上的兼容。

环境要求：

- APISIX 版本不低于 3.16，否则 Dashboard 不下发 OAuth2 插件
- APISIX 配置了 `bk_gateway.hosts.bk-apigateway-api.tmpl`，401 响应的 `WWW-Authenticate` 才带 `resource_metadata`
- `bk_gateway.bk_oauth2.bearer_token_rules` 可不配置，默认前缀为 `^bk[oprs]_`、`^tai_pat_`；如果覆盖，需要包含 `^bkp_`、`^bko_`、`^bkr_`
- bkauth 自省接口可用。对于用例内写死的未知 token（含 `bkp_short`），需返回 200 且 `active=false`。返回非 200 时网关响应 503，相关用例会失败。
- `access_token` 环境变量是有效的旧版 access_token（与 `001-bk-auth` 相同）
- 导入后约 30 秒数据面才加载新版本，需等待后再运行用例

以下变量供需要有效 token 的用例使用。通过 `bru run` 运行时，默认跳过对应变量为空的用例。

- `oauth2_app_delegated_token`：签发给 `test_bk_app_code` 的用户委托 token，audience 只覆盖 `gateway:oauth2-app/api:*`
- `oauth2_app_only_token`：签发给 `test_bk_app_code` 的应用 token，audience 同上；不能覆盖 `smoke` 网关（`36-app-token-audience-mismatch` 用它验证 audience 不匹配）
- `oauth2_app_no_permission_token`：签发给另一个应用的有效应用 token，audience 覆盖 `gateway:oauth2-app/api:app_p1`。该应用没有 `oauth2-app` 的网关授权或 `app_p1` 的资源授权。用例 37 应收到 403 `APP_NO_PERMISSION`。

可用本地 bkauth mock 的 active 响应验证网关链路。上线验收时，在私有 Bruno 环境文件中配置三个实际签发的 token 和 `oauth2_app_tokens_required: true`，缺少 token 时对应用例直接失败。在 `test/cases` 下运行：

```bash
bru run . -r --env-file environments/e2e.bru
```

## 可配置插件 E2E

`sync/run.sh` 使用 apigw-manager 5.x 导入并发布 `plugin-e2e` 测试网关。
用例通过 APISIX 调用发布后的资源，使用集群内的 `httpbin` 回显上游请求。

| 插件 | 数据面断言 |
| --- | --- |
| `api-breaker` | 上游返回 500 后，下一次请求收到配置的熔断状态码、响应体和响应头 |
| `request-validation` | 合法请求到达上游，非法 JSON 字段和缺少必填请求头各自触发配置的拒绝响应 |
| `fault-injection` | 命中条件时返回注入的故障响应，未命中时请求到达上游 |
| `response-rewrite` | 改写上游状态码和响应体，设置新响应头并移除指定上游响应头 |
| `redirect` | 返回配置的 307 和 Location |
| `bk-request-body-limit` | 16 字节请求到达上游，17 字节请求得到网关的 413 错误 |
| `proxy-cache` | 首次请求 MISS，第二次请求 HIT 并复用首次上游响应 |
| `bk-traffic-label` | 只有命中条件的请求向上游发送染色请求头 |
| `uri-blocker` | 大小写不敏感地拦截匹配的 URI，放行同一路由上的其他 URI |
| `bk-query-string-rewrite` | 增加、覆盖、删除 Query 参数，并保留调用方已有的 add 同名参数 |
| `bk-resource-user-rate-limit` | 已认证用户获得首次配额，再次请求被拒绝，同一用户在另一资源上仍有独立配额 |

确保 Dashboard 已初始化这些插件类型，APISIX 已启用对应插件、配置了代理缓存区和限流依赖。
准备好私有 Bruno 环境文件中的 `scheme`、`host` 和有效的用户 `access_token`。
确认发布到数据面后，在 `test/cases` 下用 Bruno CLI 4.3.0 执行：

```bash
bru run apisix/08-plugins/024-configured-plugins --disable-cookies --bail \
  --env-file /path/to/e2e-private.bru
```

按目录顺序串行运行，请求应落到同一个 APISIX 实例，熔断和代理缓存状态由实例维护。
同一用户连续跑多轮时，间隔至少 10 秒以便限流窗口重置。

## 规范

- 默认：不勾选任何认证方式，并且不需要校验应用权限
- 一个case只测试一项内容
- 测试目录和文件名以`-`分隔，避免用空格
