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

import type { AxiosError, AxiosInterceptorManager, AxiosResponse } from 'axios';
import { Message } from 'bkui-vue';

import { downloadFile } from '@/utils/download';
import {
  formatHttpStatusErrorMessage,
  getApiErrorInfo,
  getStructuredApiError,
  parseBlobJsonError,
} from '@/utils/error';

import { showLoginModal } from '@blueking/login-modal';

import { getHttpEnv } from '../lib/env-provider';
import RequestError, {
  type HttpErrorRequestConfig,
  type IHttpErrorResponseBody,
} from '../lib/request-error';

import { t } from '@/locales';

// 首次登录不弹小窗
let hasLoggedIn = false;

/**
 * 当前 HTTP 会话是否已通过任一鉴权接口确认登录态（只读）：
 * 与 401 拦截器的整页跳转 / 登录小窗分支保持单一事实来源
 */
export const hasHttpSessionLoggedIn = () => hasLoggedIn;

// 错误代码映射
const errorMessageMap = {
  INVALID_ARGUMENT: {
    overview: t('参数错误。'),
    suggestion: t('请检查提交的内容是否正确。'),
  },
  NO_PERMISSION: {
    overview: t('没有权限。'),
    suggestion: t('您没有执行该操作的权限。'),
  },
};

/**
 * 规范化并校验 401 登录跳转地址，避免 c_url 参数注入或非 HTTP(S) 协议跳转
 */
export const buildLoginRedirectUrl = (
  loginUrl: string,
  callbackUrl: string,
  baseOrigin: string = window.location.origin,
): string | null => {
  if (typeof loginUrl !== 'string') {
    return null;
  }

  const trimmedLoginUrl = loginUrl.trim();
  if (!trimmedLoginUrl) {
    return null;
  }

  let parsedLoginUrl: URL;
  try {
    parsedLoginUrl = new URL(trimmedLoginUrl, baseOrigin);
  }
  catch {
    return null;
  }

  if (parsedLoginUrl.protocol !== 'http:' && parsedLoginUrl.protocol !== 'https:') {
    return null;
  }

  // 仅保留 origin 与规范化后的 pathname，剥离原地址上的凭据、查询参数与锚点
  const targetUrl = new URL(
    `${parsedLoginUrl.origin}${parsedLoginUrl.pathname.replace(/\/?$/, '/')}`,
  );
  targetUrl.searchParams.set('is_from_logout', '1');
  targetUrl.searchParams.set('c_url', callbackUrl);
  return targetUrl.toString();
};

const redirectLogin = (loginUrl: string) => {
  if (hasLoggedIn) {
    const baseFeUrl = (getHttpEnv().BK_DASHBOARD_FE_URL || window.location.origin).replace(/\/+$/, '');
    const loginSuccessURL = `${baseFeUrl}/login-success.html`;
    const targetLoginUrl = buildLoginRedirectUrl(loginUrl, loginSuccessURL);
    if (!targetLoginUrl) {
      return;
    }
    showLoginModal({
      loginUrl: targetLoginUrl,
    });
  }
  else {
    const targetLoginUrl = buildLoginRedirectUrl(loginUrl, window.location.href);
    if (!targetLoginUrl) {
      return;
    }
    window.location.href = targetLoginUrl;
  }
};

