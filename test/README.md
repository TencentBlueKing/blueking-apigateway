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

`e2e_v2/` 使用 Python 3.10 及以上版本的标准库，通过部署后的网关入口执行 Sync、Open、Inner 和 MCP 协议回归。每个业务模块可独立运行。网关 fixture 采用本轮唯一名称，发布、授权和工具调用都检查读回结果，并在结束时清理本轮创建的网关。

从仓库的 `test` 目录运行完整回归及接口清单审计，先通过本地私有环境文件加载下表变量。审计使用 Dashboard 运行环境已有的 PyYAML。

```bash
python -m e2e_v2.run -v --report /tmp/api-v2-e2e-coverage.json
```

按模块执行时使用同一命令根目录。

```bash
python -m unittest e2e_v2.test_release -v
python -m unittest e2e_v2.test_permissions e2e_v2.test_permission_records -v
python -m unittest e2e_v2.test_mcp e2e_v2.test_mcp_protocol -v
python -m unittest e2e_v2.test_itsm e2e_v2.test_observability -v
```

| 模块 | 业务结果 |
| --- | --- |
| `test_release` | 同步重放、版本查询、两环境升级隔离、快照与草稿、路由删除和回滚 |
| `test_permissions` | 申请、审批、续期、网关与资源授权、回收后的真实调用 |
| `test_permission_records` | API 与 MCP 记录归属、取消、删除和对照记录状态 |
| `test_mcp` | 同步、发现、申请审批、工具别名、schema、参数和版本刷新 |
| `test_mcp_protocol` | 用户态及应用态 SSE、Streamable HTTP 和旧消息地址 |
| `test_itsm` | API 与 MCP 批准、驳回、取消、回调校验和重复回调 |
| `test_discovery` | Open 与 Inner 可见性、精确查询和字段集合 |
| `test_gateway_admin` | 成员删除、审计、网关启停、删除和受保护名称前缀 |
| `test_tools` | 两条公钥兼容地址、Sync 公钥和时间工具 |
| `test_artifacts` | 文档导入及发布、Python SDK 生成、下载和包内容 |
| `test_oauth2` | 资源与 MCP scope、多环境合集、lookup 标记和 OAuth 元数据 |
| `test_esb` | ESB 系统与组件、申请记录归属、授权列表和续期 |
| `test_observability` | 真实请求日志、应用隔离、过滤分页、异步告警回调和记录查询 |

通用环境变量如下。缺少必需配置时相应模块报错，完整执行需要具备所有模块的依赖。

| 变量 | 用途 |
| --- | --- |
| `E2E_GATEWAY_BASE_URL` | `bk-apigateway` 网关环境入口，路径结束于 `/api/bk-apigateway/prod` 等部署路径 |
| `E2E_GATEWAY_HOST` | 可选，直连 Ingress IP 时使用的 Host |
| `E2E_ADMIN_APP_CODE`、`E2E_ADMIN_APP_SECRET` | 可创建测试网关、调用 Inner 并操作相关 Sync 的测试管理应用 |
| `E2E_TEST_APP_CODE`、`E2E_TEST_APP_SECRET` | 不同于管理应用的普通测试应用；权限列表场景要求其不同于 Dashboard 的 `DEFAULT_TEST_APP_CODE` |
| `E2E_BACKEND_URL` | Dashboard 发布的 APISIX 可访问的 httpbin 兼容回显后端 |
| `E2E_MAINTAINER` | 网关管理员用户名，默认 `admin` |
| `E2E_POLL_TIMEOUT`、`E2E_REQUEST_TIMEOUT` | 可选，异步传播和单次请求的秒数上限，默认分别为 120、30 |
| `E2E_DASHBOARD_BASE_URL`、`E2E_DASHBOARD_HOST` | 审批和管理 fixture 所需的 Dashboard 站点入口及可选 Host |
| `E2E_DASHBOARD_COOKIE` | 测试管理员有效登录 Cookie，用于 Web 审批和管理入口 |
| `E2E_USER_ACCESS_TOKEN` | MCP 用户态入口所需的有效用户 access token |
| `E2E_SECOND_MAINTAINER` | 成员删除用例使用的第二个测试用户名 |
| `E2E_SERVER_TIMEZONE` | 时间工具采用的服务端时区，默认 `Asia/Shanghai` |
| `E2E_AUTH_SERVER_URL` | 部署配置的授权服务器地址，用于精确核对 OAuth 元数据 |

