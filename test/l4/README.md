# 本地 L4 验证

按[项目测试分层](../../TESTING.md)，L4 验证本地跨组件链路。
在 Linux 上用 Docker Compose 运行 [现有 Bruno 集合](../cases)，不需要 kubeconfig。
从仓库根目录执行以下命令，准备一次后可以反复运行。

```bash
cd test/l4
./run.sh prepare fast
./run.sh run fast
```

[run.sh](run.sh) 以 [compose.yaml](compose.yaml) 为基础，按表中顺序叠加
[overlays/](overlays) 下的配置。最后一列是 [bruno/](bruno) 下的环境文件。

| 模式 | 适用场景 | 叠加配置 | Bruno 环境 |
| --- | --- | --- | --- |
| `release`（默认） | 真实 Dashboard 发布、升级和回滚，不开放宿主机端口 | 无 | `release.bru` |
| `acceptance` | 增加 Dashboard 前端和 MCP Proxy，可保留环境做页面验收 | `frontend-mcp.yaml` | `release.bru` |
| `full` | 增加测试网关、ESB 权限库和外部服务夹具，保留原始缓存时间 | `full.yaml` → `frontend-mcp.yaml` | `full.bru` |
| `fast` | 在 `full` 上缩短等待时间，适合日常并行回归 | `full.yaml` → `frontend-mcp.yaml` → `fast.yaml` | `full.bru` |

`release` 和 `acceptance` 验证 15 个请求文件、80 个发布步骤。
`fast` 和 `full` 执行相同的全量用例和断言。

`prepare fast` 支持四种模式。仅需发布链路时用 `./run.sh prepare`，只需验收时用
`./run.sh prepare acceptance`。要验证原始缓存时序可直接 `./run.sh prepare full`
和 `./run.sh run full`。Kubernetes 部署、Ingress 和真实平台联调仍走
[L5 集群入口](../l5/README.md)。

## 目录导航

| 要查看的内容 | 目录 |
| --- | --- |
| 组件构建、空库快照和 fast 加速文件的生成 | [prepare/](prepare) |
| 各服务的运行配置和各模式的 Compose 配置 | [config/](config)、[overlays/](overlays) |
| 启动时的空库恢复、网关注册、发布和加载校验 | [init/](init) |
| 本地模拟的身份平台、ITSM 审批查询、包仓库和日志查询 | [external/](external) |
| Bruno 环境、夹具准备和请求执行 | [bruno/](bruno) |
| 后台任务、APISIX 日志、发布时序、异常退出和资源清理自检 | [checks/](checks) |

新增请求仍放在 [test/cases](../cases)，测试网关定义放在 [test/sync](../sync)。

## 环境准备

- 需要本地 Docker Engine 和 Compose v2（验证环境为 Linux amd64、27.3.1 和 2.32.1），
  Bash、Git、GNU tar、gzip、flock、Python 3、Go、uv 和 npm。带前端的模式还需要
  Node.js 和 pnpm，按 [前端项目](../../src/dashboard-front/package.json) 的版本准备。
  首次准备需要能访问镜像、Go、Python 和 npm 依赖源。宿主机下载的 Python 依赖须兼容
  容器的 Linux 架构和 CPython 3.14。替换蓝鲸 APISIX 镜像时，在准备和运行前设置 `APISIX_IMAGE`。
- 机器人使用独立的私有工作目录（例如父目录权限 `0700`）。检出和构建时保证容器内的非 root 用户可读挂载文件，
  例如在该目录内用 `umask 022` 检出和构建。若 APISIX 报 `config.yaml: Permission denied`，
  检查 `config/apisix.yaml` 和挂载权限，避免放宽整个工作目录或凭据文件的权限。
- `prepare` 拉取缺失镜像，编译本地 Go 组件，在独立副本激活 Dashboard EE，
  用 uv.lock 安装依赖，安装 Bruno CLI。前端也在副本构建。构建纳入已跟踪文件和
  未被 Git 忽略的新源码。请把本地密钥放在忽略路径。应用源码变化后，先停止该 worktree
  下的 L4 项目，再重新准备。
