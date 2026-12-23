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

const HTTP_STATUS_CODE_REGEX = /^[2-5]\d{2}$/;
const INTEGER_STRING_REGEX = /^-?\d+$/;

/** 校验健康检查 HTTP 状态码是否符合 APISIX schema 要求（200-599 的三位整数） */
export const isValidHealthCheckStatusCode = (value: string | number): boolean => (
  HTTP_STATUS_CODE_REGEX.test(String(value).trim())
);

/**
 * 将状态码列表中的整数字符串统一转为 number 并去重。
 * 保留 1xx 等存量整数而非静默丢弃，交由表单校验给出明确提示。
 */
export const normalizeHealthCheckStatuses = (values?: Array<string | number>): number[] => {
  if (!Array.isArray(values)) {
    return [];
  }
  const seen = new Set<number>();
  const normalized: number[] = [];
  for (const item of values) {
    const trimmed = String(item).trim();
    if (!INTEGER_STRING_REGEX.test(trimmed)) {
      continue;
    }
    const code = Number(trimmed);
    if (!seen.has(code)) {
      seen.add(code);
      normalized.push(code);
    }
  }
  return normalized;
};

/** 校验状态码列表中的每一项均为合法的 200-599 状态码 */
export const areAllHealthCheckStatusCodesValid = (values: unknown): boolean => (
  Array.isArray(values) && values.every(item => isValidHealthCheckStatusCode(item as string | number))
);

/** 判断表单数值字段是否留空（未设置 / null / 空串） */
export const isEmptyNumericValue = (value: unknown): boolean => (
  value === undefined || value === null || value === ''
);

/** 校验数值为非空整数且落在指定区间 [min, max] 内（拒绝布尔值、空白字符与科学计数法） */
export const isValidIntegerInRange = (value: unknown, min: number, max?: number): boolean => {
  if (typeof value === 'number') {
    if (!Number.isInteger(value)) {
      return false;
    }
    return value >= min && (max === undefined || value <= max);
  }
  if (typeof value === 'string') {
    if (!INTEGER_STRING_REGEX.test(value)) {
      return false;
    }
    const num = Number(value);
    return Number.isSafeInteger(num) && num >= min && (max === undefined || num <= max);
  }
  return false;
};

/** 校验可选数值字段：留空时放行，非空时须为指定区间 [min, max] 内的整数 */
export const isValidOptionalIntegerInRange = (value: unknown, min: number, max?: number): boolean => (
  isEmptyNumericValue(value) || isValidIntegerInRange(value, min, max)
);

/** 清理对象中留空的可选数值字段（避免将空串提交给后端），非空整数统一转为 number */
export const sanitizeOptionalNumericField = (target: Record<string, unknown>, key: string): void => {
  const value = target[key];
  if (isEmptyNumericValue(value)) {
    delete target[key];
    return;
  }
  if (isValidIntegerInRange(value, Number.MIN_SAFE_INTEGER)) {
    target[key] = Number(value);
  }
};
