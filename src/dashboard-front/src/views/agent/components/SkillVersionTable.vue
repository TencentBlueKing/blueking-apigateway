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

<template>
  <div class="skill-version-table">
    <div class="version-title">
      {{ t('版本历史') }}
    </div>
    <div class="version-desc">
      {{ canRollback ? t('查看该 Skill 的所有版本，支持切换到历史版本。') : t('查看该 Skill 的所有版本。') }}
    </div>
    <AgTable
      :columns="columns"
      :table-data="versions"
      :loading="loading"
      :immediate="false"
      :show-pagination="false"
      :resizable="false"
      :row-class-name="getRowClass"
      table-row-key="version"
      height="auto"
      max-height="none"
    />
  </div>
</template>

<script setup lang="tsx">
import type { TableRowData } from '@blueking/tdesign-ui';
import type { ISkillVersion } from '@/types/skill';
import type { ITableColumn } from '@/components/base/ag-table/types';
import { copy } from '@/utils/copy';
import { useFeatureFlag } from '@/stores';
import AgTable from '@/components/base/ag-table/Index.vue';

interface IProps {
  versions?: ISkillVersion[]
  loading?: boolean
  canRollback?: boolean
  selectedVersion?: string
}

interface IEmits {
  rollback: [version: ISkillVersion]
  view: [version: ISkillVersion]
  download: [version: ISkillVersion]
}

const {
  versions = [],
  loading = false,
  canRollback = false,
  selectedVersion = '',
} = defineProps<IProps>();

const emit = defineEmits<IEmits>();

const { t } = useI18n();
const featureFlagStore = useFeatureFlag();

const currentVersion = computed(() => versions.find(item => item.is_current)?.version || '');

const compareVersion = (left: string, right: string) => {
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

const isNewer = (row: ISkillVersion) => compareVersion(row.version, currentVersion.value) > 0;

const getRowClass = ({ row }: { row: TableRowData }) => ((row as ISkillVersion).is_current ? 'is-current-row' : '');

const renderChangelog = (row: ISkillVersion) => row.changelog?.content || '--';

// 多租户下展示成员显示名，未开启展示名渲染时回退到用户名
const renderPublisher = (row: ISkillVersion) => (
  featureFlagStore.isEnableDisplayName && Boolean(row.published_by)
    ? <span><bk-user-display-name user-id={row.published_by} /></span>
    : <span>{row.published_by || '--'}</span>
);

const renderVersion = (row: ISkillVersion) => {
  const isViewing = selectedVersion === row.version;
  return (
    <div class="version-cell">
      <span class={row.is_current ? 'version-dot current' : 'version-dot'} />
      <span
        class="version-text"
        title={t('查看内容')}
        onClick={() => emit('view', row)}
      >
        {`v${row.version}`}
      </span>
      {row.is_current ? <bk-tag theme="success" class="h-18px">{t('当前版本')}</bk-tag> : null}
      {isViewing ? <bk-tag theme="info" class="h-18px">{t('正在查看')}</bk-tag> : null}
      <ag-icon
        name="copy"
        size="14"
        class="copy-btn"
        onClick={() => copy(`v${row.version}`)}
      />
    </div>
  );
};

const renderActions = (row: ISkillVersion) => (
  <div class="action-cell">
    {canRollback && !row.is_current
      ? (
        <bk-button
          text
          theme="primary"
          class="text-12px!"
          onClick={() => emit('rollback', row)}
        >
          {isNewer(row) ? t('切换到此版本') : t('回滚到此版本')}
        </bk-button>
      )
      : null}
    <bk-button
      text
      theme="primary"
      class="text-12px!"
      onClick={() => emit('download', row)}
    >
      {t('下载')}
    </bk-button>
  </div>
);

const columns = computed<ITableColumn<ISkillVersion>[]>(() => [
  {
    colKey: 'version',
    title: t('版本'),
    minWidth: 150,
    cell: (_: unknown, { row }: { row: TableRowData }) => renderVersion(row as ISkillVersion),
  },
  {
    colKey: 'changelog',
    title: t('更新内容'),
    minWidth: 200,
    ellipsis: true,
    cell: (_: unknown, { row }: { row: TableRowData }) => renderChangelog(row as ISkillVersion),
  },
  {
    colKey: 'published_by',
    title: t('发布者'),
    width: 110,
    cell: (_: unknown, { row }: { row: TableRowData }) => renderPublisher(row as ISkillVersion),
  },
  {
    colKey: 'published_time',
    title: t('发布时间'),
    width: 220,
  },
  {
    colKey: 'actions',
    title: t('操作'),
    // 可切换版本时同时展示「回滚/切换」与「下载」两个按钮，列宽需要更宽
    width: canRollback ? 150 : 100,
    fixed: 'right' as const,
    cell: (_: unknown, { row }: { row: TableRowData }) => renderActions(row as ISkillVersion),
  },
]);
</script>

<style lang="scss" scoped>
@use '@/styles/skill-detail' as *;

.skill-version-table {
  padding: 24px;

  .version-title {
    font-size: 14px;
    font-weight: 700;
    line-height: 22px;
    color: $color-text-primary;
  }

  .version-desc {
    margin: 4px 0 16px;
    font-size: 12px;
    line-height: 20px;
    color: $color-text-regular;
  }

  :deep(.version-cell) {
    display: flex;
    gap: 8px;
    align-items: center;
  }

  :deep(.version-dot) {
    flex-shrink: 0;
    width: 6px;
    height: 6px;
    background: #c4c6cc;
    border-radius: 50%;

    &.current {
      background: #2caf5e;
    }
  }

  :deep(.version-text) {
    font-weight: 700;
    color: $color-text-primary;
    cursor: pointer;

    &:hover {
      color: $color-primary;
      text-decoration: underline;
    }
  }

  :deep(.copy-btn) {
    display: inline-flex;
    align-items: center;
    font-size: 12px;
    line-height: 20px;
    color: $color-primary;

    &:hover {
      color: $color-primary-hover;
      cursor: pointer;
    }
  }

  :deep(.action-cell) {
    display: flex;
    gap: 16px;
    align-items: center;
  }

  :deep(.is-current-row) td {
    background: $color-bg-block;
  }
}
</style>
