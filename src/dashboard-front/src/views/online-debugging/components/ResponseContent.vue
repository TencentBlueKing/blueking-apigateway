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
  <div class="response-container">
    <BkCollapse
      v-model="activeIndex"
      class="response-collapse"
      @update:model-value="handleCollapse"
    >
      <BkCollapsePanel :name="1">
        <template #header>
          <div class="response-title flex items-center">
            <div
              class="response-type flex items-center"
              :class="[activeIndex?.includes(1) ? '' : 'fold-header']"
            >
              <AngleUpFill
                class="header-icon"
                :class="[activeIndex?.includes(1) ? '' : 'fold']"
              />
              <span
                v-show="!activeIndex?.includes(1)"
                class="fold-title"
              >{{ t('返回响应') }}</span>
              <BkTab
                v-show="activeIndex?.includes(1)"
                v-model:active="tabActive"
                type="unborder-card"
                class="flex-1"
                @click="stopPropagation"
              >
                <BkTabPanel
                  label="Body"
                  name="body"
                />
                <BkTabPanel
                  :label="t('请求详情')"
                  name="detail"
                />
                <BkTabPanel
                  label="Headers"
                  name="headers"
                />
              </BkTab>
            </div>
            <div
              v-show="activeIndex?.includes(1)"
              class="response-status flex items-center"
              @click="stopPropagation"
            >
              <div
                v-if="featureFlagStore.isAIEnabled"
                class="response-status-item"
              >
                <AiBluekingButton @click="handleAIClick" />
              </div>
              <div class="response-status-item">
                <span class="label">Status：</span>
                <span :class="statusColor">
                  {{ data?.status_code || '--' }}
                </span>
              </div>
              <div class="response-status-item">
                <span class="label">Time：</span>
                <span class="value">{{ data?.proxy_time || 0 }} ms</span>
              </div>
              <div class="response-status-item">
                <span class="label">Size：</span>
                <span class="value">{{ data?.size || 0 }} KB</span>
              </div>
            </div>
          </div>
        </template>
        <template #content>
          <div class="response-main">
            <template v-if="tabActive !== 'headers'">
              <div
                v-show="tabActive === 'body'"
                class="response-content-type flex items-center"
              >
                <div class="payload-type">
                  <div
                    class="payload-type-item"
                    :class="[bodyType === 'pretty' ? 'active' : '']"
                    @click="() => handleBodyTypeChange('pretty')"
                  >
                    <span class="icon apigateway-icon icon-ag-cardd" />
                    Pretty
                  </div>
                  <div
                    class="payload-type-item"
                    :class="[bodyType === 'raw' ? 'active' : '']"
                    @click="() => handleBodyTypeChange('raw')"
                  >
                    <span class="icon apigateway-icon icon-ag-shitu-liebiao" />
                    Raw
                  </div>
                </div>
                <BkSelect
                  v-model="responseType"
                  v-bk-tooltips="t('暂不支持切换')"
                  class="bk-select"
                  :clearable="false"
                  :filterable="false"
                  disabled
                >
                  <BkOption
                    v-for="(item, index) in bodyTypeList"
                    :id="item.value"
                    :key="index"
                    :name="item.label"
                  />
                </BkSelect>
              </div>
              <div
                v-show="tabActive === 'detail'"
                class="response-content-type flex items-center"
              >
                <div class="payload-type">
                  <div class="payload-type-item active">
                    <span class="icon apigateway-icon icon-ag-shell" />
                    Shell
                  </div>
                <!-- <div class="payload-type-item">
                  <span class="icon apigateway-icon icon-ag-python"></span>
                  Python
                  </div> -->
                </div>
                <BkSelect
                  v-model="detailsType"
                  v-bk-tooltips="t('暂不支持切换')"
                  class="bk-select"
                  :clearable="false"
                  :filterable="false"
                  disabled
                >
                  <BkOption
                    v-for="(item, index) in detailsTypeList"
                    :id="item.value"
                    :key="index"
                    :name="item.label"
                  />
                </BkSelect>
              </div>
              <div class="response-content">
                <AgCodeEditor
                  ref="resourceEditorRef"
                  v-model="editorText"
                  theme="Visual Studio"
                  language="json"
                  :minimap="false"
                  show-copy
                  show-full-screen
                  read-only
                />
              </div>
            </template>
            <template v-else>
              <AgTable
                size="small"
                table-row-key="value"
                local-page
                :auto-height="false"
                :show-pagination="false"
                :show-settings="false"
                :table-data="tableData"
                :columns="requestHeaderCols"
              />
            </template>
          </div>
        </template>
      </BkCollapsePanel>
    </BkCollapse>
    <AiChatSlider
      v-if="featureFlagStore.isAIEnabled"
      v-model="isAISliderShow"
      :message="aiRequestMessage"
      :title="t('状态分析')"
    />
  </div>
