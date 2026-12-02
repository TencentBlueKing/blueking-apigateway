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

## 规范

- 默认：不勾选任何认证方式，并且不需要校验应用权限
- 一个case只测试一项内容
- 测试目录和文件名以`-`分隔，避免用空格

## API v2 业务回归

原有 API v2 请求在现有 Bruno 文件中执行，补充的 29 个注册方法位于 `cases/dashboard/03-v2-native/`。各请求的响应业务断言位于对应 `.bru` 的 `tests` 块。完整回归通过 `v2-native` 标签选择请求，使用 Bruno 运行时变量传递本轮网关、版本、资源和申请记录 ID。发布、回滚、权限和 MCP 的每个 HTTP 步骤均由 Bruno 作为原生请求发出并记录。等待发布传播、权限生效和异步读回时使用有界轮询。

从仓库的 `test/cases` 目录执行。复制现有 Bruno 环境为私有文件并增加下列配置。

```bash
bru run dashboard -r --tags v2-native --sandbox developer --disable-cookies --bail \
  --env-file /path/to/e2e-private.bru
```

在环境文件中开启 `v2_native_enabled: true`。developer sandbox 用于 SDK 的归档压缩和下载内容检查。`--disable-cookies` 使管理请求始终使用显式提供的测试 Cookie，避免 Bruno 自动保存并复用响应中的 Cookie。日常按原命令运行时继续使用原用例参数。单独调试新增请求时，提供路径变量并设置 `v2_native_standalone: true`。可用 `v2_request_body` 和 `v2_expected_status` 设置 JSON 请求体和预期状态。

| 环境变量 | 测试数据 |
| --- | --- |
| `scheme`、`host`、`dashboard_host` | 已部署的 API 和 Dashboard 管理域名 |
| `bk_app_code`、`bk_app_secret` | 能创建独立网关、调用 Inner 和 Sync 的测试管理应用 |
| `test_bk_app_code`、`test_bk_app_secret` | 独立普通测试应用，编码须与管理应用及 Dashboard 的 `DEFAULT_TEST_APP_CODE` 不同 |
| `access_token`、`v2_dashboard_cookie` | MCP 用户令牌和测试网关管理员 Cookie |
| `v2_backend_url` | APISIX 可访问的 httpbin 兼容后端 |
| `v2_maintainer`、`v2_second_maintainer` | 管理员默认为 `admin`，成员删除用例需要第二位用户 |
| `v2_poll_timeout_ms` | 每次异步等待上限，默认 240000 毫秒 |
| `v2_time_fixture_timestamp` | 测试时间在服务端时区下的 Unix 秒数，默认使用 Asia/Shanghai |
| `v2_auth_server_url` | 预期授权服务器地址 |
| `v2_esb_system_id`、`v2_esb_component_id`、`v2_esb_granted_component_id`、`v2_esb_other_component_id`、`v2_esb_app_code` | 隔离 ESB 系统、申请组件、持有短期授权的续期组件、另一系统组件、测试应用 |
| `v2_itsm_ticket_fixtures` | API 和 MCP 各三条待审批记录，分别对应拒绝、取消、批准。详见下方 |
| `v2_monitor_token` | 隔离 Dashboard 的监控回调凭据 |

ITSM 环境变量为包含六条记录的 JSON 数组。每条包含 `kind`（`resource` 或 `mcp_server`）、`record_id`、`ticket_id`、`callback_token`、`gateway_name`、`app_code` 和 `expected_status`（`rejected`、`canceled` 或 `approved`）。各记录使用独立的测试资源或 MCP 服务。复跑前重新创建待审批记录，并确保取消标记在本轮 ITSM 检查期间有效。ESB 复跑前恢复续期组件的短期授权。

完整回归需要 Dashboard、Celery、Core API、Operator、APISIX 和 MCP Proxy。SDK 需要测试上传下载仓库，日志检索需要接入本轮真实 APISIX 访问日志，告警需要 Celery 配置应用请求的日志索引。回归创建本轮唯一的测试网关并在链路末尾删除。提前中止时，可从 Bruno 报告查找本轮网关名，通过测试环境的网关管理入口清理中止前已创建的网关。

API v2 的 86 个注册方法以 Bruno 原生请求报告核对。MCP SSE 的用户态和应用态长连接、会话消息及两条旧消息地址合计六个注册方法暂缓。Streamable HTTP 继续验证两种身份、工具调用及 GET 返回 `405`。
