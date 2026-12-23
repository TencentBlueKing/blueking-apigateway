# 功能: MCP服务 - MCP Server配置

**模块**: MCP服务
**页面**: /gateways/:id/mcp/detail/:serverId
**优先级**: P2
**前置条件**: 已登录，且已创建MCP Server

## 场景: 查看详情、Tool、接入配置和自定义文档

- **假设** 用户已进入MCP Server详情页
- **当** 用户查看详情页、Tool 列表、接入配置和使用指引
- **并且** 新增、编辑、删除用户自定义文档
- **那么** Tool 列表、接入配置、使用指引、自定义文档接口返回与操作一致
- **并且** 接入配置中 `codebuddy` 和 `cursor` 的显示名称分别为 WorkBuddy Code 和 Grok Build
- **并且** Prompt 只在远程 Prompt 接口可用时观察，不强依赖外部服务

## 场景: 查看并保存可用的 Prompt

- **假设** 测试账号可以读取 bk-aidev 中预置的测试 Prompt，且网关有已发布的环境
- **当** 用户从列表选中该 Prompt 并查看详情
- **并且** 用户创建 MCP Server 并保存选中的 Prompt，再编辑服务并更新 Prompt 选择
- **那么** Prompt 详情展示测试正文，服务详情中的 Prompt 与各次保存时的选择一致

## 场景: 所选 Prompt 已不可用时保存失败

- **假设** 测试账号已在编辑页选中一个测试 Prompt，随后该测试 Prompt 被删除
- **当** 用户修改服务描述并提交
- **那么** 页面提示保存失败，服务详情仍显示原有描述和 Prompt 配置

## 场景: 远程 Prompt 列表返回有效结构

- **假设** 环境已启用 MCP Prompt
- **当** 查询当前测试网关的远程 Prompt 列表
- **那么** 请求成功且返回 prompts 数组，不能将接口错误视为空列表
