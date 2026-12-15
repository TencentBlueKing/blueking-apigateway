# MCP 管理界面

## 创建与编辑

- 列表创建/编辑与详情编辑共用 [CreateSlider.vue](components/CreateSlider.vue)；基础表单由
  [ServerBasicForm.vue](components/ServerBasicForm.vue) 承接，工具和提示选择表在 Slider 内实现。
  详情用 [ServerTools.vue](components/ServerTools.vue) / [ServerPrompts.vue](components/ServerPrompts.vue)，
  权限审批在 `permission/`，观测在 `observability/`（日志、图表等 UI 组件在 `components/`）。
- `resource_names` 与 `tool_names` 从同一 `toolSelections` 按索引生成，回显靠资源名到索引的映射；
  别名按资源 id 同步候选源与选中项，删除和失效过滤按 id + name 处理。没有独立排序动作，顺序即工具表顺序，
  不要在 Web 表单拼接代理库里的存储表示。
- 创建走 `createServer`（POST），编辑走 `patchServer`（PATCH）；编辑只提交字段白名单，不含 `name`、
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
  `show(skill)`。更新必须重新上传包，打开侧滑时只回填不可变 ID；`applyPackage` 在更新态不改 `name`。
- 上传仅接受 `.zip` 且不超过 2 M。先 `checkSkill` 预检，再用 `package` 回填；预检字段有 `errors`、
  `warnings`、`package`、`existing_skill`、`basic_info_diffs`。`errors` 非空或包解析失败禁止提交，
  `existing_skill.status` 为归档时提示先恢复。`basic_info_diffs` 目前只用于“包中信息与线上不一致”的汇总提示，
  没有逐字段原值展示，也不包含版本。
- 删除文件：新建态清空整张表单并清掉 `currentVersion` / `latestVersion`；更新态回退到打开侧滑时的快照。
  若用户在回填后又改过名称/英文名/描述/标签（按 `uploadedSnapshot` 与 `getBasicInfo` 口径比较，版本不计），
  删除前先确认；`uploadedSnapshot` 为空时只清文件态、保留手填内容。
- ID 前缀 `g_{网关名}_` 只读、创建后不可改，总长 ≤ 64。名称 64、英文名 64、描述 1024（按 trim 后字符数），
  标签最多 10 个且每个 1-64，trim + lowercase 去重；名称与英文名分别用 `SKILL_NAME_MAX_LENGTH` /
  `SKILL_DISPLAY_NAME_MAX_LENGTH`，不要共用。Skill 没有公开开关，不要新增 `is_public` /
  `setSkillVisibility` 相关代码，标签列只读。
- 版本号必填且可编辑，包内为空时需手填；格式、最高版本提示与覆盖规则见架构文档。上传表单只在
  409 `CONFLICT` 后按 `error.data` 弹覆盖确认并带 `overwrite: true` 重提；版本表格自实现三段比较，
  与 `semver` 并存，改动需保持一致。
- 归档后 UI 禁止上传新版本、改基本信息和切换版本；下载失败时响应体是 Blob 包着的 JSON，
  用 `getRequestErrorMessage` 解析后提示。下载地址语义见架构文档。
- 网关详情的操作按钮（更新/恢复/下载/归档）通过 `layout/components/content-header/keys.ts` 的
  `headerActionsRef` Teleport 到顶栏，不占页面正文；共享详情的历史版本查看与安装区口径见架构文档。

## 验证

按改动范围验证新建、编辑回显、工具别名、协议切换、权限审批、观测，以及 Skill 上传/更新、历史版本和归档下载等受影响流程。