- [数据库准备脚本](prepare/db.sh) 在全新 MySQL 实例运行主库和 bkcore 迁移，
  干净停库后缓存数据目录，排除实例 UUID。首次准备、Dashboard 源码及配置变化或 MySQL 镜像变更时需重新构建。
  每次启动都用独立的新卷恢复迁移结果，重新初始化、注册网关和发布。快照没有预发布的
  网关、历史和测试请求数据。相同项目的容器重启会保留现有卷。

## 页面验收与真实 API

从 `test/l4` 执行。每个项目仅由前端在 `127.0.0.1` 发布一个随机端口。
用独立浏览器上下文打开脚本打印的登录地址，本地测试票据会进入 Dashboard。
首次访问可关闭版本提示或刷新页面，等待“新建网关”和网关列表出现后再截图。

```bash
export L4_ID=review
./run.sh up acceptance
./run.sh test
base=$(./run.sh url)
printf '%s/__l4/login\n' "$base"
curl -fsS "$base/api/bk-apigateway/prod/api/v2/open/gateways/" \
  -H 'X-Bkapi-Authorization: {"bk_app_code":"bk_apigateway","bk_app_secret":"l4-only-app-secret"}'
./run.sh down
```

上例能查到内置网关和刚发布的 `bp-e2e-release-*`。如需预置多个网关和 MCP Server，
改用 `./run.sh up fast` 或 `./run.sh up full`。前端的 `/backend/` 访问 Dashboard，
`/api/` 经过 APISIX。前端、MCP Proxy 和后端都来自当前 worktree。
全量计划包括 MCP 应用及用户身份的初始化、工具列表、工具调用、审批、拒绝和版本更新。

## 多个 Agent

同一 worktree 先准备一次，在各终端使用不同的 ID。以下命令可以同时运行。

```bash
L4_ID=agent-a ./run.sh run fast
L4_ID=agent-b ./run.sh run fast
```

项目名由 worktree 绝对路径校验值和 `L4_ID` 组成，ID 默认是 `local`。
镜像、构建目录和只读快照可共享，每套独立使用网络、数据库、Redis、etcd、日志和报告。
用例目录按白名单只读挂载，runner 无法读取集群的 `cases/environments`。并发修改源码或用例时请分开 worktree。
不同浏览器上下文可防止同域不同端口的 Cookie 互相覆盖。仅在可信的本机运行，
固定测试凭据、模拟登录及用于 IP 限制用例的测试请求头均限本地使用。

- `run` 启动、验证并清理，包括测试失败退出。分步调试时使用相同的 ID 执行
  `up [模式]`、`test`、`logs`、`down`。已有项目不会被覆盖。
  `test` 读取启动时记录的模式。重跑全量建议重新建卷，避免限流计数和历史数据影响结果。
- `up` 启动失败或启动期间收到 TERM、INT、HUP 会清理本次创建的环境，成功后保留。
  `run` 会在退出时回收。SIGKILL 无法捕获，宿主脚本结束后 runner 仍可能存活。
  同 ID 的 `test` 发现遗留 runner 或中断标记会拒绝执行。任务管理器应为每次任务分配唯一 ID，
  在退出时只对自己创建的项目执行 `L4_ID=<本次ID> ./run.sh down`，遇到 busy 可稍后有限次重试。
  运行 `python3 checks/test-isolation.py` 验证启动中断、运行中断、强杀后重试和回收流程。
  原命令 `python3 test-isolation.py` 仍可用。
- 运行 `python3 -m unittest discover -s external` 可单独检查 ITSM 工单登记、审批查询和回收。
- `down` 移除本项目的 runner、服务、网络、卷和临时夹具。构建缓存和每次验证的
  `.build/reports/<项目名>/<模式>-<运行ID>/` 保留。`bruno.json` 省略请求头和正文，
  `meta.json` 记录模式、运行 ID、Git 提交、工作区是否有改动、APISIX 镜像 ID、是否等待后台任务、验证状态和退出码。
  只接受命令成功且 `verified=true`、`exit_code=0` 的结果。取消可能留下不完整的报告。
  脚本或配置变化时重新创建环境，清理构建缓存前先停止该 worktree 下的各项目。

