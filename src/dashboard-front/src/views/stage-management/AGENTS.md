# 环境管理

- [环境概览](overview/Index.vue)协调布局、`stageId` 和更新事件。卡片与详情分别获取列表和刷新数据。
  修改共享展示时核对两种布局的环境切换与编辑回显。资源详情复用共享协议组件 `@/components/resource-protocol`，只读展示。
- 普通发布按环境、资源版本、发布记录和数据面核对事件。请求受理后仍需等待加载结果。
  可编程网关另有 [PaaS 部署状态](overview/components/ReleaseProgrammable.vue)，不能从普通发布状态推断。
- [发布历史](release-record/Index.vue)保留进行中、失败、超时和事件详情。检查切换页面、关闭弹窗及卸载后相关轮询是否停止。
- 验证受影响的发布成功和失败分支。不要为验证展示改动执行真实生产发布。
