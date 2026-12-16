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

import type { AxiosRequestConfig, AxiosResponse } from 'axios';

export interface IHttpErrorDetail {
  code: string
  message: string
  data?: {
    login_url?: string
    [key: string]: unknown
  }
}

export interface IHttpErrorResponseBody {
  error?: IHttpErrorDetail
}

export type HttpErrorRequestConfig = AxiosRequestConfig & {
  payload?: {
    catchError?: boolean
    [key: string]: unknown
  }
};

export type HttpErrorResponse = Partial<AxiosResponse<IHttpErrorResponseBody>> & {
  config?: HttpErrorRequestConfig
};

export default class RequestError extends Error {
  code: number | string;
  message: string;
  response?: HttpErrorResponse;
  config?: HttpErrorRequestConfig;
  constructor(
    code: number | string,
    message: string,
    response?: HttpErrorResponse,
    config?: HttpErrorRequestConfig,
  ) {
    super(message);
    this.code = code;
    this.message = message;
    this.response = response;
    this.config = config ?? response?.config;
  }
}
