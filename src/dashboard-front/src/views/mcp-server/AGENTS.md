# MCP 管理界面

- [创建与编辑](components/CreateSlider.vue)按同一选择顺序提交 `resource_names` 和 `tool_names`。
  回显、排序、删除和改别名时保持一一对应。编辑仅提交允许修改的字段，保留隐藏的分类 ID。
- 协议、原始响应模式和两个 OAuth2 客户端开关独立传输。切换协议时核对 URL 预览。
- 切换环境时检查候选刷新和旧选择回显。提交前校验基础表单、工具和提示模板选择，保留私有提示模板确认。
- 观测页的[日志与调用链](../../services/source/gateway/mcp-server/log.ts)和[指标](../../services/source/gateway/mcp-server/metrics.ts)各有查询参数与结果。修改时核对时间范围、分页、空结果和错误展示。
- 按改动验证新建、编辑回显、权限和观测等受影响流程。涉及产品 Skill 时见 [Skill 管理与市场](../../../docs/architecture.md#skill-管理与市场)。
