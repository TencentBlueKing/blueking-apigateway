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

export interface IApiErrorInfo {
  code?: string | number
  message: string
}

/** 从接口或运行时异常对象中安全提取错误码与提示信息 */
export const getApiErrorInfo = (err: unknown): IApiErrorInfo => {
  if (!err || typeof err !== 'object') {
    return { message: typeof err === 'string' ? err : '' };
  }
  const record = err as Record<string, unknown>;
  const nestedError = record.error && typeof record.error === 'object'
    ? (record.error as Record<string, unknown>)
    : undefined;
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
 * responseType 为 blob 的接口失败时，响应体是 Blob 包着的 JSON，需要先解析
 */
export async function getRequestErrorMessage(payload: unknown, fallback = ''): Promise<string> {
  if (payload instanceof Blob) {
    try {
      const body = JSON.parse(await payload.text()) as unknown;
      return getApiErrorInfo(body).message || fallback;
    }
    catch {
      return fallback;
    }
  }
  return getApiErrorInfo(payload).message || fallback;
}
