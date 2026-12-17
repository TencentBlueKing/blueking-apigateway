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

// Skill 市场 /backend/skill-marketplace/ 的接口出入参

export type SkillType = 'platform' | 'gateway';
export type SkillStatus = 'published' | 'archived';
export type MarketSkillOrderBy = '-published_time' | '-download_count' | 'name';
export type GatewaySkillOrderBy = '-updated_time' | 'name' | '-download_count';

// 关联的网关，display_name 按界面语言返回，没填时为网关名
export interface IGatewayRef {
  name: string
  display_name: string
}

// 线上版本调用的一个接口，与编排里的 uses 一一对应
export interface ISkillApiRef {
  gateway_name: string
  resource_name: string
}

// 更新说明，来自上传包，页面不能编辑；date 为 YYYY-MM-DD
export interface IChangelog {
  date: string
  content: string
}

// Skill 包内的文件，path 相对 {name}/
export interface ISkillFile {
  path: string
  content: string
}

// 一个版本：历史版本列表的一行、详情的 current_version、409 的 error.data
export interface ISkillVersion {
  version: string
  is_current: boolean
  changelog: IChangelog | null
  published_by: string
  published_time: string
  // 版本包的体积（字节），接口未返回时展示 --
  size?: number | null
}

export interface IMarketSkillListItem {
  skill_id: string
  type: SkillType
  name: string
  display_name: string
  description: string
  tags: string[]
  version: string
  gateway: IGatewayRef | null
  related_gateways: IGatewayRef[]
  download_count: number
  published_time: string
  // 市场标记的精选 Skill，卡片右上角展示「精选」角标
  is_featured?: boolean
}

export interface IMarketSkillDetail {
  skill_id: string
  type: SkillType
  name: string
  display_name: string
  description: string
  tags: string[]
  gateway: IGatewayRef | null
  // 网关 Skill 调用的环境，内置 Skill 为 null
  stage: string | null
  apis: ISkillApiRef[]
  current_version: ISkillVersion
  version_count: number
  // 页面下载地址，需登录；下载包不含 declaration.yaml
  download_url: string
  // 免登录下载地址，给 npx 临时使用；不是使用中时为 null
  public_download_url: string | null
  download_count: number
  // 详情接口未约定该字段，后端返回时优先使用
  related_gateways?: IGatewayRef[]
}

export interface IGatewaySkillListItem {
  skill_id: string
  name: string
  // 中文名原值
  display_name: string
  // 英文名原值，没填时为 null
  display_name_en: string | null
  description: string
  tags: string[]
  version: string
  status: SkillStatus
  download_count: number
  updated_by: string
  updated_time: string
}

export interface IGatewaySkillDetail {
  skill_id: string
  name: string
  display_name: string
  display_name_en: string | null
  description: string
  tags: string[]
  status: SkillStatus
  current_version: ISkillVersion
  // 线上版本调用的环境
  stage: string | null
  apis: ISkillApiRef[]
  version_count: number
  // 页面下载地址，需登录；网关侧下载包内含 declaration.yaml，已归档时仍可下载
  download_url: string
  // 免登录下载地址，给 npx 临时使用；已归档时为 null
  public_download_url: string | null
  download_count: number
  created_by: string
  created_time: string
  updated_by: string
  updated_time: string
  related_gateways?: IGatewayRef[]
}

export interface ISkillFilesOutput {
  name: string
  version: string
  files: ISkillFile[]
}

export interface ISkillListQuery {
  type?: SkillType
  tag?: string
  keyword?: string
  order_by?: MarketSkillOrderBy
  offset?: number
  limit?: number
}

export interface ISkillCountsQuery {
  tag?: string
  keyword?: string
}

// 「全部」由前端把 platform、gateway 相加
export interface ISkillCountsOutput {
  platform: number
  gateway: number
}

export interface ISkillTagQuery {
  type?: SkillType
  keyword?: string
}

export interface ISkillTag {
  name: string
  skill_count: number
}

export interface IErrorBody {
  code?: string | number
  message?: string
  data?: unknown
}
