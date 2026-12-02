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
  <div class="skill-doc-shell">
    <div
      class="skill-doc"
      :class="{ 'is-embedded': embedded }"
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
                @download-zip="emit('download-zip')"
              />
            </template>
            <template #main>
              <div class="card-tab-content">
                <SkillFiles
                  v-if="tab === 'files'"
                  :skill="skill"
                />
                <SkillVersionTable
                  v-else
                  :versions="versions"
                  :loading="versionsLoading"
                  :can-rollback="canRollback"
                  :selected-version="selectedVersion"
                  @rollback="item => emit('rollback', item)"
                  @view="item => emit('version-change', item.version)"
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
import { useMcpConfigDivideRatio } from '@/hooks';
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
  selectedVersion?: string
}

interface IEmits {
  'rollback': [version: ISkillVersion]
  'version-change': [version: string]
  'download-version': [version: string]
  'download-zip': []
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
    divide: '30%',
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

watch(() => initialTab, (value) => {
  tab.value = value;
});

watch(() => skill?.skillId, () => {
  tab.value = initialTab;
});
</script>

<style lang="scss" scoped>
@use '@/styles/skill-detail' as *;

.skill-doc {
  min-height: 100%;
  background: $color-bg-page;
}

.detail-top-bar {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  align-items: center;
  height: 52px;
  padding: 0 24px;
  background: #fff;
  box-shadow: $shadow-header;

  .back {
    margin-right: 4px;
    color: $color-primary;
    cursor: pointer;
  }

  .title {
    font-size: 16px;
    color: $color-text-primary;
  }

  .public-id {
    margin-left: 8px;
    font-size: 14px;
  }
}

.detail-main {
  padding: 24px;
}

.is-embedded .detail-main {
  padding: 16px 24px 24px;
}

.tab-wrapper {
  @include surface-card;

  width: 100%;
  overflow: hidden;
}

.tab-body {

  // BkResizeLayout 的 aside 恒会渲染，历史版本页签没有右侧内容时会残留一条空栏和拖拽手柄，直接隐藏
  :deep(> .bk-resize-layout-aside) {
    display: none;
  }

  :deep(> .bk-resize-layout-main) {
    position: relative;
    display: flex;
    min-width: 0;
    flex-direction: column;
    overflow: visible;
  }
}

// 仅「Skill 内容」页签存在右侧「获取 Skill」栏，才展示 aside 与拖拽手柄
.skill-detail-files .tab-body {

  :deep(> .bk-resize-layout-aside) {
    display: block;
    overflow: hidden;
    background: $color-bg-white;
    border-left: 1px solid $color-border-lighter;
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
    color: #c4c6cc;
    background: currentcolor;
    content: '';
    transform: translate3d(0, -50%, 0);
    box-shadow: 0 4px 0 0 currentcolor, 0 8px 0 0 currentcolor, 0 -4px 0 0 currentcolor, 0 -8px 0 0 currentcolor;
  }
}

.card-tab-header {
  display: flex;
  height: 42px;
  background: $color-bg-hover;

  .card-tab-button {
    display: flex;
    height: 42px;
    padding: 0 24px;
    font-size: 14px;
    color: $color-text-regular;
    cursor: pointer;
    border-radius: 4px 0 0;
    align-items: center;

    &.active {
      color: $color-primary;
      background: $color-bg-white;
    }
  }
}

.count-pill {
  min-width: 0;
  padding: 0 8px;
  margin-left: 4px;
  font-size: 12px;
  line-height: 20px;
  color: $color-text-regular;
  text-align: center;
  background: $color-bg-white;
  border: 1px solid $color-border-lighter;
  border-radius: 9px;

  &.active {
    color: $color-primary-hover;
    background: $color-primary-light;
  }
}

.card-tab-content {
  display: flex;
  flex: 1;
  flex-direction: column;
  background: $color-bg-white;
}
</style>
