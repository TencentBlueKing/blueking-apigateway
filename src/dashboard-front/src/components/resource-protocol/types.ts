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

import type { IDocsOpenAPISchema } from '@/services/types/docs/gateway';
import type { IOpenApiOperationSchema as IRequestOpenApiOperationSchema } from './request-params/types';
import type { IOpenApiOperationSchema as IResponseOpenApiOperationSchema } from './response-params/types';

/**
 * 完整的 OpenAPI Operation 协议结构，合并请求与响应协议定义。
 * 约定：`none_schema` 仅表示该资源无请求参数，不影响响应参数（`responses`）的展示。
 */
export type ResourceOpenApiOperationSchema = IRequestOpenApiOperationSchema & IResponseOpenApiOperationSchema;

/** 跨模块消费方（资源管理、环境详情、MCP 工具详情）共用的协议 Schema 联合类型。 */
export type ResourceProtocolSchema = ResourceOpenApiOperationSchema | IDocsOpenAPISchema;

/** 请求与响应协议组件统一接收的 detail 入参结构。 */
export interface IResourceProtocolDetail {
  openapi_schema?: ResourceProtocolSchema | null
  schema?: ResourceProtocolSchema | null
}
