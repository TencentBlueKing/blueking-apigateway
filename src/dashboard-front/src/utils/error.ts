/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) 2026 Tencent. All rights reserved.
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

import { t } from '@/locales';

export interface IApiErrorInfo {
  code?: string | number
  message: string
}

export interface IStructuredApiError {
  code?: string | number
  message?: string
  data?: {
    login_url?: string
    [key: string]: unknown
  }
  details?: unknown
}

const MAX_ERROR_BLOB_BYTES = 1024 * 1024;

/**
 * 判断并提取后端标准结构化错误对象（{ error: { code, message, ... } }）
 * 排除 HTML 字符串、Blob、空值等非结构化响应体
 */
export const getStructuredApiError = (data: unknown): IStructuredApiError | undefined => {
  if (!data || typeof data !== 'object' || Array.isArray(data) || data instanceof Blob) {
    return undefined;
  }
  const nestedError = (data as Record<string, unknown>).error;
  if (!nestedError || typeof nestedError !== 'object' || Array.isArray(nestedError)) {
    return undefined;
  }
  return nestedError as IStructuredApiError;
};

/**
 * 根据 HTTP 状态码与 statusText 生成可读错误文案，兼容代理层返回 HTML 错误页或 HTTP/2 无 statusText 场景
 */
export const formatHttpStatusErrorMessage = (status?: number, statusText?: string): string => {
  switch (status) {
    case 408:
      return t('请求超时（HTTP 408），请稍后重试');
    case 413:
      return t('请求内容过大（HTTP 413），请缩减数据量后重试');
    case 500:
      return t('服务器内部错误（HTTP 500），请稍后重试');
    case 502:
      return t('网关错误（HTTP 502），请稍后重试');
    case 503:
      return t('服务暂不可用（HTTP 503），请稍后重试');
    case 504:
      return t('网关超时（HTTP 504），请稍后重试');
    default: {
      const normalizedText = statusText?.trim();
      if (typeof status === 'number' && status > 0) {
        return normalizedText
          ? t('请求失败（HTTP {status} {statusText}）', {
            status,
            statusText: normalizedText,
          })
          : t('请求失败（HTTP {status}）', { status });
      }
      return normalizedText || t('系统错误');
    }
  }
};

/**
 * 尝试将 Blob 错误响应解析为 JSON 对象；非 JSON（如 HTML 错误页）或超大内容安全返回 null
 */
export const parseBlobJsonError = async (data: unknown): Promise<Record<string, unknown> | null> => {
  if (!(data instanceof Blob) || data.size === 0 || data.size > MAX_ERROR_BLOB_BYTES) {
    return null;
  }
  if (typeof data.text !== 'function') {
    return null;
  }
  try {
    const text = (await data.text()).trim();
    if (!text.startsWith('{')) {
      return null;
    }
    const parsed = JSON.parse(text) as unknown;
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>;
    }
    return null;
  }
  catch {
    return null;
  }
};

/** 从接口或运行时异常对象中安全提取错误码与提示信息 */
export const getApiErrorInfo = (err: unknown): IApiErrorInfo => {
  if (typeof err === 'string') {
    const trimmed = err.trim();
    // 避免将代理层返回的原始 HTML 片段直接展示到界面
    if (!trimmed || trimmed.startsWith('<')) {
      return { message: '' };
    }
    return { message: trimmed };
  }
  if (!err || typeof err !== 'object' || err instanceof Blob) {
    return { message: '' };
  }
  const record = err as Record<string, unknown>;
  const nestedError = getStructuredApiError(record);
  const rawCode = nestedError?.code ?? record.code;
  const nestedMessage = typeof nestedError?.message === 'string' && nestedError.message
    ? nestedError.message
    : undefined;
  const rawMessage = nestedMessage ?? record.message;
  return {
    code: typeof rawCode === 'string' || typeof rawCode === 'number' ? rawCode : undefined,
    message: typeof rawMessage === 'string' ? rawMessage : '',
  };
};

/**
 * 解析请求失败时的错误提示
 * 兼容普通 JSON 错误、RequestError 以及未解包的 Blob 错误体
 */
export async function getRequestErrorMessage(payload: unknown, fallback = ''): Promise<string> {
  if (payload instanceof Blob) {
    const parsed = await parseBlobJsonError(payload);
    return getApiErrorInfo(parsed).message || fallback;
  }
  return getApiErrorInfo(payload).message || fallback;
}
