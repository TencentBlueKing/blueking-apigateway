# MCP 管理界面

## 创建与编辑

- 列表创建/编辑与详情编辑共用 [CreateSlider.vue](components/CreateSlider.vue)；基础表单由
  [ServerBasicForm.vue](components/ServerBasicForm.vue) 承接。数据加载与分片回显在
  [use-mcp-server-slider-data.ts](hooks/use-mcp-server-slider-data.ts)，表格列与工具名校验在
  [mcp-server-table-columns.tsx](components/mcp-server-table-columns.tsx)，结果预览在
  [McpSelectionPreview.vue](components/McpSelectionPreview.vue)，Prompt 过滤与工具鉴权解析分别在
  `components/mcp-server-prompt-filter.ts` / `components/mcp-server-tool-auth.ts`。
  详情用 [ServerTools.vue](components/ServerTools.vue) / [ServerPrompts.vue](components/ServerPrompts.vue)，
  权限审批在 `permission/`，观测在 `observability/`（日志、图表等 UI 组件在 `components/`）。
- `resource_names` 与 `tool_names` 从同一 `toolSelections` 按索引生成，回显靠资源名到索引的映射；
  别名按资源 id 同步候选源与选中项，删除和失效过滤按 id + name 处理。没有独立排序动作，顺序即工具表顺序，
  不要在 Web 表单拼接代理库里的存储表示。
- 创建走 `createServer`（POST），编辑走 `patchServer`（PATCH）；提交体由
  [mcp-server-submit-payload.ts](components/mcp-server-submit-payload.ts) 分别组装，编辑只提交字段白名单，不含 `name`、
  `stage_id`、`url`。接口返回但不在可视分类列表中的隐藏分类 ID 需回填到 `category_ids`，避免被清除。
- `protocol_type`、`raw_response_enabled`、两个 OAuth 客户端开关独立透传，不互相推断。新建 URL 预览由
  `ServerBasicForm.vue` 按“模板 URL + 网关/环境前缀 + 服务名 + 协议”生成；编辑态按接口返回的 `url`
  去掉旧协议尾缀后拼当前协议，切换协议时依赖 computed 更新预览。
- 提交前依次通过基础表单校验、工具非空校验和私有提示模板确认；提示模板本身非必选。切换环境会清空工具选择并
  重新拉候选，编辑态禁止切环境；手动刷新按钮才按 id 保留别名并过滤失效选择。

## 观测页

- 日志与调用链接口见 [log.ts](../../services/source/gateway/mcp-server/log.ts)，指标接口见
  [metrics.ts](../../services/source/gateway/mcp-server/metrics.ts)；请求/响应 DTO 在
  `src/services/types/gateway/mcp-server/`，页面共享视图类型见 [observability.ts](../../types/observability.ts)。
- 日志、trace 和指标的参数与结果不同。修改表格/图表时核对时间范围、分页、空结果、错误展示，以及轮询和卸载清理；
  时间范围传值等通用约定见根 `AGENTS.md`。

## Skill 模块

网关侧管理与市场侧的职责、接口边界、权限开关、ID 口径及共享详情组件见
[Skill 管理与市场](../../../docs/architecture.md#skill-管理与市场)。本节只保留网关侧特有实现：

- 路由参数名是 `skillId`，值为完整 `skill_id`。列表的 `gatewayId` 来自 `route.params.id`，详情来自
  `gatewayStore.apigwId`；管理列表按 `currentRole === 'administrator'` 控制上传入口。
- 上传/更新统一走 [UploadSlider.vue](skill/components/UploadSlider.vue)，列表和详情都通过 ref 调 `show()` /
  `show(skill)`。更新必须重新上传包；侧滑不再提供可编辑表单，只展示「解析信息」只读表格。
- 上传仅接受 `.zip` 且不超过 2 M。先 `checkSkill` 预检，通过后才用 `package` 渲染 ID、名称、英文名、描述、发布版本和标签。
  预检字段有 `errors`、`warnings`、`package`、`existing_skill`、`basic_info_diffs`；有 `errors` 时按数量展示「{count} 项待修正」及详细原因
  并禁止提交、不展示解析信息；`warnings` 按后端返回的条数提示「{count} 项注意事项」，两者同时存在时文件卡片按 danger 在前、
  warning 在后的顺序展示「{count} 项待修正」和「{count} 项注意事项」两个标签；两者均无且解析出内容时展示 success 的「校验通过」标签；
  上传失败时展示后端返回的详细错误信息；
  只有压缩包或 YAML 解析失败时 `package` 为空，展示可关闭的解析失败原因列表并禁止提交；
  `existing_skill.status` 为归档时提示先恢复。
- 更新态额外展示「分类 / 变更前 / 变更后」三列表格，变更前取 `show(skill)` 传入的线上信息，变更后取上传包；
  逐字段本地比对（含版本号），`basic_info_diffs` 不含版本，不能再用于汇总展示；未实质变化的字段统一显示「无变化」。
- 文件卡片默认展示状态，hover 时替换为删除图标；换包直接重新上传。关闭侧滑通过
  `initData` 快照比对 `fileName`，上传后未提交会提示离开。
- ID 前缀 `g_{网关名}_` 只读、创建后不可改，总长 ≤ 64。名称 64、英文名 64、描述 1024（按 trim 后字符数），
  标签最多 10 个且每个 1-64，trim + lowercase 去重；这些是后端契约，不在前端重复预检。Skill 没有公开开关，
  不要新增 `is_public` / `setSkillVisibility` 相关代码，标签列只读。
- 版本号由上传包提供，前端不再手填或预判格式/最高版本；409 `CONFLICT` 后按 `error.data` 弹覆盖确认并带
  `overwrite: true` 重提。
- 归档后 UI 禁止上传新版本、改基本信息和切换版本；下载失败时响应体是 Blob 包着的 JSON，
  用 `getRequestErrorMessage` 解析后提示。下载地址语义见架构文档。
- 网关详情的操作按钮（更新/恢复/下载/归档）通过 `layout/components/content-header/keys.ts` 的
  `headerActionsRef` Teleport 到顶栏，不占页面正文；共享详情的历史版本查看与安装区口径见架构文档。

## 验证

按改动范围验证新建、编辑回显、工具别名、协议切换、权限审批、观测，以及 Skill 上传/更新、历史版本和归档下载等受影响流程。