</template>

<script lang="ts" setup>
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { AngleUpFill } from 'bkui-vue/lib/icon';
import AgCodeEditor from '@/components/base/ag-code-editor/Index.vue';
import AgTable, { type ITableColumn } from '@/components/base/ag-table';
import AiBluekingButton from '@/components/ai/ai-blueking-button/Index.vue';
import AiChatSlider from '@/components/ai/ai-chat-slider/Index.vue';
import { createNameValueColumns, objectToKvRows } from '@/views/online-debugging/utils';
import type { IAPITestOutput } from '@/services/types/gateway/api-test';

type TableDataItem = {
  name: string
  value: string | null
};

interface IProps { res?: Partial<IAPITestOutput> }

const { res = {} } = defineProps<IProps>();

const emit = defineEmits<{
  'response-fold': []
  'response-unfold': []
}>();

const { t } = useI18n();
const featureFlagStore = useFeatureFlag();

const activeIndex = ref<number[]>([]);
const tabActive = ref<string>('body');
const responseType = ref<string>('JSON');
const tableData = ref<TableDataItem[]>([]);
const bodyTypeList = ref([
  {
    value: 'JSON',
    label: 'JSON',
  },
  {
    value: 'XML',
    label: 'XML',
  },
  {
    value: 'HTML',
    label: 'HTML',
  },
  {
    value: 'TEXT',
    label: 'TEXT',
  },
]);
const bodyType = ref<string>('pretty');
const detailsType = ref<string>('cURL');
const detailsTypeList = ref([
  {
    value: 'cURL',
    label: 'cURL',
  },
]);
const editorText = ref<string>('');
const resourceEditorRef = useTemplateRef<InstanceType<typeof AgCodeEditor>>('resourceEditorRef');
const data = ref<Partial<IAPITestOutput>>({});
const isAISliderShow = ref(false);
const aiRequestMessage = ref('');

const requestHeaderCols: ITableColumn<TableDataItem>[] = createNameValueColumns(t);

const statusColor = computed(() => {
  let color = 'value';
  const code = String(data.value?.status_code);
  if (code?.startsWith('4')) {
    color = 'warning';
  }
  if (code?.startsWith('5')) {
    color = 'error';
  }

  return color;
});

watch(
  () => tabActive.value,
  (value: string) => {
    if (value !== 'headers') {
      setEditorValue();
    }
  },
);

watch(
  () => res,
  (value) => {
    data.value = value || {};
    tabActive.value = 'body';
    setEditorValue(JSON.stringify(value) === '{}');
    setTableData();
  },
);

const stopPropagation = (event: Event) => {
  event?.stopPropagation();
};

const formatBody = () => {
  nextTick(() => {
    resourceEditorRef.value?.updateOptions({ readOnly: false });
    setTimeout(() => {
      resourceEditorRef.value?.handleFormat();
    });
    setTimeout(() => {
      resourceEditorRef.value?.updateOptions({ readOnly: true });
    }, 200);
  });
};