平台应用需留有创建本轮测试网关的配额。API 网关、Dashboard、Celery、Core API、Operator、MCP Proxy 和回显后端须就绪。SDK 场景要求可用的测试 PyPI 上传仓库和下载索引。日志场景要求 APISIX 访问日志能被测试检索服务读取，或由受控检索替身接收本轮真实日志后按查询条件返回结果。告警场景还要求 Celery 能查询该日志来源，并在 `BKMONITOR_ALARM_CONFIG` 中配置 `app_request` 的索引。

ITSM 与告警使用以下专属配置。

| 变量 | 用途 |
| --- | --- |
| `E2E_DJANGO_FIXTURE_CMD` | 经过授权的测试环境 Django shell 命令，内容是 JSON argv 数组，Python fixture 源码从标准输入传入 |
| `E2E_MONITOR_TOKEN` | 与测试 Dashboard `BKMONITOR_CALLBACK_TOKEN` 一致的告警回调凭证 |

`E2E_DJANGO_FIXTURE_CMD` 的命令必须读标准输入。Kubernetes 部署可使用以下形式，将占位符替换为目标测试环境。

```bash
export E2E_DJANGO_FIXTURE_CMD='["kubectl","--context=<test-context>","-n","<namespace>","exec","-i","deployment/<dashboard-deployment>","-c","<dashboard-container>","--","bash","/app/bin/env.sh","python","manage.py","shell"]'
```

ITSM 用例通过 API 创建申请，再由上述命令仅为本轮网关、应用和申请 ID 绑定合成外部工单与回调凭证。取消 fixture 写入本轮工单对应的短时 Redis 标记，随后从真实回调 HTTP 入口验证状态和授权。测试管理应用应被测试环境的 `BK_ITSM4_CALLBACK_ALLOWED_APP_CODES` 允许，普通测试应用用于回调来源拒绝的对照。告警用例使用本轮唯一事件 ID 和无匹配日志的错误码，等待异步任务将告警标为 `skipped`，最后按本轮事件和网关清理记录。真实 ITSM 创建工单、真实通知发送及真实日志平台接入的验收结果需要另行记录。

ESB 模块在启用 ESB 的测试环境使用预先准备的隔离数据。

| 变量 | 用途 |
| --- | --- |
| `E2E_ESB_SYSTEM_ID` | 拥有本轮申请组件及续期组件的测试系统 |
| `E2E_ESB_COMPONENT_ID` | 用于创建申请的普通权限组件 |
| `E2E_ESB_GRANTED_COMPONENT_ID` | 已对测试应用授予短期权限的另一组件，用于续期 |
| `E2E_ESB_APP_CODE` | ESB 专属测试应用编码 |
| `E2E_ESB_OTHER_COMPONENT_ID` | 可选，另一系统的组件 ID，用于验证组件归属 |

ESB fixture 的创建、初始化授权及清理归测试环境准备流程负责。重复执行前应恢复续期组件的短期有效期和申请组件的初始状态。使用网关管理 ESB 组件权限的环境还需正确的组件资源绑定。

执行结果应记录目标代码版本、实际镜像、外部依赖及替身范围、执行命令、通过/失败/跳过数量。网关注册的 `method + path` 是接口清单来源。MCP GET 在当前无状态模式下预期 `405` 且 `Allow: POST`，两条旧 `/sse/message` 地址按当前部署验证 `404`，同一有效会话的公布消息地址需成功处理请求。协议拒绝和业务状态都由用例明确断言。

接口清单审计按网关注册 YAML 记录本次请求命中的方法、路径、operation ID 和状态码。完整模式在用例失败、跳过或存在未执行注册时返回非零。局部验收也可附带审计。

```bash
python -m e2e_v2.run -v e2e_v2.test_release --report /tmp/api-v2-release-coverage.json
```

指定模块的审计用于局部验证，仍报告未执行的 operation ID。审计仅匹配配置的网关 origin 和 API v2 前缀，输出保留注册路径及状态。完整运行还须核对业务断言通过、条件环境配置和清理结果。
