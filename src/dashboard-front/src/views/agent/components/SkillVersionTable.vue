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
import type { ISkillVersion } from '@/types/skill';
import { copy } from '@/utils/copy';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { compareSkillVersion } from '@/utils/skill';
import { locale, t } from '@/locales';
import AgTable, { type ITableColumn, type TableRowData } from '@/components/base/ag-table';

interface IProps {
  versions?: ISkillVersion[]
  loading?: boolean
  canRollback?: boolean
  // 正在查看的历史版本号，为空表示查看线上版本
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

const featureFlagStore = useFeatureFlag();

const currentVersion = computed(() => versions.find(item => item.is_current)?.version || '');

const isNewer = (row: ISkillVersion) => compareSkillVersion(row.version, currentVersion.value) > 0;

const getRowClass = ({ row }: { row: TableRowData }) => ((row).is_current ? 'is-current-row' : '');

const renderChangelog = (row: ISkillVersion) => row.changelog?.content || '--';

// 多租户下展示成员显示名，未开启展示名渲染时回退到用户名
const renderPublisher = (row: ISkillVersion) => (
  featureFlagStore.isEnableDisplayName && Boolean(row.published_by)
    ? <span><bk-user-display-name user-id={row.published_by} /></span>
    : <span>{row.published_by || '--'}</span>
);

// 版本号点击查看内容需要键盘可达：Enter / 空格与鼠标点击等价
const handleVersionKeydown = (event: KeyboardEvent, row: ISkillVersion) => {
  if (event.key !== 'Enter' && event.key !== ' ') {
    return;
  }
  event.preventDefault();
  emit('view', row);
};

// 「当前版本」标线上版本；`selectedVersion` 命中的历史版本标「正在查看」，
// 便于从内容区切回版本列表后确认当前预览的是哪个版本（查看线上版本时为空，不展示该标签）
const renderVersion = (row: ISkillVersion) => (
  <div class="version-cell">
    <span class={row.is_current ? 'version-dot current' : 'version-dot'} />
    <span
      class="version-text"
      role="button"
      tabindex={0}
      onClick={() => emit('view', row)}
      onKeydown={(event: KeyboardEvent) => handleVersionKeydown(event, row)}
    >
      {`v${row.version}`}
    </span>
    {row.is_current ? <bk-tag theme="success" class="h-18px">{t('当前版本')}</bk-tag> : null}
    {row.version === selectedVersion ? <bk-tag theme="info" class="h-18px">{t('正在查看')}</bk-tag> : null}
    <ag-icon
      name="copy"
      size="14"
      class="copy-btn"
      onClick={() => copy(`v${row.version}`)}
    />
  </div>
);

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
          {isNewer(row) ? t('切换为线上版本') : t('回滚到此版本')}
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
    width: 260,
    cell: (_, { row }) => renderVersion(row),
  },
  {
    colKey: 'changelog',
    title: t('更新内容'),
    minWidth: 400,
    ellipsis: true,
    cell: (_, { row }) => renderChangelog(row),
  },
  {
    colKey: 'published_by',
    title: t('发布者'),
    width: 160,
    cell: (_, { row }) => renderPublisher(row),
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
    width: canRollback ? locale.value.indexOf('en') > -1 ? 260 : 160 : 100,
    fixed: 'right' as const,
    cell: (_, { row }) => renderActions(row),
  },
]);
</script>

<style lang="scss" scoped>
.skill-version-table {
  padding: 24px;

  .version-title {
    font-size: var(--ag-font-size-base);
    font-weight: 700;
    line-height: 22px;
    color: var(--ag-text-primary);
  }

  .version-desc {
    margin: 4px 0 16px;
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
    color: var(--ag-text-secondary);
  }

  :deep(.version-cell) {
    display: flex;
    gap: 8px;
    align-items: center;

    .copy-btn {
      opacity: 0%;
      transition: opacity var(--ag-transition-fast);
    }
  }

  :deep(.t-table tbody tr:hover .copy-btn) {
    opacity: 100%;
  }

  :deep(.version-dot) {
    flex-shrink: 0;
    width: 6px;
    height: 6px;
    background: var(--ag-border-color-strong);
    border-radius: var(--ag-radius-full);

    &.current {
      background: var(--ag-color-success-dark);
    }
  }

  :deep(.version-text) {
    font-weight: 700;
    color: var(--ag-color-primary);

    &:hover {
      color: var(--ag-color-primary-hover);
      cursor: pointer;
    }

    &:focus-visible {
      outline: 2px solid var(--ag-color-primary);
      outline-offset: 2px;
      border-radius: var(--ag-radius-sm);
    }
  }

  :deep(.copy-btn) {
    display: inline-flex;
    align-items: center;
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
    color: var(--ag-color-primary);

    &:hover {
      color: var(--ag-color-primary-hover);
      cursor: pointer;
    }
  }

  :deep(.action-cell) {
    display: flex;
    gap: 16px;
    align-items: center;
  }

  :deep(.is-current-row) td {
    background: var(--ag-bg-page);
  }
}
</style>
