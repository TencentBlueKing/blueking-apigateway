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
  BodyParameterType,
  IFlatSchemaFieldRow,
  IJsonSchemaObject,
  JsonSchema,
  ScalarParameterType,
} from '../schema-fields';

export {
  BODY_PARAMETER_TYPES,
  JSON_SCHEMA_TYPES,
  SCALAR_PARAMETER_TYPES,
} from '../schema-fields';

export type {
  BodyParameterType,
  IJsonSchemaObject,
  JsonSchema,
  JsonSchemaType,
  ScalarParameterType,
} from '../schema-fields';

export const PARAMETER_LOCATIONS = [
  'header',
  'query',
  'path',
] as const;

export const JSON_SCHEMA_STRING_FORMATS = [
  'date-time',
  'date',
  'time',
  'email',
  'hostname',
  'ipv4',
  'ipv6',
  'uri',
  'uuid',
  'binary',
] as const;

export type ParameterLocation = typeof PARAMETER_LOCATIONS[number];
export type RequestParamsImportMode = 'openapi' | 'json-example';

export interface IRequestFieldRow {
  children?: IRequestFieldRow[]
  description: string
  id: string
  name: string
  options: IJsonSchemaObject
  sourceSchema?: JsonSchema
  required: boolean
  type: BodyParameterType
}

export interface IRequestParameterRow {
  description: string
  id: string
  in: ParameterLocation
  name: string
  options: IJsonSchemaObject
  sourceSchema?: JsonSchema
  required: boolean
  type: ScalarParameterType
  source?: IOpenApiParameter
}

export interface IRequestBodyState {
  mediaType: string
  required: boolean
  root: IRequestFieldRow
  source?: IOpenApiRequestBody
}

export interface IRequestParamsState {
  body?: IRequestBodyState
  parameters: Record<ParameterLocation, IRequestParameterRow[]>
}

export interface IOpenApiParameter {
  description?: string
  in: string
  name: string
  required?: boolean
  schema?: JsonSchema
  type?: string
  [key: string]: unknown
}

export interface IOpenApiRequestBody {
  content: Record<string, { schema?: JsonSchema }>
  description?: string
  required?: boolean
  [key: string]: unknown
}

export interface IOpenApiOperationSchema {
  version?: string
  /** 仅表示该资源无请求参数（请求侧只读空态生效），不影响响应参数展示。 */
  none_schema?: boolean
  parameters?: IOpenApiParameter[]
  requestBody?: IOpenApiRequestBody
  [key: string]: unknown
}

export interface IRequestParamsDetail {
  openapi_schema?: IOpenApiOperationSchema | IDocsOpenAPISchema | null
  schema?: IOpenApiOperationSchema | IDocsOpenAPISchema | null
}

export interface IRequestParamsValue {
  parameters: IOpenApiParameter[]
  requestBody: IOpenApiRequestBody | null
}

export type IFlatRequestFieldRow = IFlatSchemaFieldRow<IRequestFieldRow>;
