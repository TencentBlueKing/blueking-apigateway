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

import type { ISkillCheckPackage, ISkillValidationMessage } from '@/services/types/gateway/skill';

type SkillTranslate = (key: string, params?: Record<string, string>) => string;

export interface ISkillInfoCell {
  text: string
  tags: string[]
  changed: boolean
}

export interface ISkillInfoRow {
  key: string
  label: string
  cells: ISkillInfoCell[]
}

export interface ISkillInfoOriginal {
  skill_id: string
  name: string
  display_name: string
  display_name_en: string
  description: string
  tags: string[]
  version: string
}

interface IBuildSkillInfoRowsOptions {
  pkg: ISkillCheckPackage
  original: ISkillInfoOriginal | null
  idPrefix: string
  isEditing: boolean
  t: SkillTranslate
}

export interface IDrawerSnapshot {
  fileName: string
}

export interface IStatusTag {
  theme: 'success' | 'warning' | 'danger'
  text: string
}

export const formatSkillIssue = (issue: ISkillValidationMessage): string => {
  const location = [issue.file, issue.field].filter(Boolean).join(' ');
  return location ? `${location}: ${issue.message}` : issue.message;
};

const normalizeText = (value?: string | null) => (value ?? '').trim();

const normalizeTags = (tags?: string[] | null) => [...(tags || [])]
  .map(tag => tag.trim().toLowerCase())
  .filter(Boolean)
  .sort();

const isFieldChanged = (key: string, before: string | string[], after: string | string[]) => {
  if (key === 'tags') {
    return normalizeTags(before as string[]).join('\n') !== normalizeTags(after as string[]).join('\n');
  }
  return normalizeText(before as string) !== normalizeText(after as string);
};

/**
 * 将预检 package 转为只读表格行。
 */
export const buildSkillInfoRows = ({
  pkg,
  original,
  idPrefix,
  isEditing,
  t,
}: IBuildSkillInfoRowsOptions): ISkillInfoRow[] => {
  const makeCell = (text: string, tags: string[] = [], changed = false): ISkillInfoCell => ({
    text,
    tags,
    changed,
  });
  const buildRow = (
    key: string,
    label: string,
    after: string | string[],
    before: string | string[] = '',
  ): ISkillInfoRow => {
    const afterText = Array.isArray(after) ? '' : after;
    const afterTags = Array.isArray(after) ? after : [];
    const beforeText = Array.isArray(before) ? '' : before;
    const beforeTags = Array.isArray(before) ? before : [];
    const changed = isEditing && key !== 'id' && isFieldChanged(key, before, after);
    const afterCell = makeCell(afterText, afterTags, changed);
    const afterCellForEdit = changed
      ? afterCell
      : makeCell(t('无变化'));
    return {
      key,
      label,
      cells: isEditing
        ? [makeCell(beforeText, beforeTags), afterCellForEdit]
        : [afterCell],
    };
  };

  return [
    buildRow('id', 'ID', `${idPrefix}${pkg.name || ''}`, original?.skill_id || ''),
    buildRow('display_name', t('名称'), pkg.display_name || '', original?.display_name || ''),
    buildRow('display_name_en', t('英文名'), pkg.display_name_en || '', original?.display_name_en || ''),
    buildRow('description', t('描述'), pkg.description || '', original?.description || ''),
    buildRow('version', t('发布版本'), pkg.version || '', original?.version || ''),
    buildRow('tags', t('标签'), pkg.tags || [], original?.tags || []),
  ];
};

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