## 验收报告取证

按本次命令打印的 `L4 <模式> report` 路径取证。不要按最新修改时间猜测并发任务的报告。
Bruno 覆盖校验成功后，`summary.json` 仅保存下表中的五个计数。

| 字段 | 含义 |
| --- | --- |
| `files` | 请求文件数，包含独立请求文件 |
| `steps` | 已完成的业务计划步骤数 |
| `independent` | 计划外的独立请求数 |
| `requests` | 实际请求次数，等于步骤数加独立请求数和重试次数 |
| `retries` | 等待状态收敛的重试次数 |

例如 80 个步骤、0 个独立请求、34 次重试，共发出 114 次请求。重试不增加验收场景数。
此时后台任务或清理仍可能失败。必须等命令结束，核对同目录 `meta.json` 和退出码，再按
[验收 Skill](../../.agents/skills/apigw-acceptance/SKILL.md) 报告实际覆盖范围。
不要公开原始 `bruno.json`、运行日志或夹具。可从仓库根目录运行
`node --test test/checks/*.test.js` 检查报告输出和集群入口兼容性。

## 后台任务与并发回归

每次验证都会检查从启动到用例结束的 Celery、Operator、Core API 和 APISIX 日志、服务重启次数
及 MySQL 死锁计数。这四个服务使用 Docker 的 `local` 日志驱动，避免多个项目竞争宿主机
journald 的写入限额。即使重试成功，发生过死锁也会失败。日常运行可能在延迟任务执行前结束。
验收时可让同一条命令等待后台任务执行完毕。

```bash
L4_WAIT_TASKS=1 ./run.sh run fast
L4_WAIT_TASKS=1 ./run.sh run full
L4_WAIT_TASKS=1 ./checks/test-publish.sh
```

设置 `L4_WAIT_TASKS=1` 后，[后台检查](checks/background.sh) 在检查日志前轮询单个
Celery worker 的执行、预取、定时任务及 Redis 队列和未确认消息。连续两次都为空后，
逐个核对已接收的任务 ID 是否完成。保留发布后 120 秒的
MCP 权限清理延迟。worker 无响应或等待超过 190 秒仍有任务都会失败。
[并发回归](checks/publish.py) 单独启动一次性 release 环境，使用真实 MySQL 多连接交错执行
历史插入、发布回调、过期回调和回滚，检查环境编辑的锁顺序与资源投影。
先让下架和过期回调并发，确认下架成功后，
再让下一次下架与 HTTP 删除并发，要求同一个 DELETE 等到回调并返回 204。

[APISIX 日志检查](checks/apisix_logs.py) 单独统计负向用例的预期错误，
例如无效令牌、无效后端、请求校验失败和上游超时。识别时同时匹配请求方法、路径和错误特征。
遇到找不到 Service、其他未预期的 error 及以上日志、容器重启或无法读取日志时验证失败。
数据面探测收到 404 必须带有 `API_NOT_FOUND`。匹配到旧路由后缺少 Service 的裸 404
和服务端 5xx 都会直接失败，包括等待重新上线时。

从 `test/l4` 运行以下回归。最后一项需要先执行 `./run.sh prepare fast`。

```bash
node --test ../checks/*.test.js
python3 -m unittest discover -s checks
.build/venv/bin/python checks/test-timing.py
```

## 验证边界

[启动脚本](init/bootstrap.py) 调用 Dashboard 的初始化和自注册命令。真实的 Celery、
MySQL、Redis、etcd、Operator、Core API、蓝鲸 APISIX 和 httpbin 共同完成发布。
[全量初始化](init/seed.py) 加载 [测试网关定义](../sync)，逐个核对加载事件、当前版本和
APISIX 的 `__apigw_version` 后才启动用例。发布子集还核对 prod 和 test 的 4 条发布历史、
升级、回滚和转发结果。

