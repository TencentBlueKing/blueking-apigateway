# API 网关测试分层

按要证明的行为选层级。例如验证发布时，Dashboard 在 L3 能核对交给 Celery 的任务参数。
要确认发布后的资源可以调用，走 L4 的真实下发和转发链路。要确认多个副本都已生效，
在具备多个副本的 L5 集群里逐个核对。

| 层级 | 范围 | 验证内容 | 以网关发布为例 |
| --- | --- | --- | --- |
| L1 单元测试 | 组件内部 | 隔离验证规则、转换和校验 | 发布参数的合法范围 |
| L2 集成测试 | 组件内部 | 模块协作、API 契约、持久化和事务 | 发布记录和版本快照是否一致 |
| L3 组件验收 | 单个组件 | 从真实入口完成用户操作，回读业务结果，明确外部依赖的替代点 | 通过 Dashboard HTTP 接口发布，核对快照和 Celery 投递参数 |
| L4 本地端到端测试 | 项目整体 | 用 Docker Compose 运行跨组件链路，部分外部平台由本地夹具提供 | 经 Celery、etcd 和 Operator 下发，实际调用 APISIX 路由 |
| L5 集群端到端测试 | 项目整体 | 在隔离的 Kubernetes 集群验证部署、Ingress、多副本或真实平台集成 | 从集群入口发起请求，核对各目标实例的版本和转发结果 |

## 如何选择

- 在能验证规则的最低层枚举边界输入。跨越组件边界时，补充能证明最终结果的代表场景。
  同一个需求可以有多层证据，无需在每一层重复全部用例。各组件规定的检查仍须执行。
- L1–L3 由组件维护，按已有入口和能力选用。组件单独使用 Compose 启动依赖的集成测试仍属于 L2。
  [Dashboard](src/dashboard/TESTING.md#测试分层) 有完整三层。其他组件见
  [前端](src/dashboard-front/AGENTS.md)、[Core API](src/core-api/AGENTS.md)、
  [Operator](src/operator/AGENTS.md)、[MCP Proxy](src/mcp-proxy/AGENTS.md) 和 [ESB](src/esb/AGENTS.md)。
- L4、L5 共享 [Bruno 用例和网关定义](test/README.md)。
  [L4](test/l4/README.md) 的 fast 适合日常回归，验证原始缓存和发布时间用 full。
  [L5](test/l5/README.md) 可使用 Minikube。单副本、模拟服务或绕过 Ingress 的请求只能证明实际经过的路径。
- [浏览器 BDD](test-bdd/README.md) 是测试方式。针对项目整体执行时，按实际连接的 Compose 或集群环境记录为 L4 或 L5。
