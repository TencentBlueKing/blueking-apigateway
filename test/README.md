# 项目级端到端测试

按[项目测试分层](../TESTING.md)选择运行环境。以下命令从仓库根目录执行。

| 入口 | 适用场景 | 环境准备 |
| --- | --- | --- |
| [L4 本地 Compose](l4/README.md) | 快速回归、发布闭环、前端和 MCP 验收、原始缓存时序 | 脚本启动独立项目，提供本地外部服务夹具 |
| [L5 Kubernetes](l5/README.md) | 已部署的隔离集群、Ingress、多副本和真实平台联调 | 先准备集群、测试网关、账号和私有环境文件 |

本地全量回归并清理环境：

```bash
test/l4/run.sh prepare fast
test/l4/run.sh run fast
```

## 共享用例

- [cases/](cases/) 存放 Bruno 请求、断言、业务计划及[报告校验](cases/verify-bruno.js)。
  共享 Dashboard [数据准备逻辑](cases/fixtures/dashboard.py)，由各自的入口调用。
- [sync/](sync/) 存放测试网关定义及资源。L4 通过 [seed.py](l4/init/seed.py) 加载，
  L5 使用 [sync.sh](l5/sync.sh) 导入。环境专属脚本和检查分别放在 `l4/`、`l5/`。
- [checks/](checks/) 检查两种模式共用的逻辑。

## 运行脚本自检

[GitHub Actions](../.github/workflows/e2e-checks.yml) 在测试目录（README 和 AGENTS 说明除外）
或工作流本身变更时运行以下检查。自检使用 Node.js 24 和 ShellCheck，无需启动 Compose 或访问集群。
业务回归仍按上表选择 L4 或 L5。

```bash
node --test test/checks/*.test.js test/l4/checks/*.test.js test/l5/checks/*.test.js
git ls-files -z -- 'test/*.sh' test/l4/external/twine | xargs -0 shellcheck
```

## 规范

- 默认：不勾选任何认证方式，并且不需要校验应用权限
- 每个用例只测试一项行为
- 测试目录和文件名用 `-` 分隔，避免用空格

## API v2 业务回归

API v2 与 APISIX、Dashboard 和 Dashboard 前端用例一起执行。API v2
请求在对应 `.bru` 的 `tests` 块中断言业务结果。Dashboard 独立用例放在
`cases/dashboard/00-standalone/`，先按 Bruno 顺序执行。随后执行
`cases/dashboard/03-v2-native/plan.js` 中的业务步骤，使用 Bruno
变量传递网关、版本、资源和申请记录 ID。清理后转到 Dashboard 健康检查，
由 Bruno 继续执行 collection 中的后续请求。

L4 的 fast、full 模式和 L5 共用业务请求。发布子集和 Compose 专属步骤见
[执行计划](cases/dashboard/03-v2-native/plan.js)。集群账号、配置和清理要求见
[L5 API v2 业务回归](l5/README.md#api-v2-业务回归)。

API v2 的 92 个注册方法以 Bruno 原生请求报告核对。MCP SSE 的用户态和应用态长连接、会话消息及两条旧消息地址合计六个注册方法暂缓。Streamable HTTP 继续验证两种身份、工具调用及 GET 返回 `405`。

ESB 在 API v2 链路中验证系统、组件、申请记录和权限续期。两个依赖旧版
ESB 代理发布的 smoke 用例已移出 collection，涉及旧 `compapi` 和
`bk-esb` 转发地址。
