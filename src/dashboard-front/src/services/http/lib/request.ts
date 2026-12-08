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

import { has } from 'lodash-es';
import axios, { type AxiosRequestConfig, type CancelTokenSource } from 'axios';
import Cookie from 'js-cookie';

import { setCancelTokenSource } from '../index';
import requestMiddleware from '../middleware/request';
import responseMiddleware from '../middleware/response';

import Cache, { type CacheExpire, type CacheValue } from './cache';
import { paramsSerializer } from './utils';
import { useEnv } from '@/stores/useEnv';

const cacheHandler = new Cache();

export type Method = 'get' | 'delete' | 'post' | 'put' | 'download' | 'patch';
export interface IRequestConfig {
  url: string
  method: Method
  params?: object
  payload?: {
    timeout?: number
    cache?: string | number | boolean
    onUploadProgress?: (params: CancelTokenSource) => void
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

const { CancelToken } = axios;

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
  static willCachedMethods = ['get'];
  static bodyDataMethods = ['post', 'put', 'delete', 'patch'];

  cache: Cache;
  config: IRequestConfig;

  constructor(config = {} as IRequestConfig) {
    this.cache = cacheHandler;
    this.config = config;
  }

  get taskKey() {
    return `${this.config.method}_${this.config.url}_${JSON.stringify(this.config.params)}`;
  }

  get isCachedable() {
    if (!Request.willCachedMethods.includes(this.config.method)) {
      return false;
    }
    if (!this.config.payload || !has(this.config.payload, 'cache')) {
      return false;
    }
    return true;
  }

  get axiosConfig() {
    const envStore = useEnv();
    const CSRF_TOKEN_KEY = envStore.env?.BK_DASHBOARD_CSRF_COOKIE_NAME || 'bk_apigw_dashboard_csrftoken';
    const CSRFToken = Cookie.get(CSRF_TOKEN_KEY);

    if (!CSRFToken) {
      console.warn('Can not find csrftoken in document.cookie');
    }
    else {
      defaultConfig.headers['X-CSRFToken'] = CSRFToken;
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
      Object.assign(config, this.config.payload);
    }
    return config;
  }

  checkCache() {
    return this.isCachedable && this.cache.has(this.taskKey);
  }

  setCache(data: CacheValue) {
    if (this.isCachedable) {
      this.cache.set(this.taskKey, data, this.config.payload?.cache as CacheExpire);
    }
  }

  deleteCache() {
    this.cache.delete(this.taskKey);
  }

  run<T = unknown>(): Promise<T> {
    if (this.checkCache()) {
      const cached = this.cache.get(this.taskKey);
      if (cached) {
        return cached as Promise<T>;
      }
    }

    const source = CancelToken.source();
    setCancelTokenSource(source);

    const requestHandler: Promise<T> = axios({
      ...this.axiosConfig,
      cancelToken: source.token,
    }).then((data) => {
      this.setCache(requestHandler);
      return data?.data as T;
    });
    this.setCache(requestHandler);
    return requestHandler;
  }
}
