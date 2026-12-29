# Dashboard 业务路径覆盖

按[前端路由](../src/dashboard-front/src/router/index.ts)及其子路由逐项核对 47 个业务页面。兼容跳转、父级容器、错误页不单独计数。下表记录用例设计，实际执行范围以当次 Playwright 报告的通过、失败和跳过明细为准。

脚本编号链接到对应 spec，前两位是模块，后两位是文件。新增页面或修改关键流程时同步更新相应行。全站深链接、动态入口和布局检查见 [00 模块](scripts/00-路由冒烟)。

| 页面 | 路由 | 代表脚本 | 核对内容与限制 |
| --- | --- | --- | --- |
| 首页 | `/` | [01/02](scripts/01-网关管理/02-网关列表操作.spec.js) | 搜索命中、空结果与详情跳转 |
| 创建网关 | `/create-gateway` | [01/01](scripts/01-网关管理/01-创建网关.spec.js) | 普通、私有及 AI 类型创建和名称校验，企业版切换类型后无残留 Git 字段，未验证真实仓库创建 |
| 可编程网关引导 | `/gateway-guide/:id/:name` | [00/04](scripts/00-路由冒烟/04-跳转与引导.spec.js) | 模拟开发指引，核对 Markdown 渲染和环境跳转 |
| 环境概览 | `/:id/stage/overview` | [05/01](scripts/05-环境概览/01-环境概览.spec.js) [05/02](scripts/05-环境概览/02-环境生命周期.spec.js) [05/03](scripts/05-环境概览/03-版本回滚.spec.js) [06/01](scripts/06-环境资源信息/01-环境资源信息.spec.js) [07/01](scripts/07-环境插件管理/01-环境插件管理.spec.js) [08/01](scripts/08-环境变量管理/01-环境变量管理.spec.js) | 环境生命周期、资源和插件、同名变量隔离、发布下架、回滚取消及确认 |
| 发布记录 | `/:id/stage/release-record` | [09/01](scripts/09-发布记录/01-发布记录.spec.js) [05/03](scripts/05-环境概览/03-版本回滚.spec.js) | 记录筛选、发布日志和回滚前后历史 |
| 资源配置 | `/:id/resource/setting` | [02/03](scripts/02-资源配置/03-资源列表操作.spec.js) [02/04](scripts/02-资源配置/04-资源插件.spec.js) [02/06](scripts/02-资源配置/06-资源文档.spec.js) [02/09](scripts/02-资源配置/09-跨页选择与文档绑定.spec.js) [02/10](scripts/02-资源配置/10-用户频率限制.spec.js) [02/11](scripts/02-资源配置/11-认证方式与表头联动.spec.js) [17/02](scripts/17-基本信息/02-网关与资源弃用.spec.js) [31/01](scripts/31-1.25回归/01-资源功能.spec.js) | 资源列表、插件、文档、跨页选择、旧响应晚到、用户限流、V1/V2 认证和方法筛选、弃用标记。升序分页单独走 API，冲突提示模拟开关 |
| 创建资源 | `/:id/resource/create` | [02/01](scripts/02-资源配置/01-创建资源.spec.js) [02/07](scripts/02-资源配置/07-认证依赖与重复资源.spec.js) | 新建、认证依赖和重复资源 |
| 编辑资源 | `/:id/resource/edit/:resourceId` | [02/02](scripts/02-资源配置/02-编辑资源.spec.js) [10/02](scripts/10-后端服务/02-环境隔离与引用保护.spec.js) | 编辑和切换后端，验证引用解除 |
| 克隆资源 | `/:id/resource/clone/:resourceId` | [02/08](scripts/02-资源配置/08-克隆资源.spec.js) | 克隆和源资源保护 |
| 导入资源 | `/:id/resource/import` | [02/05](scripts/02-资源配置/05-导入导出资源.spec.js) | 资源导入导出 |
| 导入资源文档 | `/:id/resource/import-doc` | [02/09](scripts/02-资源配置/09-跨页选择与文档绑定.spec.js) | Swagger 导入后核对目标文档和对照资源 |
| 版本与 SDK | `/:id/resource/version` | [03/01](scripts/03-资源版本/01-版本管理.spec.js) [03/02](scripts/03-资源版本/02-版本界面合同.spec.js) [04/01](scripts/04-SDK列表/01-SDK列表.spec.js) | 生成、差异、导出、删除保护和 SDK 筛选，未验证 SDK 生成下载 |
| 基本信息 | `/:id/basic-info` | [17/01](scripts/17-基本信息/01-基本信息.spec.js) [01/03](scripts/01-网关管理/03-网关生命周期.spec.js) [17/02](scripts/17-基本信息/02-网关与资源弃用.spec.js) | 信息修改、公钥下载、停用和删除。网关与资源独立标记和取消弃用，未验证发布后文档 |
| 成员管理 | `/:id/members` | [30/01](scripts/30-成员管理/01-成员表单与筛选.spec.js) [30/02](scripts/30-成员管理/02-角色与路由守卫.spec.js) | 必填、取消和筛选，模拟角色只读与重试，未变更真实成员 |
| 后端服务 | `/:id/backend` | [10/01](scripts/10-后端服务/01-后端服务管理.spec.js) [10/02](scripts/10-后端服务/02-环境隔离与引用保护.spec.js) | 后端管理、分环境配置、非法地址和引用保护 |
| 模型服务 | `/:id/model-services` | [29/01](scripts/29-AI网关/01-AI网关模型服务.spec.js) [29/02](scripts/29-AI网关/02-模型服务界面与异常.spec.js) [29/03](scripts/29-AI网关/03-多实例路由配置.spec.js) | 模型配置和代理资源 API、掩码、界面校验和连接异常。多实例轮询、一致性哈希及主备配置仅验证保存和回查，真实连接及发布依赖凭证 |
| 审批 | `/:id/permission/apply` | [11/01](scripts/11-权限审批/01-权限审批.spec.js) | 真实列表，模拟审批通过和驳回 |
| 审批历史 | `/:id/permission/record` | [11/01](scripts/11-权限审批/01-权限审批.spec.js) | 真实历史列表和模拟审批后的结果 |
| 应用权限 | `/:id/permission/app` | [12/01](scripts/12-应用权限/01-应用权限.spec.js) [12/02](scripts/12-应用权限/02-权限续期与删除界面.spec.js) | 网关与资源权限续期、删除、取消和同应用隔离 |
| 流水日志 | `/:id/log` | [13/01](scripts/13-访问日志/01-访问日志.spec.js) | 日志查询和筛选，不保证存在可追溯请求 |
| 仪表盘 | `/:id/dashboard` | [14/01](scripts/14-统计报表/01-统计报表.spec.js) | 仪表盘展示和筛选，依赖运行数据开关 |
| 统计报表 | `/:id/report` | [14/01](scripts/14-统计报表/01-统计报表.spec.js) | 图表与时间切换，未校准真实流量数值 |
| 在线调试与历史 | `/:id/online-debugging` | [15/01](scripts/15-在线调试/01-在线调试.spec.js) [16/01](scripts/16-调试历史/01-调试历史.spec.js) | 请求参数、上游失败、历史回填和重试，调试响应与历史使用模拟数据 |
| 操作记录 | `/:id/audit` | [20/01](scripts/20-操作记录/01-操作记录.spec.js) | 操作记录和筛选 |
| 告警策略 | `/:id/monitor/alarm-strategy` | [27/01](scripts/27-告警策略/01-告警策略管理.spec.js) | 告警策略生命周期 |
| 告警记录 | `/:id/monitor/alarm-history` | [27/02](scripts/27-告警策略/02-告警记录观察.spec.js) | 告警记录与详情，详情依赖已有数据 |
| MCP 管理 | `/:id/mcp/server` | [18/01](scripts/18-MCP服务/01-MCP服务管理.spec.js) [18/04](scripts/18-MCP服务/04-配置持久化回归.spec.js) | 生命周期、协议与原始响应、工具别名保留，配置用例模拟远程 Prompt 候选 |
| MCP 详情 | `/:id/mcp/detail/:serverId` | [18/02](scripts/18-MCP服务/02-MCP服务配置.spec.js) | 工具、接入配置和自定义文档 |
| MCP 权限 | `/:id/mcp/permission` | [19/01](scripts/19-MCP权限审批/01-MCP权限审批.spec.js) [19/02](scripts/19-MCP权限审批/02-主动授权与回收.spec.js) | 审批列表筛选、主动授权与回收，未验证真实审批或代理同步 |
| MCP 可观测 | `/:id/mcp/observability` | [18/03](scripts/18-MCP服务/03-MCP服务可观测.spec.js) | 页面展示，依赖可观测开关 |
| Skill 管理 | `/:id/mcp/skill` | [32/01](scripts/32-Skill/01-Skill管理与市场.spec.js) [00/04](scripts/00-路由冒烟/04-跳转与引导.spec.js) | 上传校验、版本、归档恢复及模拟关闭开关 |
| Skill 管理详情 | `/:id/mcp/skill-detail/:skillId` | [32/01](scripts/32-Skill/01-Skill管理与市场.spec.js) [00/04](scripts/00-路由冒烟/04-跳转与引导.spec.js) | 版本历史和下载，模拟关闭后保留网关上下文 |
| 工具箱 | `/platform-tools/toolbox` | [25/01](scripts/25-平台工具/01-平台工具.spec.js) | 本地转换、日志与 Trace 查询 |
| 自动化接入网关 | `/platform-tools/automated-gateway` | [25/01](scripts/25-平台工具/01-平台工具.spec.js) | 子页展示，未执行接入 |
| 平台工具 CLI | `/platform-tools/bk-cli` | [25/01](scripts/25-平台工具/01-平台工具.spec.js) | 文档标签切换 |
| 可编程网关介绍 | `/platform-tools/programmable-gateway` | [25/01](scripts/25-平台工具/01-平台工具.spec.js) | 介绍页展示 |
| 微网关介绍 | `/platform-tools/micro-gateway` | [25/01](scripts/25-平台工具/01-平台工具.spec.js) | 介绍页展示 |
| MCP 市场 | `/agent/mcp-market` | [26/01](scripts/26-MCP市场/01-MCP市场.spec.js) [26/02](scripts/26-MCP市场/02-搜索与详情.spec.js) | 分类、搜索和清空条件 |
| MCP 市场详情 | `/agent/mcp-market-details/:id` | [26/02](scripts/26-MCP市场/02-搜索与详情.spec.js) | 公开服务详情与刷新，依赖公开服务 |
| Skill 市场 | `/agent/skill-market` | [32/01](scripts/32-Skill/01-Skill管理与市场.spec.js) [00/04](scripts/00-路由冒烟/04-跳转与引导.spec.js) | 搜索、下载和模拟关闭时的降级 |
| Skill 市场详情 | `/agent/skill-market-detail/:skillId` | [32/01](scripts/32-Skill/01-Skill管理与市场.spec.js) [00/04](scripts/00-路由冒烟/04-跳转与引导.spec.js) | 查看详情、返回和模拟 CLI 降级 |
| Agent CLI | `/agent/bk-cli` | [31/04](scripts/31-1.25回归/04-BK-CLI展示.spec.js) [00/04](scripts/00-路由冒烟/04-跳转与引导.spec.js) | 标签切换、配置展示与旧入口跳转 |
| 文档首页 | `/docs/api-docs/:curTab?` | [24/01](scripts/24-API文档/01-API文档.spec.js) | 网关搜索和组件入口 |
| 文档详情 | `/docs/api-docs/:curTab/:board?/:targetName/:componentName?` | [24/01](scripts/24-API文档/01-API文档.spec.js) [31/03](scripts/31-1.25回归/03-文档申请与工作台.spec.js) | 文档详情和申请，真实申请依赖自有应用 |
| 我的申请 | `/personal-workbench/my-apply` | [28/01](scripts/28-个人工作台/01-我的申请.spec.js) [28/04](scripts/28-个人工作台/04-标签与空结果筛选.spec.js) [31/03](scripts/31-1.25回归/03-文档申请与工作台.spec.js) | 列表、空筛选、申请撤销和删除 |
| 我的待办 | `/personal-workbench/my-pending` | [28/02](scripts/28-个人工作台/02-我的待办.spec.js) [28/04](scripts/28-个人工作台/04-标签与空结果筛选.spec.js) | 网关和 MCP 标签、列表与空筛选，未处理真实待办 |
| 我的已办 | `/personal-workbench/my-handled` | [28/03](scripts/28-个人工作台/03-我的已办.spec.js) [28/04](scripts/28-个人工作台/04-标签与空结果筛选.spec.js) | 网关和 MCP 标签、列表与空筛选 |

## 优先补齐的端到端路径

1. 使用隔离的申请人与审批人，串联申请、审批通过或驳回、调用验证和撤权。仅允许处理本轮专属单据。
2. 在隔离环境制造一次可恢复的发布失败，核对旧版本仍可用、失败日志可定位、修复后可重新发布。
3. 给调试请求加唯一标识，串联真实上游响应、日志、指标和告警。为每条链路设置明确的等待上限，避免空列表掩盖数据缺失。
