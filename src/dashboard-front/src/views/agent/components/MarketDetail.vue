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
  <div>
    <div
      class="skill-doc"
      :class="{ 'is-embedded': embedded, 'is-versions': tab === 'versions' }"
    >
      <div class="detail-main">
        <SkillBasicInfo
          :skill="skill"
          :show-kind="showKind"
        />

        <section
          class="tab-wrapper"
          :class="`skill-detail-${tab}`"
        >
          <div class="card-tab-header">
            <div
              v-for="item of tabs"
              :key="item.id"
              class="card-tab-button"
              :class="{ 'active': tab === item.id }"
              @click="tab = item.id"
            >
              {{ item.label }}
              <span
                v-if="item.count"
                class="count-pill"
                :class="{ 'active': tab === item.id }"
              >
                {{ item.count }}
              </span>
            </div>
          </div>
          <BkResizeLayout
            placement="right"
            :border="false"
            :initial-divide="showGuide ? divideRatio : 0"
            class="tab-body"
          >
            <template
              v-if="showGuide"
              #aside
            >
              <SkillGetGuide
                :skill="skill"
                :viewing-version="selectedVersion"
                @download-zip="handleGuideDownloadZip"
              />
            </template>
            <template #main>
              <div class="card-tab-content">
                <div
                  v-if="tab === 'files' && selectedVersion"
                  class="version-notice"
                >
                  <span class="version-notice-text">
                    {{ t('正在查看历史版本 v{version}', { version: selectedVersion }) }}
                  </span>
                  <BkButton
                    text
                    theme="primary"
                    class="version-back-btn"
                    @click="emit('back-to-current')"
                  >
                    {{ t('回到线上版本') }}
                  </BkButton>
                </div>
                <SkillFiles
                  v-if="tab === 'files'"
                  :skill="skill"
                  :loading="filesLoading"
                />
                <SkillVersionTable
                  v-else
                  :versions="versions"
                  :loading="versionsLoading"
                  :can-rollback="canRollback"
                  :selected-version="selectedVersion"
                  @rollback="item => emit('rollback', item)"
                  @view="handleVersionView"
                  @download="item => emit('download-version', item.version)"
                />
              </div>
            </template>
          </BkResizeLayout>
        </section>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { useMcpConfigDivideRatio } from '@/hooks/use-mcp-config-divide-ratio';
import type { IMarketSkillView, ISkillVersion } from '@/types/skill';
import SkillBasicInfo from '@/views/agent/components/SkillBasicInfo.vue';
import SkillFiles from '@/views/agent/components/SkillFiles.vue';
import SkillGetGuide from '@/views/agent/components/SkillGetGuide.vue';
import SkillVersionTable from '@/views/agent/components/SkillVersionTable.vue';

type DetailTab = 'files' | 'versions';

interface IProps {
  skill?: IMarketSkillView
  embedded?: boolean
  versions?: ISkillVersion[]
  versionsLoading?: boolean
  canRollback?: boolean
  initialTab?: DetailTab
  showKind?: boolean
  // 当前正在查看的历史版本号，为空表示查看线上版本
  selectedVersion?: string
  filesLoading?: boolean
}

interface IEmits {
  'rollback': [version: ISkillVersion]
  'version-change': [version: string]
  'download-version': [version: string]
  'download-zip': []
  'back-to-current': []
}

const {
  skill = {} as IMarketSkillView,
  embedded = false,
  versions = [],
  versionsLoading = false,
  canRollback = false,
  initialTab = 'files',
  showKind = true,
  selectedVersion = '',
  filesLoading = false,
} = defineProps<IProps>();

const emit = defineEmits<IEmits>();

const { t } = useI18n();
// 「获取 Skill」栏与主内容区的初始分割比例，按视口宽度分档，仍支持拖拽调整
const { divideRatio } = useMcpConfigDivideRatio([
  {
    maxWidth: 1279,
    divide: '42%',
  },
  {
    minWidth: 1279,
    maxWidth: 1679,
    divide: '34%',
  },
  {
    minWidth: 1679,
    divide: '28%',
  },
]);

const tab = ref<DetailTab>(initialTab);

const showGuide = computed(() => tab.value === 'files');

const tabs = computed(() => [
  {
    id: 'files' as const,
    label: t('Skill 内容'),
    count: skill?.files?.length ?? 0,
  },
  {
    id: 'versions' as const,
    label: t('历史版本'),
    count: skill?.versionCount || versions.length,
  },
]);

/**
 * 点击历史版本号：先切回内容页签，再通知外部拉取该版本文件，避免停留在历史页签。
 * 「当前版本」等价于线上版本，用空版本号表示；已在该版本时不再重复请求
 */
const handleVersionView = (version: ISkillVersion) => {
  tab.value = 'files';
  const nextVersion = version.is_current ? '' : version.version;
  if (nextVersion === selectedVersion) {
    return;
  }
  emit('version-change', nextVersion);
};

