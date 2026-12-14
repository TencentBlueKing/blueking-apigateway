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
  SKILL_DESCRIPTION_MAX_LENGTH,
  SKILL_DISPLAY_NAME_MAX_LENGTH,
  SKILL_NAME_MAX_LENGTH,
  SKILL_TAGS_MAX_COUNT,
  SKILL_TAG_MAX_LENGTH,
  compareSkillVersion,
  countUnicodeChars,
  isValidSkillTags,
  isValidSkillVersion,
} from '@/utils/skill';

describe('utils/skill 业务契约', () => {
  it('表单长度与标签上限常量符合 Skill 规范定义', () => {
    expect(SKILL_NAME_MAX_LENGTH).toBe(64);
    expect(SKILL_DISPLAY_NAME_MAX_LENGTH).toBe(64);
    expect(SKILL_DESCRIPTION_MAX_LENGTH).toBe(1024);
    expect(SKILL_TAG_MAX_LENGTH).toBe(64);
    expect(SKILL_TAGS_MAX_COUNT).toBe(10);
  });

  it('版本号严格匹配 major.minor.patch，拒绝 v 前缀、前导零与预发布/构建后缀', () => {
    expect(isValidSkillVersion('0.0.1')).toBe(true);
    expect(isValidSkillVersion('1.2.3')).toBe(true);
    expect(isValidSkillVersion(' 10.20.30 ')).toBe(true);

    // 区别于 semverValid：下列变体必须全部拒绝
    expect(isValidSkillVersion('v1.2.0')).toBe(false);
    expect(isValidSkillVersion('1.2.0-beta.1')).toBe(false);
    expect(isValidSkillVersion('1.2.0+build')).toBe(false);
    expect(isValidSkillVersion('01.2.0')).toBe(false);
    expect(isValidSkillVersion('1.02.0')).toBe(false);
    expect(isValidSkillVersion('1.2')).toBe(false);
    expect(isValidSkillVersion('')).toBe(false);
    expect(isValidSkillVersion(undefined)).toBe(false);
  });

  it('三段版本号按数值大小比较而非字典序', () => {
    expect(compareSkillVersion('1.10.0', '1.2.0')).toBeGreaterThan(0);
    expect(compareSkillVersion('2.0.0', '1.99.99')).toBeGreaterThan(0);
    expect(compareSkillVersion('1.2.3', '1.2.3')).toBe(0);
    expect(compareSkillVersion('1.2.3', '1.2.4')).toBeLessThan(0);
  });

  it('标签校验覆盖数量、空串、Unicode 码点长度及 trim + lowercase 去重', () => {
    expect(countUnicodeChars('🚀网关')).toBe(3);

    expect(isValidSkillTags(['MCP', 'Gateway'])).toBe(true);
    expect(isValidSkillTags([])).toBe(false);
    expect(isValidSkillTags(['   '])).toBe(false);
    // 超过 10 个拒绝
    expect(isValidSkillTags(Array.from({ length: 11 }, (_, idx) => `tag-${idx}`))).toBe(false);
    // 恰好 10 个且每项 64 码点通过
    expect(isValidSkillTags(Array.from({ length: 10 }, (_, idx) => `t${idx}_${'🚀'.repeat(61)}`))).toBe(true);
    // 超过 64 码点拒绝
    expect(isValidSkillTags(['a'.repeat(65)])).toBe(false);
    // trim + lowercase 重复拒绝
    expect(isValidSkillTags(['Gateway', ' gateway '])).toBe(false);
  });
});