const handleBodyTypeChange = (type: string) => {
  bodyType.value = type;
  if (type === 'pretty') {
    formatBody();
  }
  else {
    setEditorValue();
  }
};

const setEditorValue = (fold?: boolean) => {
  if (tabActive.value === 'body') {
    editorText.value = data.value?.body || '';
  }
  else {
    editorText.value = data.value?.curl || '';
  }
  resourceEditorRef.value?.setValue(editorText.value);
  if (tabActive.value === 'body' && bodyType.value === 'pretty') {
    formatBody();
  }

  if (fold) {
    activeIndex.value = [];
    return;
  }
  activeIndex.value = [1];
};

const setTableData = () => {
  const { headers } = data.value;
  if (headers && JSON.stringify(headers) !== '{}') {
    tableData.value = objectToKvRows(headers);
  }
  else {
    tableData.value = [];
  }
};

const handleCollapse = () => {
  if (!activeIndex.value?.includes(1)) {
    emit('response-fold');
  }
  else {
    emit('response-unfold');
  }
};

const setInit = () => {
  activeIndex.value = [];
  tabActive.value = 'body';
  bodyType.value = 'pretty';
  emit('response-fold');
};

const handleAIClick = () => {
  try {
    aiRequestMessage.value = JSON.stringify(res, null, 2);
    isAISliderShow.value = true;
  }
  catch {
    aiRequestMessage.value = '';
  }
};

defineExpose({ setInit });

</script>

<style lang="scss" scoped>
.response-container {
  height: 100%;
  padding-left: 24px;

  .response-title {
    position: relative;

    .response-type {
      flex: 1;
      cursor: pointer;
      transition: all var(--ag-transition-base);

      &.fold-header {
        display: flex;
        align-items: center;
        line-height: 52px;

        .header-icon {
          margin-top: 0;
        }
      }

      .header-icon {
        margin-top: -18px;
        margin-right: 8px;
        cursor: pointer;
        transition: all var(--ag-transition-base);

        &.fold {
          transform: rotate(-90deg);
        }
      }

      .fold-title {
        font-size: var(--ag-font-size-base);
        font-weight: 700;
        color: var(--ag-text-primary);
      }
    }

    .response-status {
      position: absolute;
      top: 18px;
      right: 24px;

      .response-status-item {
        margin-left: 12px;
        font-size: var(--ag-font-size-xs);

        .label {
          color: var(--ag-text-regular);
        }

        .value {
          color: #1cab88;
        }

        .warning {
          color: var(--ag-color-warning);
        }

        .error {
          color: var(--ag-color-danger);
        }
      }
    }
  }

  .response-main {
    box-sizing: border-box;
    height: 100%;
    padding-bottom: 15px;
    overflow-y: auto;

    .response-content-type {
      margin-bottom: 12px;

      .payload-type {
        margin-right: 8px;
      }
    }

    .response-content {
      height: calc(100% - 44px);
      overflow: hidden;
      background: var(--ag-bg-surface);
      border: 1px solid var(--ag-border-color);
      border-radius: var(--ag-radius-sm);
    }
  }

  .response-collapse {
    height: 100%;

    :deep(.bk-collapse-body),
    :deep(.bk-collapse-item),
    :deep(.bk-collapse-item-body) {
      height: 100%;
    }

    :deep(.bk-collapse-content) {
      height: calc(100% - 72px);
      padding: 0;
    }
  }
}

.payload-type {
  display: flex;
  align-items: center;
  padding: 4px;
  background: var(--ag-bg-hover);
  border-radius: var(--ag-radius-sm);

  .payload-type-item {
    display: flex;
    align-items: center;
    padding: 1px 10px;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-regular);
    cursor: pointer;

    .apigateway-icon {
      margin-right: 4px;
      font-size: var(--ag-font-size-md);
    }

    &.active {
      color: var(--ag-color-primary);
      background-color: var(--ag-bg-surface);
      border-radius: var(--ag-radius-sm);
    }
  }
}
</style>