/** 「获取 Skill」栏的下载按钮：查看历史版本时下载该版本，避免与内容区展示的版本不一致 */
const handleGuideDownloadZip = () => {
  if (selectedVersion) {
    emit('download-version', selectedVersion);
    return;
  }
  emit('download-zip');
};

watch(() => initialTab, (value) => {
  tab.value = value;
});

watch(() => skill?.skillId, () => {
  tab.value = initialTab;
});
</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

$tab-header-height: 42px;
$tab-min-height: 320px;
$view-height-fallback: calc(100vh - var(--ag-header-height) - var(--ag-content-header-height));

.skill-doc {
  display: flex;
  flex-direction: column;

  // 整页展示时占满滚动视口，三栏按剩余高度自适应并各自滚动；
  // 仅当基本信息与页签本身撑满视口时才产生页面滚动条
  height: var(--ag-content-view-height, #{$view-height-fallback});
  background: var(--ag-bg-page);

  &.is-embedded,
  &.is-versions {
    height: auto;
    min-height: var(--ag-content-view-height, #{$view-height-fallback});
  }

  .detail-main {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-height: 0;
    padding: 24px;

    > :deep(.skill-base-info) {
      flex-shrink: 0;
    }
  }

  .tab-wrapper {
    @include surface-card;

    display: flex;
    flex: 1;
    flex-direction: column;
    width: 100%;
    min-height: $tab-min-height;
  }

  .tab-body {
    flex: 1;
    min-height: 0;

    // BkResizeLayout 的 aside 恒会渲染，历史版本页签没有右侧内容时会残留一条空栏和拖拽手柄，直接隐藏
    :deep(> .bk-resize-layout-aside) {
      display: none;
    }

    :deep(> .bk-resize-layout-main) {
      position: relative;
      display: flex;
      flex-direction: column;
      min-width: 0;
      min-height: 0;
      overflow: visible;
    }
  }

  // 仅「Skill 内容」页签存在右侧「获取 Skill」栏，才展示 aside 与拖拽手柄
  .skill-detail-files .tab-body {
    :deep(> .bk-resize-layout-aside) {
      display: block;
      overflow: hidden;
      background: var(--ag-bg-surface);
      border-left: 1px solid var(--ag-border-color-light);
    }

    // 隐藏 aside 自带的拖拽手柄，改画在中间内容区的最右侧内侧

    :deep(> .bk-resize-layout-aside::after) {
      display: none;
    }

    :deep(> .bk-resize-layout-main)::after {
      position: absolute;
      top: 50%;
      right: 1px;
      z-index: 4;
      width: 2px;
      height: 2px;
      color: var(--ag-text-disabled);
      content: '';
      background: currentcolor;
      box-shadow: 0 4px 0 0 currentcolor, 0 8px 0 0 currentcolor, 0 -4px 0 0 currentcolor, 0 -8px 0 0 currentcolor;
      transform: translate3d(0, -50%, 0);
    }
  }

  .card-tab-header {
    display: flex;
    flex-shrink: 0;
    height: $tab-header-height;
    background: var(--ag-bg-hover);
    border-radius: var(--ag-radius-sm) var(--ag-radius-sm) 0 0;

    .card-tab-button {
      display: flex;
      align-items: center;
      height: $tab-header-height;
      padding: 0 24px;
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-secondary);
      cursor: pointer;
      border-radius: var(--ag-radius-md) 0 0;

      &.active {
        color: var(--ag-color-primary);
        background: var(--ag-bg-surface);
      }
    }
  }

  .count-pill {
    min-width: 0;
    padding: 0 8px;
    margin-left: 4px;
    font-size: var(--ag-font-size-xs);
    line-height: 18px;
    color: var(--ag-text-secondary);
    text-align: center;
    background: var(--ag-bg-surface);
    border: 1px solid var(--ag-border-color-light);
    border-radius: 9px;

    &.active {
      color: var(--ag-color-primary-hover);
      background: var(--ag-color-primary-light);
    }
  }

  .card-tab-content {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-height: 0;
    overflow: hidden;
    background: var(--ag-bg-surface);
    border-radius: 0 0 var(--ag-radius-sm) var(--ag-radius-sm);
  }

  // 查看历史版本时的版本标识，避免把历史版本内容误认为线上版本
  .version-notice {
    display: flex;
    flex-shrink: 0;
    gap: 8px;
    align-items: center;
    padding: 6px 24px;
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
    background: var(--ag-color-primary-light);

    .version-notice-text {
      color: var(--ag-text-secondary);
    }
  }

  &.is-embedded {
    min-height: 0;

    .detail-main {
      flex: none;
      padding: 16px 24px 24px;
    }

    .tab-wrapper {
      flex: none;
      min-height: 0;
    }
  }

  // 历史版本列表按内容撑开，避免长列表溢出卡片背景或脱离吸顶容器
  &.is-versions {
    .tab-wrapper {
      flex: none;
    }

    .card-tab-content {
      overflow: visible;
    }
  }
}
</style>
