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
  <div
    class="resource-top-bar"
    :style="stage.getNotUpdatedStages?.length ? 'top: 42px' : 'top: -1px'"
  >
    <div class="top-title-wrapper">
      <div class="left">
        <div class="title">
          {{ t('资源配置') }}
        </div>
        <div
          v-show="showNewTips"
          class="is-latest"
        >
          {{ t('当前最新资源') }}
        </div>
        <div
          v-show="isDetail && currentSource?.name"
          class="current-resource flex items-center"
        >
          <AgIcon
            name="miaozhun"
            size="14"
            class="mr-4px"
          />
          {{ currentSource?.name }}
        </div>
      </div>
      <div v-if="featureFlagStore.isAIEnabled">
        <BkPopover
          ref="popoverRef"
          width="650"
          theme="light"
          :z-index="5000"
          trigger="click"
        >
          <div class="flex items-center cursor-pointer">
            <AiBluekingButton :tooltip-options="{ disabled: true }" />
            <div class="text-12px gradient-text-color">
              {{ t('资源文档一键翻译') }}
            </div>
          </div>
          <template #content>
            <div class="border-1px border-solid border-#fafbfd">
              <div>
                <div class="text-16px color-#313238 lh-24px mb-12px">
                  {{ t('资源文档一键翻译') }}
                </div>
                <div class="gradient-text-color mb-10px cursor-pointer">
                  <span
                    v-bk-tooltips="{ content: t('自动将文档翻译成中文/英文'), placement: 'right'}"
                    @click="handleTranslateAllClick"
                  >{{ t('点击翻译全部文档') }}</span>
                </div>
              </div>
              <div>
                <AgTable
                  ref="tableRef"
                  :api-method="getTableData"
                  :columns="columns"
                  table-row-key="id"
                  :auto-height="false"
                  resizable
                  show-first-full-row
                  select-on-row-click
                  @clear-selection="() => { selectedResources = [] }"
                  @selection-change="handleResourceSelect"
                />
              </div>
              <div class="h-42px bg-#FAFBFD mx--12px mb--12px border-t-1px border-t-solid border-t-#DCDEE5;">
                <div class="flex items-center justify-end w-100% h-100% pr-14px">
                  <BkButton
                    class="h-26px"
                    theme="primary"
                    :disabled="selectedResources.length === 0"
                    @click="handleTranslateConfirmClick"
                  >
                    {{ t('确定') }}
                  </BkButton>
                  <BkButton
                    class="h-26px ml-8px"
                    @click="handleCancelClick"
                  >
                    {{ t('取消') }}
                  </BkButton>
                </div>
              </div>
            </div>
          </template>
        </BkPopover>
      </div>
    </div>
  </div>
</template>

<script setup lang="tsx">
import AiBluekingButton from '@/components/ai/ai-blueking-button/Index.vue';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useStage } from '@/stores/useStage';
import AgTable, {
  type IAgTableInstance,
  type ITableColumn,
  type ITableQuery,
  type ITableSelection,
} from '@/components/base/ag-table';
import type { IBkPopoverInstance } from '@/types/bkui-extensions';
import { getResourceList } from '@/services/source/gateway/resource';
import type { IResourceListPageOutput } from '@/services/types/gateway/resource.ts';
import { batchResourceDocAITranslate } from '@/services/source/gateway/ai';
import AgIcon from '@/components/base/ag-icon/Index.vue';
import { Message } from 'bkui-vue';

interface IProps {
  currentSource?: {
    id?: number
    name?: string
  }
  isDetail?: boolean
  showNewTips?: boolean
  gatewayId: number
}

const {
  currentSource = {},
  isDetail = false,
  showNewTips = false,
  gatewayId,
} = defineProps<IProps>();

const { t } = useI18n();
const stage = useStage();
const featureFlagStore = useFeatureFlag();

const selectedResources = ref<IResourceListPageOutput[]>([]);
const tableRef = useTemplateRef<IAgTableInstance<IResourceListPageOutput>>('tableRef');
const popoverRef = useTemplateRef<IBkPopoverInstance>('popoverRef');

const columns = computed<ITableColumn<IResourceListPageOutput>[]>(() => [
  {
    colKey: 'row-select',
    type: 'multiple',
    align: 'center',
    fixed: 'left',
    width: 60,
    checkProps: ({ row }) => ({ disabled: !hasDoc(row) }),
  },
  {
    colKey: 'name',
    title: t('资源名称'),
  },
  {
    colKey: 'cn_doc',
    title: t('中文文档'),
    cell: (_h, { row }) => <div>{getHasDocText(row, 'zh')}</div>,
  },
  {
    colKey: 'en_doc',
    title: t('英文文档'),
    cell: (_h, { row }) => <div>{getHasDocText(row, 'en')}</div>,
  },
]);

const getTableData = async (params: ITableQuery) => getResourceList(toValue(gatewayId), params);

const hasDoc = (resource: IResourceListPageOutput) => resource.docs?.some(item => item.id);

const getHasDocText = (resource: IResourceListPageOutput, lang = 'zh') =>
  resource.docs?.find(item => item.language === lang)?.id ? t('有') : t('无');

const handleTranslateConfirmClick = async () => {
  const docIds: number[] = [];
  selectedResources.value.forEach((resource) => {
    const cnDocId = resource.docs?.find(doc => doc.language === 'zh')?.id;
    const enDocId = resource.docs?.find(doc => doc.language === 'en')?.id;
    if (cnDocId) {
      docIds.push(cnDocId);
    }
    if (enDocId) {
      docIds.push(enDocId);
    }
  });
  await batchResourceDocAITranslate(toValue(gatewayId), { doc_ids: docIds });
  popoverRef.value?.hide?.();
  Message({
    theme: 'success',
    message: t('已启动翻译任务，请稍后查看翻译结果'),
  });
  tableRef.value?.refresh();
};

const handleTranslateAllClick = async () => {
  await batchResourceDocAITranslate(toValue(gatewayId), {});
  popoverRef.value?.hide?.();
  Message({
    theme: 'success',
    message: t('已启动翻译任务，请稍后查看翻译结果'),
  });
  tableRef.value?.refresh();
};

const handleResourceSelect = ({ selections }: ITableSelection<IResourceListPageOutput>) => {
  selectedResources.value = selections;
};

const handleCancelClick = () => {
  popoverRef.value?.hide?.();
};

</script>

<style lang="scss" scoped>
.resource-top-bar {
  position: absolute;
  display: flex;
  width: 100%;
  height: 52px;
  padding: 0 24px;
  background: #FFF;
  box-sizing: border-box;
  align-items: center;
  justify-content: space-between;

  .top-title-wrapper {
    display: flex;
    width: 100%;
    align-items: center;
    justify-content: space-between;

    .left {
      display: flex;
      align-items: center;

      .title {
        margin-right: 8px;
        font-size: 16px;
        color: #313238;
      }

      .is-latest {
        padding: 4px 8px;
        margin-right: 4px;
        font-size: 12px;
        color: #3A84FF;
        background: #EDF4FF;
        border-radius: 2px;
      }

      .current-resource {
        padding: 4px 8px;
        font-size: 12px;
        color: #4D4F56;
        background: #F0F1F5;
        border-radius: 2px;
      }
    }
  }
}

</style>

<!-- eslint-disable-next-line vue/enforce-style-attribute -- 供气泡提示与全局标题复用的渐变文字样式 -->
<style lang="scss">
.gradient-text-color {
  background-image: linear-gradient(#235DFA, #B881F0);
  background-clip: text;
  -webkit-text-fill-color: transparent;
}
</style>
