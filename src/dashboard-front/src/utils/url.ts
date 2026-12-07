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
import isArray from 'lodash-es/isArray';
import isDate from 'lodash-es/isDate';
import isObject from 'lodash-es/isObject';

export const parseURL = (url: string) => {
  const a = document.createElement('a');
  a.href = url;

  return {
    source: url,
    protocol: a.protocol.replace(':', ''),
    host: a.hostname,
    pathname: a.pathname.replace(/\/?$/, '/'),
    port: a.port,
    search: a.search.replace(/^\?/, ''),
    hash: a.hash.replace('#', ''),
    origin: a.origin,
  };
};

export const buildURLParams = (params: unknown) => {
  function forEach(obj: unknown, fn: (value: unknown, key: string | number, target: unknown) => void) {
    // 空值直接忽略
    if (obj === null || typeof obj === 'undefined') {
      return;
    }

    // 非对象值包装为数组统一遍历
    const iterable = typeof obj !== 'object' ? [obj] : obj;

    if (isArray(iterable)) {
      for (let i = 0, l = iterable.length; i < l; i++) {
        fn(iterable[i], i, iterable);
      }
    }
    else {
      const record = iterable as Record<string, unknown>;
      Object.keys(record).forEach((key) => {
        if (Object.prototype.hasOwnProperty.call(record, key)) {
          fn(record[key], key, record);
        }
      });
    }
  }
  function encode(val: string) {
    return encodeURIComponent(val)
      .replace(/%40/gi, '@')
      .replace(/%3A/gi, ':')
      .replace(/%24/g, '$')
      .replace(/%2C/gi, ',')
      .replace(/%20/g, '+')
      .replace(/%5B/gi, '[')
      .replace(/%5D/gi, ']');
  }

  if (!params) {
    return '';
  }

  const parts: Array<string> = [];
  forEach(params, (val: unknown, key: string | number) => {
    if (val === null || typeof val === 'undefined') {
      return;
    }

    const encodedKey = isArray(val) ? `${key}[]` : String(key);
    const list = isArray(val) ? val : [val];

    forEach(list, (v: unknown) => {
      let serialized: string;
      if (isDate(v)) {
        serialized = v.toISOString();
      }
      else if (isObject(v)) {
        serialized = JSON.stringify(v);
      }
      else {
        serialized = String(v);
      }
      parts.push(`${encode(encodedKey)}=${encode(serialized)}`);
    });
  });
  return parts.join('&');
};
