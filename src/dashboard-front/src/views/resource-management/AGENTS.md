# 资源管理

- [编辑页](settings/edit/Index.vue)供创建、编辑和克隆共用。AI 网关也能有普通资源，表单选择还要看路由的 `kind`。
- `none_schema: true` 表示明确无请求参数，仍可有 `responses`。保存后重新打开时应保留响应定义。
  普通资源将编辑器的 `requestBody` 写入 `openapi_schema.request_body`，仅当本次协议非空且原有版本存在时带上 `version`。
  模型代理不提交 `openapi_schema`。
- 改共享协议组件 `@/components/resource-protocol`（`src/components/resource-protocol/`）及协议转换时检查嵌套对象、数组、空值、媒体类型和保存回显，兼顾[环境详情](../stage-management/overview/detail-mode/components/ResourceDetails.vue)与 [MCP 工具](../mcp-server/components/ServerTools.vue)的只读展示。
- 导入预检通过后还需选择并提交才会保存。版本详情与草稿编辑使用不同 API，SDK 包名和地址取服务层返回值。
- 页面验证按改动覆盖新增、编辑、克隆或导入及保存后重新打开的流程。
