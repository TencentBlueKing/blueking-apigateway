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
  <div class="p-24px">
    <div class="flex justify-between mb-16px">
      <div class="flex grow-1 items-center">
        <div class="mr-10px">
          <BkButton
            theme="primary"
            @click="openCreateSdk"
          >
            {{ t('生成 SDK') }}
          </BkButton>
        </div>
      </div>
      <div class="flex justify-end">
        <BkInput
          v-model="keyword"
          class="mx-10px w-380px"
          type="search"
          :placeholder="t('请输入 SDK 版本号，资源版本或语言')"
          @change="handleKeywordChange"
        />
      </div>
    </div>
    <div class="flex">
      <div class="w-full">
        <AgTable
          ref="tableRef"
          cache-identifier="ResourceVersionSDK"
          show-settings
          resizable
          :api-method="getTableData"
          :columns="columns"
          @clear-filter="handleClearFilterKey"
        />
      </div>
    </div>

    <!-- 生成sdk弹窗 -->
    <CreateSDK
      ref="createSdkRef"
      @done="refresh"
    />
  </div>
</template>

<script setup lang="tsx">
import { openExternalLink } from '@/utils/safe-open';
import { getSDKList } from '@/services/source/gateway/sdk';
import type { IGatewaySDKListOutput } from '@/services/types/gateway/sdk.ts';
import { copy } from '@/utils/copy';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useResourceVersion } from '../use-resource-version';
import CreateSDK from './CreateSDK.vue';
import AgTable, {
  type IAgTableInstance,
  type ITableColumn,
  type ITableQuery,
} from '@/components/base/ag-table';
import type { IGatewaysSdksListQuery } from '@/services/types/gateway/sdk';

const emits = defineEmits<{ 'on-show-version': [version: string] }>();

const { t } = useI18n();
const route = useRoute();
const featureFlagStore = useFeatureFlag();
const resourceVersionStore = useResourceVersion();

const tableRef = useTemplateRef<IAgTableInstance<IGatewaySDKListOutput>>('tableRef');
const keyword = ref('');
const createSdkRef = useTemplateRef('createSdkRef');
const filterData = ref<{
  keyword: string
  resource_version_id: number | string
}>({
  keyword: '',
  resource_version_id: '',
});

const apigwId = computed(() => +route.params.id);

const columns = computed<ITableColumn<IGatewaySDKListOutput>[]>(() => [
  {
    title: t('SDK 版本号'),
    colKey: 'version_number',
    ellipsis: true,
  },
  {
    title: t('SDK 名称'),
    colKey: 'name',
    width: 200,
    ellipsis: true,
  },
  {
    title: t('资源版本'),
    colKey: 'resource_version',
    ellipsis: true,
    cell: (_h, { row }) => (
      <bk-button
        text
        theme="primary"
        onClick={() => goVersionList(row)}
      >
        { row.resource_version?.version }
      </bk-button>
    ),
  },
  {
    title: t('语言'),
    colKey: 'language',
  },
  {
    title: t('创建人'),
    colKey: 'created_by',
    ellipsis: true,
    cell: (_h, { row }) => {
      if (!row?.created_by) return <span>--</span>;
      return !featureFlagStore.isEnableDisplayName
        ? <span>{row.created_by}</span>
        : <span><bk-user-display-name user-id={row.created_by} /></span>;
    },
  },
  {
    title: t('生成时间'),
    colKey: 'created_time',
    width: 180,
    ellipsis: true,
  },
  {
    title: t('操作'),
    colKey: 'operate',
    width: 160,
    cell: (_h, { row }) => {
      return (
        <div class="flex gap-10px">
          <bk-button
            text
            theme="primary"
            onClick={() => copy(row.download_url)}
          >
            { t('复制地址') }
          </bk-button>
          <bk-button
            v-bk-tooltips={{
              content: !row.download_url ? t('暂无下载地址') : '',
              disabled: row.download_url,
            }}
            disabled={!row.download_url}
            text
            theme="primary"
            class="px-10px"
            onClick={() => handleDownload(row)}
          >
            { t('下载') }
          </bk-button>
        </div>
      );
    },
  },
]);

watch(
  () => resourceVersionStore.getResourceFilter,
  (value) => {
    keyword.value = value?.version ?? '';
    filterData.value.resource_version_id = value?.id ?? '';
  },
  { immediate: true },
);

watch(filterData, () => {
  tableRef.value!.fetchData(filterData.value);
}, { deep: true });

const getTableData = async (params: ITableQuery) =>
  getSDKList(apigwId.value, params as IGatewaysSdksListQuery);

const handleKeywordChange = () => {
  filterData.value.resource_version_id = '';
  filterData.value.keyword = keyword.value;
};

// 下载单个
const handleDownload = (row: IGatewaySDKListOutput) => {
  const { download_url } = row;
  openExternalLink(download_url);
};

// 显示生成sdk弹窗
const openCreateSdk = () => {
  createSdkRef.value?.showCreateSdk();
};

const handleClearFilterKey = () => {
  keyword.value = '';
  filterData.value = {
    keyword: '',
    resource_version_id: '',
  };
};

const goVersionList = (data: IGatewaySDKListOutput) => {
  emits('on-show-version', data?.resource_version?.version || '');
};

const refresh = () => {
  tableRef.value!.refresh();
};
</script>
