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
  invalid: boolean
  changed: boolean
}

export interface ISkillInfoRow {
  key: string
  label: string
  cells: ISkillInfoCell[]
  // 实际承载的后端错误字段名，用于判定哪些错误已落到表格行
  errorFields: string[]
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
  errors: ISkillValidationMessage[]
  original: ISkillInfoOriginal | null
  idPrefix: string
  isEditing: boolean
  t: SkillTranslate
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
 * 将预检 package 转为只读表格行，并把同一字段的多条错误全部挂在对应行上。
 * 后端在声明字段校验失败时可能返回 package: null，此时调用方应改为逐条展示 errors。
 */
export const buildSkillInfoRows = ({
  pkg,
  errors,
  original,
  idPrefix,
  isEditing,
  t,
}: IBuildSkillInfoRowsOptions): ISkillInfoRow[] => {
  const errorsByField = new Map<string, ISkillValidationMessage[]>();
  errors.forEach((issue) => {
    if (!issue.field) return;
    const issues = errorsByField.get(issue.field) || [];
    issues.push(issue);
    errorsByField.set(issue.field, issues);
  });

  const makeCell = (text: string, tags: string[] = [], invalid = false, changed = false): ISkillInfoCell => ({
    text,
    tags,
    invalid,
    changed,
  });
  const buildRow = (
    key: string,
    label: string,
    after: string | string[],
    before: string | string[] = '',
    errorField = key,
    required = true,
  ): ISkillInfoRow => {
    const afterText = Array.isArray(after) ? '' : after;
    const afterTags = Array.isArray(after) ? after : [];
    const beforeText = Array.isArray(before) ? '' : before;
    const beforeTags = Array.isArray(before) ? before : [];
    const fieldIssues = errorsByField.get(errorField) || [];
    const hasAfter = key === 'id'
      ? !!pkg.name
      : Array.isArray(after) ? afterTags.length > 0 : !!afterText.trim();
    const missingText = t('包内未解析到{field}', { field: label });
    const invalidText = fieldIssues.length
      ? (hasAfter ? fieldIssues.map(formatSkillIssue).join('；') : missingText)
      : (required && !hasAfter ? missingText : '');
    const changed = isEditing && key !== 'id' && isFieldChanged(key, before, after);
    const afterCell = invalidText
      ? makeCell(invalidText, [], true, changed)
      : makeCell(afterText, afterTags, false, changed);
    const afterCellForEdit = invalidText || changed
      ? afterCell
      : makeCell(t('无变化'));
    return {
      key,
      label,
      cells: isEditing
        ? [makeCell(beforeText, beforeTags), afterCellForEdit]
        : [afterCell],
      errorFields: [errorField],
    };
  };

  return [
    buildRow('id', 'ID', `${idPrefix}${pkg.name || ''}`, original?.skill_id || '', 'name'),
    buildRow('display_name', t('名称'), pkg.display_name || '', original?.display_name || ''),
    buildRow('display_name_en', t('英文名'), pkg.display_name_en || '', original?.display_name_en || '', 'display_name_en', false),
    buildRow('description', t('描述'), pkg.description || '', original?.description || ''),
    buildRow('version', t('发布版本'), pkg.version || '', original?.version || ''),
    buildRow('tags', t('标签'), pkg.tags || [], original?.tags || []),
  ];
};

/**
 * 待修正数量口径：每个无效表格行算 1 项；未落到任何表格行的错误逐条算 1 项。
 */
export const getSkillPendingCount = (
  rows: ISkillInfoRow[],
  errors: ISkillValidationMessage[],
): number => {
  const mappedFields = new Set(rows.flatMap(row => row.errorFields));
  const invalidRows = rows.filter((row) => {
    const afterCell = row.cells[row.cells.length - 1];
    return afterCell?.invalid;
  }).length;
  const unmatchedErrors = errors.filter(issue => !issue.field || !mappedFields.has(issue.field));
  return invalidRows + unmatchedErrors.length;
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
