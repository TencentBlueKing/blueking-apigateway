# L5 集群端到端测试

按[项目测试分层](../../TESTING.md)，在已部署的隔离 Kubernetes 集群执行
[共享 Bruno 用例](../README.md)。以下命令均在仓库根目录执行。
原 `test/cases/run.sh` 改用 [test/l5/run.sh](run.sh)，原 `test/sync/run.sh` 改用
[test/l5/sync.sh](sync.sh)。构建镜像时指定 [Dockerfile](Dockerfile)，保留 `test/` 作为构建上下文。
仅需本地跨组件回归时可使用 [L4](../l4/README.md)。

## 准备环境

本机直接运行需要 Bash、Node.js、Bruno CLI 和 kubectl。建议与测试镜像保持一致，
使用 Node.js 24.15.0 和 Bruno CLI 3.4.2。旧版 CLI 可能不支持 `--reporter-skip-body`。
复制模板并填写隔离测试环境的地址、凭据和测试应用。私有文件不要提交。

```bash
cp -n test/cases/environments/dev.bru test/cases/environments/e2e.bru
```

在测试环境的 bkssm 容器内，用本次测试的应用凭据和登录票据获取
`access_token`。

```bash
curl -H 'X-Bk-App-Code: <test app code>' -H 'X-Bk-App-Secret: <test app secret>' \
  -H 'Content-Type: application/json' http://0.0.0.0:5000/api/v1/auth/access-tokens \
  --data '{"grant_type":"authorization_code","id_provider":"bk_login","bk_token":"<test login token>"}'
```

确认目标域名指向隔离测试环境后，用 Docker 导入并发布测试网关。此命令按域名写入，
不读取 kubectl context，请先核对目标和现有网关。已有匹配的测试数据时可跳过。

```bash
test/l5/sync.sh example.com
```

## 运行

在已有 `kubectl` 的机器上指定隔离测试集群，环境文件中的服务域名也应指向该集群。
默认通过 `default` 命名空间中的
`bk-apigateway-dashboard` Deployment 执行 Django 测试数据准备，需要该 Deployment
的读取权限和 Pod 的读取、执行权限。自定义部署可设置
`E2E_KUBE_NAMESPACE` 和 `E2E_DASHBOARD_DEPLOYMENT`。

```bash
E2E_KUBE_CONTEXT=minikube test/l5/run.sh e2e
```

集群入口固定使用 `APIGW_E2E_MODE=cluster`，忽略父进程遗留的发布子集模式。
Bruno 成功后还会[校验全量覆盖](../cases/verify-bruno.js)。缺少独立请求或业务计划步骤都会失败。
默认临时报告随夹具一起清理。如需保留报告，可用 `--reporter-json <文件路径>` 指定报告的位置。
文件路径不能为空。自定义路径同样执行全量覆盖校验。请妥善保护报告。
环境文件和 JSON 报告的相对路径均从调用目录解析。

无需集群即可检查集群入口的报告路径与覆盖校验。从仓库根目录执行
`node --test test/l5/checks/cluster-reporter.test.js`。

在容器内也执行同一个入口。以下为 Linux 主机示例，容器内须能访问测试集群
API 和测试域名。使用已经配置好测试集群凭据的容器可读 kubeconfig，以及与
容器架构匹配的现有 `kubectl`。私有 Bruno 环境文件通过只读挂载提供。

```bash
docker build --tag apigateway_test -f test/l5/Dockerfile test
docker run --rm --network host \
  -e E2E_KUBE_CONTEXT=minikube -e KUBECONFIG=/e2e-kubeconfig \
  -v /path/to/test-kubeconfig:/e2e-kubeconfig:ro \
  -v "$(command -v kubectl):/usr/local/bin/kubectl:ro" \
  -v /path/to/e2e-private.bru:/app/cases/environments/e2e.bru:ro \
  apigateway_test:latest
```

## OAuth2 应用通道

[sync.sh](sync.sh) 会导入两个网关：`oauth2-app`（应用通道开关打开）和 `oauth2-app-off`（开关关闭）。
`oauth2_app_enabled` 只有 v2 同步接口支持，所以这两个网关使用 apigw-manager 5.x 导入。
对应用例在 `test/cases/apisix/08-plugins/023-bk-oauth2-app-access/`、
`test/cases/dashboard/00-standalone/02-oauth2/` 和 Dashboard API v2 链路中。
`smoke` 等用 apigw-manager 4.x 导入的网关没有传开关，默认开启应用通道，`001-bk-auth` 等现有用例同时验证旧凭证在这类路由上的兼容。

环境要求：

