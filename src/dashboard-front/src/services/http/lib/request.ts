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

import axios, { type AxiosRequestConfig } from 'axios';
import Cookie from 'js-cookie';

import requestMiddleware from '../middleware/request';
import responseMiddleware from '../middleware/response';

import { getHttpEnv } from './env-provider';
import { getActiveRequestSignal } from './request-signal';
import { paramsSerializer } from './utils';

export type Method = 'get' | 'delete' | 'post' | 'put' | 'download' | 'patch';
export interface IRequestConfig {
  url: string
  method: Method
  params?: object
  payload?: {
    timeout?: number
    permission?: 'page' | 'dialog' | 'catch'
    catchError?: boolean
  } & AxiosRequestConfig
}

interface IInternalAxiosConfig extends AxiosRequestConfig {
  headers: Record<string, string>
  payload?: IRequestConfig['payload']
}

/* @ts-expect-error */
if (axios.interceptors.response.handlers.length < 1) {
  requestMiddleware(axios.interceptors.request);
  responseMiddleware(axios.interceptors.response);
}

axios.defaults.headers.common['X-Requested-With'] = 'XMLHttpRequest';
// if (CSRFToken !== undefined) {
//   axios.defaults.headers.common['X-CSRFToken'] = CSRFToken;
// } else {
//   console.warn('Can not find csrftoken in document.cookie');
// }
const defaultConfig: IInternalAxiosConfig = {
  timeout: 120000,
  headers: {},
  withCredentials: true,
  paramsSerializer: { serialize: paramsSerializer },
};

export default class Request {
  static supportMethods = ['get', 'post', 'delete', 'put', 'patch'];
  static bodyDataMethods = ['post', 'put', 'delete', 'patch'];

  config: IRequestConfig;

  constructor(config = {} as IRequestConfig) {
    this.config = config;
  }

  get axiosConfig() {
    const CSRF_TOKEN_KEY = getHttpEnv().BK_DASHBOARD_CSRF_COOKIE_NAME || 'bk_apigw_dashboard_csrftoken';
    const CSRFToken = Cookie.get(CSRF_TOKEN_KEY);

    if (CSRFToken) {
      defaultConfig.headers['X-CSRFToken'] = CSRFToken;
    }
    // 后端 CSRF Cookie 名称带域名哈希，需等首屏 env-vars/ 返回后才写入 BK_DASHBOARD_CSRF_COOKIE_NAME；
    // 非写方法（get / download）不依赖 X-CSRFToken，仅在写方法缺失该 Cookie 时告警，避免首屏初始化阶段产生控制台无效噪音
    else if (Request.bodyDataMethods.includes(this.config.method)) {
      console.warn('Can not find csrftoken in document.cookie');
    }

    const config: IInternalAxiosConfig = Object.assign({}, defaultConfig, {
      baseURL: window.BK_DASHBOARD_URL,
      url: this.config.url,
      method: this.config.method,
      payload: this.config.payload || {},
    });

    if (this.config.params) {
      if (Request.bodyDataMethods.includes(this.config.method)) {
        config.data = this.config.params;
      }
      else {
        config.params = this.config.params;
      }
    }

    if (this.config.payload) {
      const { headers, ...restPayload } = this.config.payload;
      Object.assign(config, restPayload);
      if (headers) {
        config.headers = Object.assign({}, config.headers, headers) as Record<string, string>;
      }
    }

    // 自动为未显式指定取消控制的 GET 请求挂载当前调用栈的 AbortSignal（如 useAgRequest）；
    // 写请求（POST/PUT/PATCH/DELETE）不自动中止，避免服务端已落库但前端收不到回执；
    // 文件下载（GET + responseType: 'blob'）不自动中止，避免离开页面时导出被静默取消
    if (
      this.config.method === 'get'
      && config.responseType !== 'blob'
      && !config.signal
      && !config.cancelToken
    ) {
      const activeSignal = getActiveRequestSignal();
      if (activeSignal) {
        config.signal = activeSignal;
      }
    }

    return config;
  }

  run<T = unknown>(): Promise<T> {
    return axios(this.axiosConfig).then(data => data?.data as T);
  }
}
