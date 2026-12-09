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
 * Skill 模块公共纯校验与版本比较工具（供网关侧管理与市场详情共同复用）
 */

// 名称与英文名长度上限刻意保持独立常量，不要合并共用
export const SKILL_NAME_MAX_LENGTH = 64;
export const SKILL_DISPLAY_NAME_MAX_LENGTH = 64;
export const SKILL_DESCRIPTION_MAX_LENGTH = 1024;
export const SKILL_TAG_MAX_LENGTH = 64;
// 与后端 SKILL_TAGS_MAX_COUNT 保持一致
export const SKILL_TAGS_MAX_COUNT = 10;

// 严格三段语义化数字版本（不带 v 前缀、无前导零、无预发布/构建后缀）
export const SKILL_VERSION_PATTERN = /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/;

/**
 * 按 Unicode 码点统计字符数（避免代理对/emoji 按 UTF-16 length 翻倍计数）
 */
export const countUnicodeChars = (value: string): number => [...value].length;

/**
 * 校验 Skill 版本号是否符合严格 major.minor.patch 格式
 */
export const isValidSkillVersion = (version?: string): boolean =>
  SKILL_VERSION_PATTERN.test(version?.trim() || '');

/**
 * 按 major.minor.patch 三段数值比较两个 Skill 版本号
 */
export const compareSkillVersion = (left: string, right: string): number => {
  const prev = left.split('.').map(Number);
  const next = right.split('.').map(Number);
  for (let index = 0; index < 3; index += 1) {
    const diff = (prev[index] || 0) - (next[index] || 0);
    if (diff) {
      return diff;
    }
  }
  return 0;
};

/**
 * 校验 Skill 标签数组：1-10 个标签、每项 trim 后 1-64 字符、按 trim + lowercase 去重
 */
export const isValidSkillTags = (tags?: string[]): boolean => {
  if (!tags?.length || tags.length > SKILL_TAGS_MAX_COUNT) {
    return false;
  }
  const normalized = tags.map(tag => tag.trim().toLowerCase());
  const lengthsValid = tags.every((tag) => {
    const length = countUnicodeChars(tag.trim());
    return length >= 1 && length <= SKILL_TAG_MAX_LENGTH;
  });
  return lengthsValid && new Set(normalized).size === normalized.length;
};
