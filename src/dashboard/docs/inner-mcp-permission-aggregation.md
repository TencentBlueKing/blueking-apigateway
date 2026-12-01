# Inner MCP 权限列表的审批人兼容决策

本次仅收敛 `GET /api/v2/inner/mcp-server/permissions/` 的读取用例。
View 保留认证、入参校验、公开且启用的服务筛选、租户可见范围、关键词、响应 Serializer 和 HTTP 返回。
`MCPServerPermissionHandler.get_permissions()` 接收已筛选且预加载 gateway 的服务列表和目标应用，
批量读取网关审批人、实际授权及未软删除申请，返回按 MCP Server ID 索引的权限结果。
申请增删、取消、审批及审计继续使用原入口。

## 已复现的规则

状态和工单按 `applied_time` 降序取首条有效申请；已软删除申请不参与。
实际授权将状态覆盖为 `owned`；无有效申请或最新申请已取消时为 `need_apply`。
`rejected` 和 `need_apply` 提供 `apply` 操作，其他状态的操作为空。
`expires_in` 保持 `null`。

现有循环每遍历一条申请都覆写 `handled_by`，因此时间不同时，最终处理人来自最旧未删除申请。
该处理人为空时，回退到当前网关审批人（包括有审批权限的管理员和运营者）；无审批人返回空列表。
申请时间相同的记录仍只有原有时间排序，不新增主键排序或稳定选取保证。

迁移前已在 API 上运行以下样本；最新有效申请为 `pending`，工单为 `latest-ticket`，
旧申请为 `rejected`，并插入更晚的已软删除申请：

| 最新处理人 | 旧处理人 | 当前输出处理人 | 状态／审批链接 |
| --- | --- | --- | --- |
| recent-reviewer | historical-reviewer | historical-reviewer | pending／latest-ticket |
| recent-reviewer | 空 | 网关审批人 | pending／latest-ticket |
| 空 | historical-reviewer | historical-reviewer | pending／latest-ticket |
| 空 | 空 | 网关审批人 | pending／latest-ticket |

## 输出边界和调用方证据

`apis/v2/inner/serializers.py` 的 `MCPServerPermissionBaseSLZ` 在输出时把原始处理人 ID
转换为显示名。全租户网关使用运营租户的显示名查询，单租户网关使用网关所属租户。
工单 ID 是 handler 到 Serializer 的内部字段，最终响应只通过 `approval_url` 暴露关联审批链接，
不会新增 `itsm_ticket_id` 响应字段。外层保持 `data: [...]`。

该 Inner 操作在网关定义中注册为非公开接口，供内部调用方使用。
当前仓库没有这些外部调用方的实现，无法确认其是否用 `handled_by` 展示本次审批责任人、
历史处理人或通知对象。Dashboard 前端 MCP 审批页面使用另一个 Web 接口，不能据此推断 Inner 消费者。
因此这里核对了服务端输出边界和契约，未进行外部开发者中心或 ITSM 的真实交互验证。

## 选项、建议和本次决定

1. 保留当前覆写规则：兼容已有显示名和回退输出，但处理人可能与状态、工单来自不同申请。
2. 处理人跟状态和工单取同一条最新未删除申请，缺少处理人时使用网关审批人：能避免把历史处理人
   误当作本次申请的处理人，但多申请场景的处理人会改变；旧记录为空而新记录有值时将不再回退，
   新记录为空而旧记录有值时将改为回退。
3. 取最新非空处理人：减少回退，但仍可能展示历史申请的处理人，不能解决跨申请错配。

建议在产品确认并核对外部消费者后采用选项 2。它保持状态、操作、工单链接和响应结构，
但会改变 `handled_by` 的内容及显示名查询对象，应以能够区分上述样本的新旧规则的测试保护。

**本次决定采用选项 1**，依据是工单明确要求单纯迁移保留已观测输出，且未提供产品确认的新规则。
这是遵循现有兼容约束，并不表示产品已认可历史审批人语义；选项 2 留待后续明确语义的变更。

## 验证入口

- `tests/apis/v2/inner/test_views.py::TestMCPServerPermissionListApi`：迁移前后相同样本、
  原始响应结构、显示名转换、审批链接、目标应用、租户及关键词／可见范围。
- `tests/biz/mcp_server/test_permission.py::TestMCPServerPermissionHandler`：状态、操作、
  工单、处理人和回退矩阵，软删除、实际授权覆盖及其他应用记录隔离。
- 1 个和 8 个服务的真实 ORM 检查都限定聚合读取为 3 次查询；空列表为 0 次查询。
  查询数只针对已加载服务的权限聚合，不包括 View 的服务发现、分类和最低权限查询。
- Dashboard 指南要求的 Inner API、权限 handler 回归及 lint；最终执行结果记录在 PR 和交付证据中。
