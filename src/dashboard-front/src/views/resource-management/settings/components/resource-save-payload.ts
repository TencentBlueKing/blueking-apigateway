/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) 2026 Tencent. All rights reserved.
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

import type { IDocsOpenAPISchema } from '@/services/types/docs/gateway';
import type {
  IResourceInputSLZ,
  IResourceRetrieveOutput,
} from '@/services/types/gateway/resource';

export interface IResourceDetailBackendConfig {
  path: string
  path_copy?: string
  method: string
  match_subpath?: boolean
  timeout?: number
  [key: string]: unknown
}

export interface IResourceDetailForm extends Omit<IResourceRetrieveOutput, 'backend' | 'schema' | 'kind' | 'description'> {
  kind?: 'standard' | 'ai'
  description: string
  label_ids: number[]
  path_copy: string
  match_subpath_copy: boolean
  backend: {
    id: number
    config: IResourceDetailBackendConfig
  }
  schema?: IDocsOpenAPISchema
  openapi_schema?: IDocsOpenAPISchema
}

/**
 * 基于资源详情表单状态构建更新接口提交体。
 * 深拷贝 backend.config，避免 AI 模型代理清空配置时污染页面表单状态。
 */
export const buildResourceDetailSavePayload = (
  formData: IResourceDetailForm,
  isAIGateway: boolean,
): IResourceInputSLZ => {
  const isModelProxy = formData.kind === 'ai';
  const payload: IResourceInputSLZ = {
    name: formData.name,
    description: formData.description,
    description_en: formData.description_en,
    method: formData.method,
    path: formData.path,
    is_public: formData.is_public,
    allow_apply_permission: formData.allow_apply_permission,
    auth_config: { ...formData.auth_config },
    label_ids: [...formData.label_ids],
    backend: {
      id: formData.backend.id,
      config: isModelProxy ? {} : { ...formData.backend.config },
    },
  };

  if (isAIGateway && formData.kind) {
    payload.kind = formData.kind;
  }

  // AI 网关模型代理不提交普通代理字段与 OpenAPI Schema
  if (!isModelProxy) {
    payload.match_subpath = formData.match_subpath;
    payload.enable_websocket = formData.enable_websocket;
    if (formData.openapi_schema !== undefined) {
      payload.openapi_schema = formData.openapi_schema;
    }
  }

  return payload;
};
