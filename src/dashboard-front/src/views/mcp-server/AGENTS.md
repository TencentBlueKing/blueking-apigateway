# MCP 管理界面

- `components/CreateSlider.vue` 共用创建/编辑流程，基础表单由 `ServerBasicForm.vue` 承接，
  工具和提示选择在 Slider 内实现；`detail/Index.vue` 使用 `ServerTools.vue` / `ServerPrompts.vue`
  展示详情，权限审批和观测分别在 `permission/`、`observability/`。
- 提交时 `resource_names` 与 `tool_names` 按同一选择序列组装。回显、排序、删除和别名修改
  都要保留对应关系；Web 表单不要自行拼接代理数据库里的存储表示。
- 编辑使用 `patchServer`，创建使用 `createServer`；编辑提交只选择允许修改的字段。
  保留已有隐藏分类 ID，避免编辑表单未展示的分类被意外清除。
- `protocol_type`、`raw_response_enabled`、两个 OAuth2 客户端开关分别传输；
  不要由其中一个推断另一个。URL 预览由 `ServerBasicForm.vue` 结合服务名、前缀和协议生成。
- 工具/提示模板选择与基础表单校验都通过后才能提交；保留私有提示模板的确认流程。
  选择候选的环境改变后需检查候选刷新和旧选择回显。
- 观测页面的日志与调用链接口见 `src/services/source/gateway/mcp-server/log.ts`，指标接口见
  `src/services/source/gateway/mcp-server/metrics.ts`；共享视图类型见 `src/types/observability.ts`。
  日志、指标和 trace 查询有不同参数与结果。修改表格/图表时检查时间范围、空结果、错误和分页行为。
- 相关页面验证包括新建、编辑回显、工具别名、协议切换、权限和观测中受影响的流程；
  不另复制组件级构建/类型检查命令。

## Skill 模块

- 分两侧：`mcp-server/skill/` 为网关侧管理（列表、上传/更新侧滑、详情，走 `/gateways/{id}/skills/`），
  `agent/skill/` 为市场浏览/下载（只读，走 `/skill-marketplace/`，仅使用中的 Skill）。写操作、线上版本切换、
  归档/恢复/删除只有网关侧有，两套接口不可混用。路由受 `ENABLE_SKILL` 开关与 `mcp-skill` 权限点控制；
  网关侧接口只给网关管理员（运营者调用返回 403），与「MCP Server」一致，运营者看不到「Skill」菜单。
- 路径参数统一为完整的 `{skill_id}`（`g_{网关名}_{name}`），网关接口不接受 `p_` 前缀或别的网关的 ID；
  页面路由参数也传 `skill_id`，不要再传包内的 `name`。
- 两侧详情共用 `agent/components/MarketDetail.vue` 及 `SkillBasicInfo.vue`、`SkillFiles.vue`、
  `SkillGetGuide.vue`、`SkillVersionTable.vue`；差异靠 props（`showKind`、`canRollback`）和事件注入。
  改详情展示需同时验证两侧。网关详情的 `gatewayId` 来自 `gatewayStore.apigwId`，管理列表来自 `route.params.id`。
- 详情页 tab 区结构为「全宽 tab 头 + 下方 `BkResizeLayout`」：右栏「安装 Skill」位于 tab 之下、与内容区顶部对齐，
  紧贴主内容（仅 1px 分割线，无额外间距），只在 Skill 内容 tab 显示，宽度可按视口拖拽；文件区内部再套一个
  `placement="left"` 的 `BkResizeLayout` 承载文件树。网关侧详情操作（更新 / 恢复 / 下载 / 归档）通过
  `layout/components/content-header/keys.ts` 的 `headerActionsRef` Teleport 到顶栏右侧，不占用页面正文。
- 右侧安装区 `agent/components/SkillGetGuide.vue` 与市场卡片弹出的 `agent/components/SkillInstallDialog.vue` 共用：
  页签为「通用安装」「bk-cli」（不再有「准备身份和权限」步骤）。通用安装只有一步：一段含 `public_download_url`
  的提示词，底部并排「复制提示词」「下载 ZIP 包」两个按钮（不单独展示免登录地址）；
  bk-cli 只有一条命令「默认装到当前线上版本」（不传版本与目录，也不再展示步骤序号）。弹窗标题为「安装「{name}」」，
  靠 `showTitle` 隐藏栏目内的同名标题、`flushBody` 由弹窗控制左右内边距；市场卡片按钮是「安装」，
  点击按 skill_id 拉详情后弹窗。
