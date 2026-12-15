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

/**
 * 流水日志检索条件序列化
 * 后端同一接口支持 include / exclude 同名参数重复出现，表格、图表与导出必须共用这一份序列化结果，
 * 避免只取到第一条条件；字段值统一做 URL 编码，防止 `&`、`=`、空格等字符截断检索条件。
 * @param includeQuery 包含条件列表，元素形如 `request_id:xxx`
 * @param excludeQuery 排除条件列表，元素形如 `status:500`
 * @returns 查询串，例如 `include=request_id%3Axxx&exclude=status%3A500`；无有效条件时返回空字符串
 */
export const serializeLogFilterQuery = (
  includeQuery: readonly string[] = [],
  excludeQuery: readonly string[] = [],
): string => {
  const parts: string[] = [];

  const append = (key: 'include' | 'exclude', conditions: readonly string[]) => {
    conditions.forEach((condition) => {
      if (!condition) return;
      parts.push(`${key}=${encodeURIComponent(condition)}`);
    });
  };

  append('include', includeQuery);
  append('exclude', excludeQuery);

  return parts.join('&');
};
