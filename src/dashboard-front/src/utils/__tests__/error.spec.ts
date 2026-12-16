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

import { describe, expect, it } from 'vitest';
import {
  formatHttpStatusErrorMessage,
  getApiErrorInfo,
  getRequestErrorMessage,
  getStructuredApiError,
  parseBlobJsonError,
} from '@/utils/error';

describe('utils/error', () => {
  describe('getApiErrorInfo', () => {
    it('优先提取嵌套 error.code 与 error.message，空消息时回退顶层 message', () => {
      expect(getApiErrorInfo({
        error: {
          code: 'CONFLICT',
          message: '版本冲突',
        },
        code: 409,
        message: '顶层消息',
      })).toEqual({
        code: 'CONFLICT',
        message: '版本冲突',
      });

      expect(getApiErrorInfo({
        error: {
          code: 'BAD_REQUEST',
          message: '',
        },
        message: '顶层消息',
      })).toEqual({
        code: 'BAD_REQUEST',
        message: '顶层消息',
      });

      expect(getApiErrorInfo('纯文本错误')).toEqual({ message: '纯文本错误' });
      expect(getApiErrorInfo('<html>504 Gateway Time-out</html>')).toEqual({ message: '' });
      expect(getApiErrorInfo(new Blob(['{}']))).toEqual({ message: '' });
      expect(getApiErrorInfo(null)).toEqual({ message: '' });
    });
  });

  describe('getStructuredApiError', () => {
    it('仅提取标准结构化 error 对象，排除 HTML 字符串、Blob 与非对象值', () => {
      expect(getStructuredApiError({
        error: {
          code: 'INVALID_ARGUMENT',
          message: '参数错误',
        },
      })).toEqual({
        code: 'INVALID_ARGUMENT',
        message: '参数错误',
      });
      expect(getStructuredApiError('<html>502</html>')).toBeUndefined();
      expect(getStructuredApiError(new Blob(['{}']))).toBeUndefined();
      expect(getStructuredApiError({ error: 'plain' })).toBeUndefined();
      expect(getStructuredApiError(null)).toBeUndefined();
    });
  });

  describe('formatHttpStatusErrorMessage', () => {
    it('按常见代理与服务端状态码返回友好文案，兼容 HTTP/2 空 statusText', () => {
      expect(formatHttpStatusErrorMessage(408, '')).toBe('请求超时（HTTP 408），请稍后重试');
      expect(formatHttpStatusErrorMessage(413, '')).toBe('请求内容过大（HTTP 413），请缩减数据量后重试');
      expect(formatHttpStatusErrorMessage(500, '')).toBe('服务器内部错误（HTTP 500），请稍后重试');
      expect(formatHttpStatusErrorMessage(502, '')).toBe('网关错误（HTTP 502），请稍后重试');
      expect(formatHttpStatusErrorMessage(503, '')).toBe('服务暂不可用（HTTP 503），请稍后重试');
      expect(formatHttpStatusErrorMessage(504, '')).toBe('网关超时（HTTP 504），请稍后重试');
      expect(formatHttpStatusErrorMessage(429, 'Too Many Requests')).toBe('请求失败（HTTP 429 Too Many Requests）');
      expect(formatHttpStatusErrorMessage(429, '')).toBe('请求失败（HTTP 429）');
      expect(formatHttpStatusErrorMessage(undefined, '')).toBe('系统错误');
    });
  });

  describe('parseBlobJsonError', () => {
    it('安全解析 JSON Blob，遇到 HTML、空 Blob 或非 JSON 返回 null', async () => {
      const jsonBlob = new Blob([JSON.stringify({ error: { message: 'boom' } })], { type: 'application/json' });
      expect(await parseBlobJsonError(jsonBlob)).toEqual({ error: { message: 'boom' } });
      expect(await parseBlobJsonError(new Blob(['<html>504</html>'], { type: 'text/html' }))).toBeNull();
      expect(await parseBlobJsonError(new Blob([]))).toBeNull();
      expect(await parseBlobJsonError('not-a-blob')).toBeNull();
    });
  });

  describe('getRequestErrorMessage', () => {
    it('优先返回后端 error.message', async () => {
      expect(await getRequestErrorMessage({
        error: {
          code: 'BAD_REQUEST',
          message: '请求失败',
        },
        message: '顶层消息',
      }, '兜底')).toBe('请求失败');
    });

    it('没有 error 包裹时兼容顶层 message', async () => {
      expect(await getRequestErrorMessage({ message: '顶层消息' }, '兜底')).toBe('顶层消息');
    });

    it('解析 Blob 包裹的 JSON 错误体（responseType=blob 的下载接口）', async () => {
      const payload = new Blob([JSON.stringify({ error: { message: '打包中，请稍后重试' } })], {
        type: 'application/json',
      });
      expect(await getRequestErrorMessage(payload, '兜底')).toBe('打包中，请稍后重试');
    });

    it('Blob 内容不是 JSON 或结构缺失时返回兜底文案', async () => {
      expect(await getRequestErrorMessage(new Blob(['not-json']), '兜底')).toBe('兜底');
      expect(await getRequestErrorMessage(new Blob([JSON.stringify({ error: {} })]), '兜底')).toBe('兜底');
    });

    it('空值或未知结构返回兜底文案', async () => {
      expect(await getRequestErrorMessage(undefined, '兜底')).toBe('兜底');
      expect(await getRequestErrorMessage(null)).toBe('');
      expect(await getRequestErrorMessage({ error: { message: '网络异常' } })).toBe('网络异常');
    });
  });
});