[报告校验](../cases/verify-bruno.js) 在 Bruno 退出后核对独立请求、[业务计划](../cases/dashboard/03-v2-native/plan.js)
的步骤、方法、断言和异步重试。本地全量有 261 个请求文件，包括 APISIX 142 个、
Dashboard 118 个和前端 1 个。其中 109 个文件组成 531 步本地业务计划，另有 152 个独立请求。
清理已发布的网关时，[查询发布历史](bruno/native-disable-history.bru) 确认每个环境最近一次操作是停用且成功。
只有 `pending` 和 `doing` 允许继续查询。多环境网关还要逐环境确认路由已消失，再发送一次 DELETE。
这样即使前一次发布仍在执行，或多个环境依次下架，也不会把整个过程塞进 DELETE 的 45 秒等待窗口。
重试单独统计，漏跑、跳过或断言失败会返回非零状态。MCP 同步每步只提交一次，
发布中允许返回 `pending`，再通过查询确认可见性。Python SDK 用带相邻字母和数字的原始网关名
校验下载地址、压缩包内容和客户端的网关名。

- 本地采用单租户 EE、单个 APISIX 和 Gunicorn worker。全量用 16 个 Celery 线程
  处理同时等待发布事件的任务。ITSM 和 ESB 数据复用[集群夹具](../cases/fixtures/dashboard.py)，
  在本项目的 Dashboard 容器执行。ESB 使用直接权限管理模式。
- [本地平台](external/identity.py) 提供固定测试应用、登录、用户和授权令牌数据。
  [外部服务](external/server.py) 接收真实 Twine 上传并提供下载，按用例需要的查询条件
  检索真实 APISIX 文件日志。告警用例先发起请求并查询对应日志，再按该请求 ID 发起回调。
  本地告警规则仅过滤测试告警网关中来自普通测试应用的记录。现有 `FAKE_SEND_NOTICE` 配置禁止实际发送。
  审批由用例发起回调，后台审批查询只接受本轮登记的 ITSM 工单。测试检查获批资源和 MCP 申请均回填实际审批人，以及拒绝记录保留 ITSM
  处理标记。测试结束后回收工单夹具。没有部署完整的鉴权平台、ITSM、监控、日志检索集群
  或公共包仓库。
- `full`、`release` 和 `acceptance` 使用[基础 Operator 配置](config/operator.yaml)。
  APISIX 路由树每 5–15 秒重建。Operator 先删除路由，16 秒后再删除 Service。
  `fast` [生成临时文件](prepare/fast.py)并[挂载加速配置](overlays/fast.yaml)，
  把两个间隔分别改为 1 秒和 2 秒。两种配置都保留 1 秒余量，写入间隔均为 100 毫秒。
- 基础配置的事件等待和提交窗口均为 5 秒，版本探测先等 15 秒，超时 2 分钟，重试配置为 60 次、间隔 1 秒。
  `fast` 的两个窗口和探测前等待均为 250 毫秒，超时 45 秒，重试配置为 8 次、间隔 500 毫秒。
  APISIX 权限缓存由 90 秒改为 2 秒，Core API 两个权限缓存由 60–70 秒改为 1–2 秒。
  加速只作用于 `.build/fast` 下的副本和 Go 构建覆盖，源码或镜像不匹配会报错。
- 权限变更后只允许重试上一次合法状态。授权前为 `403 APP_NO_PERMISSION`，
  撤权前为正确路由的 GET 200。未变更权限的检查要求首次响应正确。计时从第一次数据面检查发出前开始，
  本地 `fast` 上限 10 秒，`full` 上限 170 秒，同时受 `v2_poll_timeout_ms` 限制。
  上限用于检测不收敛，不能用来推断线上撤权时限。路由、授权和发布时序改动需要补跑 `full`，
  多副本和多 worker 一致性仍需在 L5 验证。
