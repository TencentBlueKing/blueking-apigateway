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

import RequestParams from './request-params/Index.vue';
import ResponseParams from './response-params/Index.vue';

export {
  RequestParams,
  ResponseParams,
};

export type RequestParamsInstance = InstanceType<typeof RequestParams>;
export type ResponseParamsInstance = InstanceType<typeof ResponseParams>;

export type {
  BodyParameterType,
  IJsonSchemaObject,
  IOpenApiParameter,
  IOpenApiRequestBody,
  IOpenApiResponse,
  IRequestOpenApiOperationSchema,
  IRequestParamsDetail,
  IRequestParamsValue,
  IResourceOpenApiOperationSchema,
  IResourceProtocolDetail,
  IResponseOpenApiOperationSchema,
  IResponseParamsDetail,
  IResponseParamsValue,
  JsonSchema,
  JsonSchemaType,
  ParameterLocation,
  ResourceProtocolSchema,
  ScalarParameterType,
} from './types';
