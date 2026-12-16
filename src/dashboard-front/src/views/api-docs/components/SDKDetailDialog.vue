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
  <BkSideslider
    v-model:is-show="isShow"
    :width="720"
    :title="title"
    ext-cls="sdk-detail-sideslider"
    quick-close
  >
    <div class="intro-side-content-wrap">
      <BkCollapse
        v-model="activePanels"
        class="detail-block-collapse"
      >
        <BkCollapsePanel name="sdk">
          <template #header>
            <div class="block-header">
              <div class="block-header-left">
                <AgIcon
                  name="down-shape"
                  class="block-header-icon"
                  :class="{ 'is-fold': !activePanels.includes('sdk') }"
                />
                <span>{{ curTab === 'component' ? t('组件 API SDK') : t('网关 SDK') }}</span>
              </div>
              <div @click.stop>
                <BkSelect
                  v-model="language"
                  class="w-140px"
                  size="small"
                  filterable
                  :clearable="false"
                  :input-search="false"
                >
                  <BkOption
                    v-for="lang in langList"
                    :key="lang"
                    :value="lang"
                    :label="formatSdkLang(lang)"
                  />
                </BkSelect>
              </div>
            </div>
          </template>
          <template #content>
            <DocSdkSection
              v-if="isShow"
              v-model:language="language"
              :sdks="sdks"
              :board="board"
            />
          </template>
        </BkCollapsePanel>
      </BkCollapse>
    </div>
  </BkSideslider>
</template>

<script setup lang="ts">
import { docTabKey } from '../utils/doc-context';
import DocSdkSection, { type ISdkItem } from './DocSdkSection.vue';
import { useI18n } from 'vue-i18n';
import { useEnv } from '@/stores/useEnv';

interface IProps {
  sdks?: ISdkItem[]
  targetName?: string
  languages: string[] | undefined
  board?: string
}

const isShow = defineModel<boolean>({
  required: true,
  default: false,
});

const {
  sdks = [],
  targetName = '',
  languages,
  board = 'default',
} = defineProps<IProps>();

const { t } = useI18n();
const envStore = useEnv();
const curTab = inject(docTabKey);

const language = ref('python');
const activePanels = ref(['sdk']);

const formatSdkLang = (lang: string) => {
  if (!lang) {
    return '';
  }
  return lang.charAt(0).toUpperCase() + lang.slice(1);
};

const langList = computed(() => {
  if (languages?.length) {
    return languages;
  }
  const fromEnv = envStore.env.BK_SDK_LANGUAGES || [];
  const fromSdks = sdks.map(item => item.language).filter((item): item is string => !!item);
  return [...new Set([...fromEnv, ...fromSdks])];
});

const title = computed(() => {
  return targetName ? t('{name} SDK', { name: targetName }) : t('查看 SDK');
});

watch(isShow, (visible) => {
  if (visible) {
    activePanels.value = ['sdk'];
    language.value = sdks[0]?.language || langList.value[0] || 'python';
  }
});
</script>

<style scoped lang="scss">
.intro-side-content-wrap {
  min-height: calc(100vh - var(--ag-header-height));
  padding: 16px;
  background: var(--ag-bg-page);
}

.block-header {
  display: flex;
  flex: 1;
  align-items: center;
  justify-content: space-between;
  min-width: 0;
  font-size: var(--ag-font-size-base);
  font-weight: 700;
  color: var(--ag-text-primary);
}

.block-header-left {
  display: flex;
  align-items: center;
  min-width: 0;

  > span {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}

.block-header-icon {
  flex-shrink: 0;
  margin-right: 8px;
  font-size: var(--ag-font-size-xs);
  color: var(--ag-text-regular);
  transition: transform var(--ag-transition-base);

  &.is-fold {
    transform: rotate(-90deg);
  }
}

.block-header > div:last-child {
  flex-shrink: 0;
  margin-left: 12px;
  font-weight: 400;
}

.detail-block-collapse {
  :deep(> .bk-collapse-item) {
    margin-bottom: 16px;
    overflow: visible;
    background: var(--ag-bg-surface);
    border: none;
    border-radius: var(--ag-radius-sm);
    box-shadow: none;
  }

  :deep(> .bk-collapse-item:last-child) {
    margin-bottom: 0;
  }

  :deep(> .bk-collapse-item > div:first-child:not(.bk-collapse-content)) {
    display: flex;
    align-items: center;
    min-height: 48px;
    padding: 0 16px;
    cursor: pointer;
  }

  :deep(> .bk-collapse-item > .bk-collapse-content) {
    padding: 0 16px 16px;
  }
}
</style>

<!-- eslint-disable-next-line vue/enforce-style-attribute -- 覆盖挂载在 body 下的侧滑抽屉标题样式 -->
<style lang="scss">
.sdk-detail-sideslider {
  .bk-sideslider-title {
    display: flex;
    width: 100%;
    padding-right: 0;
  }
}
</style>
