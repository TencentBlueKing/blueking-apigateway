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

import type { IAPIDebugHistoriesListOutput } from '@/services/types/gateway/api-test';

/** 可传入参数编辑表的参数项（兼容 OpenAPI Parameter、历史记录 KV 行和编辑行） */
export interface IPayloadRowInput {
  id?: number | string
  isEdit?: boolean
  name: string
  value?: string
  type?: string
  instructions?: string
  description?: string
  in?: string
  required?: boolean
  options?: unknown
  default?: string
  schema?: {
    type?: string | string[]
    default?: unknown
    enum?: unknown[]
    [key: string]: unknown
  }
}

/** 参数编辑表内部规范化行结构 */
export interface IEditTableRow {
  id?: number | string
  isEdit?: boolean
  name: string
  value: string
  type: string
  instructions: string
  required?: boolean
  options?: unknown
  default?: string
}

/** 预设 Header 分组 */
export interface IPresetHeaderGroup {
  id: string
  name: string
  list: Array<Partial<IEditTableRow> & {
    name: string
    value: string
  }>
}

/** 预设 Header 下拉选项 */
export interface IPresetHeaderOption {
  name: string
  value: string
  isEdited: boolean
}

export type ResourceDebugKey = `${number}:${number}:${number}`;

/** 请求参数区 Schema 和用户草稿共用的结构 */
export interface IDebugPayloadSchema {
  rawPayload?: { text: string }
  queryPayload?: IPayloadRowInput[]
  pathPayload?: IPayloadRowInput[]
  priorityPath?: IPayloadRowInput[]
  headersPayload?: IPayloadRowInput[]
}

/** Header 展示表格行 */
export interface IHeaderRow {
  name: string
  value: unknown
}

/** 调用历史记录表格扩展行 */
export interface IRequestRecordRow extends IAPIDebugHistoriesListOutput {
  activeIndex?: string
  editorText?: string
  requestBody?: string
  responseBody?: string
  requestHeaderList?: IHeaderRow[]
  responseHeaderList?: IHeaderRow[]
}
