/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
 * Licensed under the MIT License (the "License"); you may not use this file except
 * in compliance with the License. You may obtain a copy of the License at
 *
 *     http://opensource.org/licenses/MIT
 *
 * Unless required by applicable law or agreed to in writing, software distributed under
 * the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
 * either express or implied. See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * We undertake not to change the open source license (MIT license) applicable
 * to the current version of the project delivered to anyone in the future.
 */

/*
* 可编程网关部署事件相关类型
*  */

// 框架步骤接口
interface IFrameworkStep {
  name: string // 步骤名称
  display_name: string // 显示名称
  skipped: boolean // 是否跳过
}

// 实例步骤接口
interface IInstanceStep {
  name: string // 步骤名称
  display_name: string // 显示名称
  skipped: boolean // 是否跳过
  uuid: string // 唯一标识符
  status: null | string // 状态
  start_time: null | string // 开始时间
  complete_time: null | string // 完成时间
}

// 源信息接口
interface ISourceInfo {
  source_type: string // 源类型
  type: string // 类型
  trunk_url: string // 主干URL
  repo_url: string // 仓库URL
  source_dir: string // 源目录
  repo_fullname: string // 仓库全名
  diff_feature: {
    method: null | string // 差异方法
    enabled: boolean // 是否启用
  }
  linked_to_internal_svn: boolean // 是否链接到内部SVN
  display_name: string // 显示名称
}

// 服务信息接口
interface IServiceInfo {
  name: string // 服务名称
  display_name: string // 显示名称
  is_provisioned: boolean // 是否已配置
  service_id: string // 服务ID
  category_id: number // 类别ID
}

// 帮助文档接口
interface IHelpDoc {
  title: string // 标题
  location: string // 位置
  short_description: string // 简短描述
  link: string // 链接
  name: string // 名称
  text: string // 文本
  description: string // 描述
}

// 准备阶段显示块接口
interface IDisplayBlocksPreparation {
  source_info: ISourceInfo // 源信息
  services_info: IServiceInfo[] // 服务信息数组
  prepare_help_docs: IHelpDoc[] // 准备帮助文档数组
}

// 运行时信息接口
interface IRuntimeInfo {
  image: string // 镜像
  slugbuilder: null | string // 构建器
  slugrunner: null | string // 运行器
  buildpacks: {
    id: number // 构建包ID
    language: string // 语言
    name: string // 名称
    display_name: string // 显示名称
    description: string // 描述
  }[]
}

// 构建阶段显示块接口
interface IDisplayBlocksBuild {
  runtime_info: IRuntimeInfo // 运行时信息
  build_help_docs: IHelpDoc[] // 构建帮助文档数组
}

// 访问信息接口
interface IAccessInfo {
  address: string // 地址
  type: string // 类型
}

// 发布阶段显示块接口
interface IDisplayBlocksRelease {
  access_info: IAccessInfo // 访问信息
  release_help_docs: IHelpDoc[] // 发布帮助文档数组
}

// 事件接口
export interface IEvent {
  id: number // 事件ID
  event: string // 事件名称
  data: string // 事件数据
}

// 事件框架接口
export interface IEventsFramework {
  display_name: string // 显示名称
  type: string // 类型
  steps: IFrameworkStep[] // 步骤数组
  display_blocks: IDisplayBlocksPreparation | IDisplayBlocksBuild | IDisplayBlocksRelease // 显示块
}

// PaaS事件实例接口
export interface IPaasEventInstance {
  display_name: string // 显示名称
  type: string // 类型
  steps: IInstanceStep[] // 步骤数组
  display_blocks: IDisplayBlocksPreparation | IDisplayBlocksBuild | IDisplayBlocksRelease | null // 显示块
  uuid: string // 唯一标识符
  status: null | string // 状态
  start_time: null | string // 开始时间
  complete_time: null | string // 完成时间
}

// PaaS部署信息接口
export interface IPaasDeployInfo {
  deploy_result: {
    logs?: string
    log?: string
    err_detail?: string
    status?: string
  }
  events: IEvent[] // 事件数组
  events_framework: IEventsFramework[] // 事件框架数组
  events_instance: IPaasEventInstance[] // 事件实例数组
}

// 网关事件接口
export interface IGatewayEvent {
  id: number // 事件ID
  release_history_id: number // 发布历史ID
  name: string // 事件名称
  step: number // 步骤
  status: string // 状态
  created_time: string // 创建时间
  // 详情
  detail: {
    err_msg?: string
  }
}

// 网关事件模板接口
export interface IGatewayEventTemplate {
  name: string // 模板名称
  description: string // 描述
  step: number // 步骤
}

// 事件响应接口
export interface IEventResponse {
  created_by: string // 创建者
  created_time: string // 创建时间
  duration: number // 持续时间
  events: IGatewayEvent[] // 网关事件数组
  events_template: IGatewayEventTemplate[] // 网关事件模板数组
  id: number // 响应ID
  paas_deploy_info: IPaasDeployInfo // PaaS部署信息
  resource_version_display: string // 资源版本显示
  source: string // 来源
  stage: {
    id: number // 阶段ID
    name: string // 阶段名称
  }
  status: string // 状态
}
