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
import type {
  IOpenApiParameter,
  IOpenApiRequestBody,
  IOpenApiOperationSchema as IRequestOpenApiOperationSchema,
  IRequestParamsDetail,
  IRequestParamsValue,
  ParameterLocation,
} from './request-params/types';
import type {
  IOpenApiResponse,
  IOpenApiOperationSchema as IResponseOpenApiOperationSchema,
  IResponseParamsDetail,
  IResponseParamsValue,
} from './response-params/types';
import type {
  BodyParameterType,
  IJsonSchemaObject,
  JsonSchema,
  JsonSchemaType,
  ScalarParameterType,
} from './schema-fields';

/** 完整的 OpenAPI Operation 协议结构，同时覆盖请求参数、请求体、响应及空协议标记。 */
export interface IResourceOpenApiOperationSchema
  extends IRequestOpenApiOperationSchema, IResponseOpenApiOperationSchema {
  version?: string
  none_schema?: boolean
  parameters?: IOpenApiParameter[]
  requestBody?: IOpenApiRequestBody
  responses?: Record<string, IOpenApiResponse>
}

/** 跨模块消费方（资源管理、环境详情、MCP 工具详情）共用的协议 Schema 联合类型。 */
export type ResourceProtocolSchema = IResourceOpenApiOperationSchema | IDocsOpenAPISchema;

/** 请求与响应协议组件统一接收的 detail 入参结构。 */
export interface IResourceProtocolDetail {
  openapi_schema?: ResourceProtocolSchema | null
  schema?: ResourceProtocolSchema | null
}

export type {
  BodyParameterType,
  IJsonSchemaObject,
  IOpenApiParameter,
  IOpenApiRequestBody,
  IOpenApiResponse,
  IRequestOpenApiOperationSchema,
  IRequestParamsDetail,
  IRequestParamsValue,
  IResponseOpenApiOperationSchema,
  IResponseParamsDetail,
  IResponseParamsValue,
  JsonSchema,
  JsonSchemaType,
  ParameterLocation,
  ScalarParameterType,
};
