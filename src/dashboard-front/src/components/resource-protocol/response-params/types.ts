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
} from '../schema-fields';

export {
  BODY_PARAMETER_TYPES,
} from '../schema-fields';

export type {
  BodyParameterType,
  IJsonSchemaObject,
  JsonSchema,
};

export interface IResponseFieldRow {
  children?: IResponseFieldRow[]
  description: string
  id: string
  name: string
  options: IJsonSchemaObject
  sourceSchema?: JsonSchema
  required: boolean
  type: BodyParameterType
}

export interface IOpenApiResponse {
  [key: string]: unknown
  content?: Record<string, {
    schema?: JsonSchema
    [key: string]: unknown
  }>
  description: string
}

export interface IOpenApiOperationSchema {
  [key: string]: unknown
  none_schema?: boolean
  responses?: Record<string, IOpenApiResponse>
}

export interface IResponseParamsDetail {
  openapi_schema?: IOpenApiOperationSchema | IDocsOpenAPISchema | null
  schema?: IOpenApiOperationSchema | IDocsOpenAPISchema | null
}

export interface IResponseState {
  code: string
  expanded: boolean
  id: string
  root: IResponseFieldRow
  source?: IOpenApiResponse
}

export type IFlatResponseFieldRow = IFlatSchemaFieldRow<IResponseFieldRow>;

export type IResponseParamsValue = Record<string, IOpenApiResponse>;
