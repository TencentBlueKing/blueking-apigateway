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

import { showLoginModal } from '@blueking/login-modal';

import { getHttpEnv } from '../lib/env-provider';
import RequestError, { type IHttpErrorResponseBody } from '../lib/request-error';

import { t } from '@/locales';

// 首次登录不弹小窗
let hasLoggedIn = false;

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
    (response: AxiosResponse) => {
      if (['application/octet-stream', 'application/zip'].includes(response.headers['content-type'] as string)) {
        downloadFile(response);
        return response.data;
      }
      if (response.data?.data !== undefined || response.status < 400) {
        // 以下接口不鉴权，即使请求成功也不判定为已登录状态
        if (!['/version-log/', '/ping/', '/healthz/'].includes(response.config?.url || '')) {
          hasLoggedIn = true;
        }
        return response.data;
      }
      // 后端逻辑处理报错
      const { code, message = '系统错误' } = response.data ?? {};
      throw new RequestError(code, message, response);
    },
    (
      error: AxiosError<IHttpErrorResponseBody> & { __CANCEL__?: boolean },
    ) => {
      // 请求取消
      if (error.__CANCEL__) {
        return Promise.reject(new RequestError('CANCEL', '请求已取消'));
      }
      // 请求超时（无 HTTP 响应体，保留 ECONNABORTED 供二层统一提示）
      if (error.code === 'ECONNABORTED') {
        return Promise.reject(new RequestError('ECONNABORTED', t('请求超时'), error.response));
      }
      // 处理 http 错误响应逻辑
      if (error.response) {
        // 登录状态失效
        if (error.response.data?.error?.code === 'UNAUTHENTICATED') {
          return Promise.reject(new RequestError(401, '登录状态失效', error.response));
        }
        // 默认使用 http 错误描述，如果有自定义错误描述优先使用
        let errorMessage = error.response.statusText;
        if (error.response.data?.error?.code) {
          errorMessage = error.response.data.error.message;
        }
        return Promise.reject(new RequestError(error.response.status || -1, errorMessage, error.response));
      }
      return Promise.reject(new RequestError(-1, `${window.BK_DASHBOARD_URL} 无法访问`));
    },
  );

  // 统一错误处理逻辑
  interceptors.use(undefined, (error: RequestError) => {
    const errorObj = error.response?.data?.error;
    switch (error.code) {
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
        Message({
          theme: 'error',
          message: t('请求超时'),
        });
        break;
      default:
        if (!error.response?.config?.payload?.catchError) {
          if (errorObj) {
            Message({
              theme: 'error',
              actions: [
                {
                  id: 'assistant',
                  disabled: true,
                },
              ],
              message: {
                code: errorObj.code,
                overview: errorMessageMap[errorObj.code as keyof typeof errorMessageMap]?.overview || t('系统错误'),
                suggestion: errorObj.message
                  ? JSON.stringify(errorObj.message)
                  : errorMessageMap[errorObj.code as keyof typeof errorMessageMap]?.suggestion || '',
                type: 'json',
                details: errorObj,
                assistant: '',
              },
            });
          }
          else {
            Message({
              theme: 'error',
              message: error.message || t('系统错误'),
            });
          }
        }
    }
    return Promise.reject(error.response?.data ?? error);
  });
};