- APISIX 版本不低于 3.16，否则 Dashboard 不下发 OAuth2 插件
- APISIX 配置了 `bk_gateway.hosts.bk-apigateway-api.tmpl`，401 响应的 `WWW-Authenticate` 才带 `resource_metadata`
- `bk_gateway.bk_oauth2.bearer_token_rules` 可不配置，默认前缀为 `^bk[oprs]_`、`^tai_pat_`；如果覆盖，需要包含 `^bkp_`、`^bko_`、`^bkr_`
- bkauth 自省接口可用。对于用例内写死的未知 token（含 `bkp_short`），需返回 200 且 `active=false`。返回非 200 时网关响应 503，相关用例会失败。
- `access_token` 环境变量是有效的旧版 access_token（与 `001-bk-auth` 相同）
- 导入后约 30 秒数据面才加载新版本，需等待后再运行用例

全量运行前需要配置以下测试 token。缺少 token 时，对应用例会报告配置错误。

- `oauth2_app_delegated_token`：签发给 `test_bk_app_code` 的用户委托 token，audience 只覆盖 `gateway:oauth2-app/api:*`
- `oauth2_app_only_token`：签发给 `test_bk_app_code` 的应用 token，audience 同上；不能覆盖 `smoke` 网关（`36-app-token-audience-mismatch` 用它验证 audience 不匹配）
- `oauth2_app_no_permission_token`：签发给另一个应用的有效应用 token，audience 覆盖 `gateway:oauth2-app/api:app_p1`。该应用没有 `oauth2-app` 的网关授权或 `app_p1` 的资源授权。用例 37 应收到 403 `APP_NO_PERMISSION`。

本地可用 bkauth mock 的 active 响应验证网关链路。上线验收使用实际签发的 token。

## 可配置插件 E2E

[sync.sh](sync.sh) 使用 apigw-manager 5.x 导入并发布 `plugin-e2e` 测试网关。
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
确认发布到数据面后，通过上面的统一入口运行。插件请求按目录顺序执行，
应落到同一个 APISIX 实例，熔断和代理缓存状态由实例维护。

## API v2 业务回归

也可以直接传入私有 Bruno 环境文件。配置时请补齐下列字段。

```bash
E2E_KUBE_CONTEXT=minikube test/l5/run.sh /path/to/e2e-private.bru
```

上面的 `e2e` 环境名对应 `test/cases/environments/e2e.bru`。入口统一使用
Bruno developer sandbox 检查 SDK 归档，并让管理请求使用显式测试 Cookie。
发出首个请求前，Bruno 会一次列出缺少的 OAuth2 和 Dashboard 配置。第一个 Dashboard 请求
重置链路变量，并准备本轮专用的 ITSM 和 ESB 数据。

| 环境变量 | 测试数据 |
| --- | --- |
| `scheme`、`host`、`dashboard_host`、`dashboard_fe_host` | 已部署的 API、Dashboard 管理和前端域名 |
| `bk_app_code`、`bk_app_secret` | 能创建独立网关、调用 Inner 和 Sync 的测试管理应用 |
| `test_bk_app_code`、`test_bk_app_secret` | 独立普通测试应用，编码须与管理应用及 Dashboard 的 `DEFAULT_TEST_APP_CODE` 不同 |
| `access_token`、`v2_dashboard_cookie` | 测试网关管理员（`v2_maintainer`）的用户令牌和登录 Cookie |
| `v2_backend_url` | APISIX 可访问的 httpbin 兼容后端 |
| `v2_maintainer`、`v2_second_maintainer` | 管理员默认为 `admin`，成员删除用例需要第二位用户 |
| `v2_poll_timeout_ms` | 每次异步等待上限，默认 240000 毫秒 |
| `v2_time_fixture_timestamp` | 测试时间在服务端时区下的 Unix 秒数，默认使用 Asia/Shanghai |
| `v2_auth_server_url` | 预期授权服务器地址 |
| `v2_monitor_token` | 隔离 Dashboard 的监控回调凭据 |

每轮准备四条带模拟工单的待审批记录，分别验证 API 和 MCP 的批准与拒绝，
并为测试应用创建独立的 ESB 系统、组件和短期授权。测试 Dashboard 的
`BK_ITSM4_CALLBACK_ALLOWED_APP_CODES` 须包含管理应用。ESB 使用直接管理组件
权限的模式，即 `USE_GATEWAY_BK_ESB_MANAGE_COMPONENT_PERMISSIONS=false`。
用例结束或提前失败时，入口清理本轮准备的数据。同一份配置可连续运行，
无需手工创建 ITSM 记录或恢复 ESB 授权。清理失败时按终端提示重试。

完整回归需要 Dashboard、Celery、Core API、Operator、APISIX 和 MCP Proxy。SDK 需要测试上传下载仓库，日志检索需要接入本轮真实 APISIX 访问日志，告警需要 Celery 配置应用请求的日志索引。Skill 市场的搜索和下载用例使用内置 Skill `p_bk-apigateway-skill-creator`，与 MCP 分类一样依赖部署时写入的平台数据：Dashboard 须已执行 `bin/post_migrate`，其中 `sync_platform_skill_bundles` 同步内置 Skill；未同步时这两个接口的成功用例会失败。回归创建本轮唯一的测试网关并在链路末尾删除。提前中止时，可从 Bruno 报告查找本轮网关名，通过测试环境的网关管理入口清理中止前已创建的网关。
