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

<template>
  <div
    class="guide-line-content"
    :style="{ height: setPageMaxH }"
  >
    <!-- 是否需要展示自定义使用指引tab -->
    <template v-if="showUsageGuide">
      <div
        v-if="!isExistCustomGuide"
        class="flex items-center mt-24px"
      >
        <BkButton
          theme="primary"
          @click="handleShowGuide('add')"
        >
          <Plus class="text-22px" />
          {{ t('自定义使用指引') }}
        </BkButton>
        <div class="flex items-center color-#979ba5 text-12px ml-16px">
          <InfoLine class="text-14px mr-4px" />
          {{ t('平台提供默认使用指引，您可添加自定义内容来补充说明。') }}
        </div>
      </div>
      <div
        v-else
        class="flex items-center flex-nowrap p-t-24px usage-guide-list"
      >
        <div
          v-for="item of USAGE_GUIDE_LIST"
          :key="item.value"
          class="usage-guide-item"
          :class="[
            {
              'is-active': item.value === activeTab,
            },
          ]"
          @click.stop="handleTabChange(item.value)"
        >
          <div class="flex items-center">
            <div>{{ item.label }}</div>
            <template v-if="['custom'].includes(item.value)">
              <AgIcon
                name="edit-small"
                size="26"
                class="edit-action hidden!"
                @click.stop="handleShowGuide('edit')"
              />
              <Close
                class="color-#EA3636 text-16px hidden! delete-icon"
                @click.stop="handleDeleteGuide"
              />
            </template>
          </div>
        </div>
      </div>
    </template>

    <AgMarkdownViewer :markdown-html="markdownHtml" />

    <CustomMdGuideSlider
      v-model:is-show="isShowGuideSlider"
      :gateway-id="gatewayId"
      :markdown-text="markdownText"
      :guide-type="guideType"
      @confirm="handleGuideConfirm"
    />
  </div>
</template>

<script lang="ts" setup>
import { Message } from 'bkui-vue';
import { Close, InfoLine, Plus } from 'bkui-vue/lib/icon';
import { USAGE_GUIDE_LIST } from '@/constants';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { popInfoBox } from '@/utils/pop-info-box';
import {
  deleteCustomServerGuideDoc,
  getCustomServerGuideDoc,
} from '@/services/source/gateway/mcp-server/server';
import MarkdownIt from 'markdown-it';
import { highlightCode } from '@/utils/highlight';
import AgMarkdownViewer from '@/components/base/ag-markdown-viewer/Index.vue';
import CustomMdGuideSlider from '@/views/mcp-server/components/CustomMdGuideSlider.vue';

interface IProps {
  markdownStr?: string
  gatewayId?: number
  showUsageGuide?: boolean
  page?: string
}

const isExistCustomGuide = defineModel('isExistCustomGuide', {
  type: Boolean,
  default: false,
});
// 指引 tab 支持与父组件双向绑定（未绑定时为组件内部状态），
// 保证父组件刷新/重置 tab 时子组件高亮同步
const activeTab = defineModel<string>('guideTab', { default: 'default' });

const {
  markdownStr = '',
  page = 'server',
  gatewayId = 0,
  showUsageGuide = false,
} = defineProps<IProps>();

const emit = defineEmits<{ 'guide-change': [tabName: string] }>();

const { t } = useI18n();
const route = useRoute();
const featureFlagStore = useFeatureFlag();

const md = new MarkdownIt({
  linkify: false,
  html: true,
  breaks: true,
  highlight: (str: string, lang: string) => highlightCode(str, lang, true),
});

const isShowGuideSlider = ref(false);
const markdownText = ref('');
const markdownHtml = ref('');
const guideType = ref('');

const serverId = computed(() => Number(route.params.serverId));
const isShowNoticeAlert = computed(() => featureFlagStore.isEnabledNotice);
const setPageMaxH = computed(() => {
  if (!page) {
    return '100%';
  }
  // if (page === 'market') {
  //   return '100%';
  // }
  // const offsetH = isShowNoticeAlert.value ? 416 : 376;
  // return `calc(100vh - ${offsetH}px)`;
  return isShowNoticeAlert.value ? 'calc(100% - 40px)' : '100%';
});

watch(
  () => markdownStr,
  (newVal: string) => {
    markdownText.value = newVal;
    if (newVal) {
      markdownHtml.value = md.render(newVal);
    }
    else {
      markdownHtml.value = '';
    }
  },
  { immediate: true },
);

const fetchCustomGuide = async () => {
  const res = await getCustomServerGuideDoc(gatewayId, serverId.value);
  markdownText.value = res?.content ?? '';
  isExistCustomGuide.value = res?.content?.length > 0;
};

const handleTabChange = (tabName: string) => {
  activeTab.value = tabName;
  emit('guide-change', tabName);
};

const handleShowGuide = (mode: string) => {
  guideType.value = mode;
  const modeMap: Record<string, () => void> = {
    add: () => {
      return markdownText.value;
    },
    edit: () => {
      fetchCustomGuide();
    },
  };
  modeMap[mode]?.();
  isShowGuideSlider.value = true;
};

const handleDeleteGuide = () => {
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确认删除自定义使用指引？'),
    subTitle: t('删除后，MCP 文档中将显示默认指引'),
    confirmText: t('删除'),
    cancelText: t('取消'),
    confirmButtonTheme: 'danger',
    onConfirm: async () => {
      await deleteCustomServerGuideDoc(gatewayId, serverId.value);
      Message({
        message: t('删除成功'),
        theme: 'success',
      });
      guideType.value = '';
      isExistCustomGuide.value = false;
      handleTabChange('default');
    },
  });
};

const handleGuideConfirm = () => {
  handleTabChange('custom');
};
</script>

<style lang="scss" scoped>
.guide-line-content {
  padding: 0 24px 40px 48px;
  background-color: var(--ag-bg-surface);

  .usage-guide-list {
    box-sizing: border-box;

    .usage-guide-item {
      position: relative;
      padding: 0 16px;
      font-size: var(--ag-font-size-base);
      line-height: 32px;
      color: var(--ag-text-secondary);
      text-align: center;
      cursor: pointer;
      border: 1px solid var(--ag-border-color);
      border-right: 0;
      border-radius: 0 var(--ag-radius-sm) var(--ag-radius-sm) 0;

      &:first-child {
        min-width: 116px;
      }

      &:last-child {
        border-right: 1px solid var(--ag-border-color);

        &:hover {
          .edit-action,
          .delete-icon {
            display: block !important;
          }
        }
      }

      .delete-icon {
        position: absolute;
        top: -8px;
        right: -8px;
        background-color: var(--ag-bg-surface);
        border-radius: var(--ag-radius-full);
      }

      &.is-active {
        color: var(--ag-color-primary);
        background-color: var(--ag-color-primary-light);
        border-color: var(--ag-color-primary);
        border-radius: var(--ag-radius-sm) 0 0 var(--ag-radius-sm);

        &.is-active + .usage-guide-item {
          border-left: 1px solid var(--ag-color-primary);
        }
      }
    }
  }
}

:deep(.ag-markdown-view) {
  .pre-wrapper {
    .ag-copy-btn {
      background-color: transparent;
    }
  }
}
</style>