export default (interceptors: AxiosInterceptorManager<AxiosResponse>) => {
  interceptors.use(
    async (response: AxiosResponse) => {
      const contentType = String(response.headers?.['content-type'] ?? '')
        .split(';')[0]
        .trim()
        .toLowerCase();
      if (['application/octet-stream', 'application/zip'].includes(contentType)) {
        downloadFile(response);
        return response.data;
      }
      // 二进制导出/下载接口未返回预期的下载流（如代理返回 HTML、text/plain、空 content-type 或 JSON 错误页），
      // 若直接按 status < 400 放行会导致未下载文件却误报成功，统一按失败处理
      if (response.config?.responseType === 'blob') {
        const parsedBlobData = await parseBlobJsonError(response.data);
        const errorMessage = getApiErrorInfo(parsedBlobData).message || t('返回内容格式异常，请稍后重试');
        throw new RequestError(
          response.status || -1,
          errorMessage,
          response,
          response.config as HttpErrorRequestConfig,
        );
      }
      if (response.data?.data !== undefined || response.status < 400) {
        // 以下接口不鉴权，即使请求成功也不判定为已登录状态
        if (!['/version-log/', '/ping/', '/healthz/'].includes(response.config?.url || '')) {
          hasLoggedIn = true;
        }
        return response.data;
      }
      // 后端逻辑处理报错
      const { code, message = t('系统错误') } = response.data ?? {};
      throw new RequestError(code, message, response, response.config as HttpErrorRequestConfig);
    },
    async (
      error: AxiosError<IHttpErrorResponseBody> & { __CANCEL__?: boolean },
    ) => {
      const requestConfig = error.config as HttpErrorRequestConfig | undefined;
      // 请求取消
      if (error.__CANCEL__ || error.code === 'ERR_CANCELED') {
        return Promise.reject(new RequestError('CANCEL', '请求已取消', undefined, requestConfig));
      }
      // 请求超时（无 HTTP 响应体，保留 ECONNABORTED 供二层统一提示）
      if (error.code === 'ECONNABORTED') {
        return Promise.reject(new RequestError('ECONNABORTED', t('请求超时'), error.response, requestConfig));
      }
      // 处理 http 错误响应逻辑
      if (error.response) {
        let responseData: unknown = error.response.data;
        // responseType 为 blob 时，后端 JSON 错误体会被包裹在 Blob 中，先尝试解包
        if (responseData instanceof Blob) {
          const parsedBlobData = await parseBlobJsonError(responseData);
          if (parsedBlobData) {
            responseData = parsedBlobData;
            error.response.data = parsedBlobData as IHttpErrorResponseBody;
          }
        }
        const errorObj = getStructuredApiError(responseData);
        // 登录状态失效
        if (errorObj?.code === 'UNAUTHENTICATED') {
          return Promise.reject(new RequestError(401, '登录状态失效', error.response, requestConfig));
        }
        // 优先使用后端结构化错误描述（兼容标准 { error: { code, message } } 与扁平 { code, message } 两种 JSON 形状）；
        // 无结构化错误体（如代理层返回 HTML 错误页）时回退为带状态码的提示
        const flatErrorMessage = !errorObj && responseData && typeof responseData === 'object'
          ? getApiErrorInfo(responseData).message
          : '';
        const errorMessage = (typeof errorObj?.message === 'string' && errorObj.message)
          || flatErrorMessage
          || formatHttpStatusErrorMessage(error.response.status, error.response.statusText);
        return Promise.reject(new RequestError(
          error.response.status || -1,
          errorMessage,
          error.response,
          requestConfig,
        ));
      }
      return Promise.reject(new RequestError(-1, `${window.BK_DASHBOARD_URL} 无法访问`, undefined, requestConfig));
    },
  );

  // 统一错误处理逻辑
  interceptors.use(undefined, (error: RequestError) => {
    const responseData = error?.response?.data;
    const errorObj = getStructuredApiError(responseData);
    const catchError = Boolean(error?.response?.config?.payload?.catchError ?? error?.config?.payload?.catchError);

    switch (error?.code) {
      // 未登陆
      case 401:
        if (errorObj?.data?.login_url) {
          redirectLogin(errorObj.data.login_url);
        }
        break;
      case 'CANCEL':
        return Promise.reject(error);
      // 网络超时
      case 'ECONNABORTED':
        if (!catchError) {
          Message({
            theme: 'error',
            message: t('请求超时'),
          });
        }
        break;
      default:
        if (!catchError) {
          if (errorObj) {
            const errorCode = errorObj.code !== undefined ? String(errorObj.code) : String(error.code);
            const mappedError = errorMessageMap[errorCode as keyof typeof errorMessageMap];
            Message({
              theme: 'error',
              actions: [
                {
                  id: 'assistant',
                  disabled: true,
                },
              ],
              message: {
                code: errorCode,
                overview: mappedError?.overview || t('系统错误'),
                suggestion: errorObj.message
                  ? JSON.stringify(errorObj.message)
                  : mappedError?.suggestion || '',
                type: 'json',
                details: errorObj,
                assistant: '',
              },
            });
          }
          else {
            Message({
              theme: 'error',
              message: error?.message || t('系统错误'),
            });
          }
        }
    }
    return Promise.reject(errorObj ? responseData : error);
  });
};