- 上传/更新统一在 `mcp-server/skill/components/UploadSlider.vue`，列表页通过 ref 调 `show(skill?)`：
  不传为新建，传为更新。更新必须重新上传 Skill 包，侧滑打开时只回填不可变的 ID，名称、英文名、描述、版本、标签
  都留空并以新包为准（`applyPackage` 在更新态不改 `name`）。提交只有两条路径：新建 `POST /`、
  发布新版本 `POST {skill_id}/versions/`（multipart，新建与更新共用）。
- 上传仅接受 `.zip` 且 ≤ 2 M，先 `checkSkill` 预检再用 `package` 回填（`applyPackage`）。预检返回
  `errors`、`warnings`、`package`、`existing_skill`、`basic_info_diffs`；`errors` 非空或包解析失败时禁止提交；
  `existing_skill.status` 为归档时提示先恢复。
- 解析信息列表在更新态逐字段标「已变更」：基本信息用预检的 `basic_info_diffs` 判定，原值取打开侧滑时的
  `originInfo`（名称/英文名/描述/标签）并以「原值：」逐行展示；版本差异由前端比较 `currentVersion` 得出
  （`basic_info_diffs` 不含 version），线上版本与发布版本同一列展示、不再单独成行；标题右侧汇总「N 项信息变更」。
  ID 前缀 `g_{网关名}_` 只读、创建后不可改，总长 ≤ 64。
- Skill 文件新建与更新都必填；更新时表单内提示「更新需要上传新的 Skill 包，名称、描述和版本以新包为准」。
- 删除已选文件（`handleRemoveFile`）时基本信息不能原样残留：新建态清空整张表单并清掉 `currentVersion`/`latestVersion`
  （值全部派生自上传包，无文件也无法提交）；更新态回退到打开侧滑时的快照（同样只剩不可变的 ID）。
  若用户在 `applyPackage` 回填后又手动改过名称/英文名/描述/标签（与 `uploadedSnapshot` 比对，口径与 `getBasicInfo`
  一致，版本号不计入），删除前先弹确认；`uploadedSnapshot` 为空（预检失败/未返回包/预检中）说明没有自动填入可撤销，
  只清文件态、保留用户手填的内容。
- 表单长度：名称 64、英文名 64、描述 1024（均按 trim 后的字符数计）、标签最多 10 个且每个 1-64、trim + lowercase 去重。
  名称与英文名是两个独立常量（`SKILL_NAME_MAX_LENGTH` / `SKILL_DISPLAY_NAME_MAX_LENGTH`），不要共用。
- Skill 没有「是否公开」能力：列表不提供公开开关，上传/更新侧滑也没有该字段，不要新增
  `is_public` 或 `setSkillVisibility` 相关代码。标签列只读。
- 版本规则：必须是 `major.minor.patch` 三段数字，用 `VERSION_PATTERN` 校验（不带 v、无前导零、无后缀），
  不能用 `semverValid`——它会放行 `v1.2.0`、`1.2.0-beta.1`、`1.2.0+build`。默认值为空，包内版本为空时必须手动补；
  版本号始终可编辑且必填（新建与更新一致），更新时由新包自动填入。
  提示「需大于 `existing_skill.latest_version`，或与已有版本相同（覆盖）」；版本已存在时不预判，提交后按
  409 `CONFLICT` 的 `error.data`（SkillVersion）弹覆盖确认，确认后带 `overwrite: true` 重提。
  版本表格自实现三段比较，与 `semver` 并存，改动需保持一致。
- 删除前必须先归档；归档后不能上传新版本、改基本信息、切换版本，需先恢复。详情接口的 `download_url` 是需登录的
  页面下载地址（网关侧下载包内含 `declaration.yaml`，归档后仍可下载）；`public_download_url` 才是免登录地址，
  归档时为 null，npx/bk-cli 获取命令据此隐藏。
- 下载包名为 `{skill_id}-{version}.zip`，解压目录为 `name`；npx 命令用 `public_download_url`（市场侧下载包
  不含 `declaration.yaml`），bk-cli 用 `bk-cli skills install skillhub: {skill_id}`（默认装到线上版本）。
  下载失败时响应体是 Blob 包着的 JSON，用 `getRequestErrorMessage` 解析后提示。
- 前端不做包解析，上传后统一由后端 `-/check/` 预检返回 `package`/`errors`/`warnings`。同一词条须同步
  `locales/cn.json` / `en.json` 两个文件并保持行号一致。
