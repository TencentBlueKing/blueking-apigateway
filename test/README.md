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

回归用例位于现有 Bruno collection 的 `cases/dashboard/03-v2-regression/`。每个文件可独立运行，跨请求断言验证发布后的真实路由、申请处理后的授权结果和查询读回。网关用例创建本轮唯一的 `bp-e2e-` 网关，结束后清理自有数据。

从仓库的 `test/cases` 目录运行。复制本地 Bruno 环境文件，在私有副本中设定 `v2_regression_enabled: true` 并配置下列数据。

```bash
bru run dashboard/03-v2-regression -r --sandbox developer --env-file /path/to/e2e-private.bru
bru run dashboard/03-v2-regression/01-release.bru --env-file /path/to/e2e-private.bru
```

SDK 用例使用 Bruno developer sandbox 调用 Node 自带的压缩模块，验证归档导入和生成包内容。其余用例也可单独用默认 sandbox 运行。常规 collection 执行由该环境开关控制。

| 用例 | 业务断言 |
| --- | --- |
| `01-release` | 同步重放、两环境发布隔离、版本与草稿、资源移除、分页和回滚 |
| `02-discovery`、`03-gateway-administration` | Open 与 Inner 可见性、精确查询、成员审计、网关和 MCP 启停、删除 |
| `04-tools` | 公钥兼容地址和精确时间转换 |
| `05-mcp` | 同步、发现、应用授权、工具别名与 schema、用户态和应用态 Streamable HTTP、申请记录 |
| `06-permissions` | 审批、续期和回收后的真实调用，申请记录归属、取消和删除 |
| `07-oauth-scopes` | 资源与 MCP scope、环境并集、开关和 OAuth 元数据 |
| `08-esb-permissions` | 系统与组件、申请归属、授权列表和续期 |
| `09-artifacts` | 资源文档导入与发布、SDK 生成、下载和包内容 |
| `00-itsm`、`11-observability` | 真实回调、重复和错误凭据、请求日志的应用隔离和分页、Celery 异步告警 |

| 环境变量 | 测试数据 |
| --- | --- |
| `scheme`、`host`、`dashboard_host` | 已部署的 API 和 Dashboard 管理域名 |
| `bk_app_code`、`bk_app_secret` | 能创建独立网关、调用 Inner 和 Sync 的测试管理应用 |
| `test_bk_app_code`、`test_bk_app_secret` | 独立普通测试应用，应用编码须与管理应用及 Dashboard 的 `DEFAULT_TEST_APP_CODE` 不同 |
| `access_token`、`v2_dashboard_cookie` | 有效 MCP 用户 access token 和测试网关管理员 Cookie |
| `v2_backend_url` | APISIX 可访问的 httpbin 兼容后端 |
| `v2_maintainer`、`v2_second_maintainer` | 管理员默认为 `admin`。成员删除用例需要配置第二位用户 |
| `v2_poll_timeout_ms` | 异步等待上限，默认 240000 毫秒 |
| `v2_time_fixture_timestamp` | 测试时间在服务端时区下的 Unix 时间戳，默认使用 Asia/Shanghai |
| `v2_auth_server_url` | 预期授权服务器地址 |
| `v2_esb_system_id`、`v2_esb_component_id`、`v2_esb_granted_component_id`、`v2_esb_other_component_id`、`v2_esb_app_code` | 隔离 ESB 系统、申请组件、持有短期授权的续期组件、另一系统组件、测试应用 |
| `v2_itsm_ticket_fixtures` | API 与 MCP 各三条待审批记录及工单凭据，参见用例内说明 |
| `v2_monitor_token` | 隔离 Dashboard 的监控回调凭据 |

完整运行需要可用的 Dashboard、Celery、Core API、Operator、APISIX 和 MCP Proxy。管理应用需要足够的测试网关配额，MCP 需要一个启用的分类，SDK 需要测试上传与下载仓库，日志检索需要接入本轮真实 APISIX 访问日志。告警用例需要 Celery 配置应用请求的日志索引，并验证无匹配日志时的 `skipped` 状态。ESB 复跑前恢复短期授权，ITSM 复跑前准备新的待审批记录。外部测试数据的准备和清理由测试环境负责。

MCP SSE 的用户态和应用态长连接、会话消息及两条旧消息地址共六个 HTTP 注册暂缓。Streamable HTTP 的两种身份、POST 工具调用和 GET 返回 `405` 均包含在本套用例。
