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

const { toString } = Object.prototype;

/**
 * 判断值是否为数组
 * @param val 待判断的值
 */
function isArray(val: unknown): val is unknown[] {
  return toString.call(val) === '[object Array]';
}

/**
 * 判断值是否为非 null 对象
 * @param val 待判断的值
 */
function isObject(val: unknown): val is Record<string, unknown> {
  return val !== null && typeof val === 'object';
}

/**
 * 判断值是否为 Date 实例
 * @param val 待判断的值
 */
function isDate(val: unknown): val is Date {
  return toString.call(val) === '[object Date]';
}

/**
 * 遍历数组或对象并逐项执行回调
 * @param obj 待遍历的对象或数组
 * @param fn 遍历回调函数
 */
function forEach(obj: unknown, fn: (value: unknown, key: string | number, target: unknown) => void) {
  // 空值直接忽略
  if (obj === null || typeof obj === 'undefined') {
    return;
  }

  // 非对象值包装为单元素数组统一遍历
  const iterable = typeof obj !== 'object' ? [obj] : obj;

  if (isArray(iterable)) {
    for (let i = 0, l = iterable.length; i < l; i++) {
      fn.call(null, iterable[i], i, iterable);
    }
  }
  else {
    const record = iterable as Record<string, unknown>;
    for (const key in record) {
      if (Object.prototype.hasOwnProperty.call(record, key)) {
        fn.call(null, record[key], key, record);
      }
    }
  }
}

/**
 * 在请求地址后追加额外的查询串，查询串为空时原样返回地址
 * 用于 params 无法表达的场景，如流水日志检索条件里重复出现的 include / exclude 参数
 * @param url 请求地址
 * @param queryStr 额外的查询串，例如 `&include=a:1&exclude=b:2`
 */
export const withExtraQuery = (url: string, queryStr?: string) => (queryStr ? `${url}?${queryStr}` : url);

function encode(val: string) {
  return encodeURIComponent(val)
    .replace(/%40/gi, '@')
    .replace(/%3A/gi, ':')
    .replace(/%24/g, '$')
    .replace(/%2C/gi, ',')
    .replace(/%20/g, '+');
}
export const paramsSerializer = (params: unknown) => {
  const parts: string[] = [];

  forEach(params, function serialize(val: unknown, key: string | number) {
    if (val === null || typeof val === 'undefined') {
      return;
    }

    const encodedKey = isArray(val) ? `${key}[]` : String(key);
    const list = isArray(val) ? val : [val];

    forEach(list, function parseValue(v: unknown) {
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
