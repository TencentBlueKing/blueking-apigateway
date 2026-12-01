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

// 网关 Skill /backend/gateways/{gateway_id}/skills/ 的接口出入参
// 全部接口（包括查看、下载）只给网关管理员，路径参数统一为 {skill_id}

import type {
  GatewaySkillOrderBy,
  IChangelog,
  ISkillApiRef,
  SkillStatus,
} from '../skill';

export interface IGatewaySkillListQuery {
  keyword?: string
  // 标签名，不区分大小写
  tag?: string
  status?: SkillStatus
  order_by?: GatewaySkillOrderBy
  offset?: number
  limit?: number
}

export interface IGatewaySkillTagQuery {
  // 搜索标签名
  keyword?: string
}

// 预检的一条 error 或 warning，file、field 可能为 null
export interface ISkillValidationMessage {
  file: string | null
  field: string | null
  message: string
}

export interface ISkillCheckInput {
  file: File
  // 更新侧滑传当前 Skill 的完整 ID，包里的 name 与它不一致时报 error
  skill_id?: string
}

export interface ISkillCheckPackage {
  name: string
  display_name: string
  display_name_en: string | null
  description: string
  tags: string[]
  version: string
  changelog: IChangelog | null
  stage: string | null
  apis: ISkillApiRef[]
}

// 本网关已有的同名 Skill，只带 ID、版本和状态
export interface ISkillCheckExisting {
  skill_id: string
  current_version: string
  // 还没有可用版本时为 null
  latest_version: string | null
  status: SkillStatus
}

export interface ISkillCheckOutput {
  errors: ISkillValidationMessage[]
  warnings: ISkillValidationMessage[]
  // 包解析失败时为 null
  package: ISkillCheckPackage | null
  // 没有同名 Skill 时为 null
  existing_skill: ISkillCheckExisting | null
  // 包里和线上不同的字段：display_name、display_name_en、description、tags
  basic_info_diffs: string[]
}

// 上传（新建 Skill）与发布新版本共用字段
export interface ISkillVersionPayload {
  file: File
  display_name: string
  // 不填或空字符串表示没有
  display_name_en?: string | null
  description: string
  tags: string[]
  version: string
  // 版本号已存在时覆盖
  overwrite?: boolean
}

export type ISkillUploadInput = ISkillVersionPayload;
export type ISkillPublishVersionInput = ISkillVersionPayload;

// 更新侧滑没选文件时只改基本信息，不产生新版本
export interface ISkillBasicInfoInput {
  display_name: string
  display_name_en?: string | null
  description: string
  tags: string[]
}

export interface ISkillStatusInput {
  status: SkillStatus
}

export interface ISkillVersionInput {
  version: string
}

// 上传、发布新版本成功时只返回 skill_id
export interface ISkillUploadOutput {
  skill_id: string
}
