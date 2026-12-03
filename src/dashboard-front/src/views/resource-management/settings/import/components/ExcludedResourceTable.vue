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
  <AgTable
    :table-data="tableData"
    :columns="columns"
    table-row-key="name"
    local-page
    :auto-height="false"
    :resizable="false"
    v-bind="$attrs"
  />
</template>

<script setup lang="tsx">
import { type ILocalImportedResource } from '@/types/resource';
import AgTable, { type ITableColumn } from '@/components/base/ag-table';
import { useResourcePreviewColumns } from '../use-resource-preview-columns';

interface IProps {
  tableData?: ILocalImportedResource[]
  showDoc?: boolean
  isAiGateway?: boolean
  readonly?: boolean
}

const {
  tableData = [],
  showDoc = true,
  isAiGateway = false,
  readonly = false,
} = defineProps<IProps>();

const emit = defineEmits<{
  'show-row-doc': [row: ILocalImportedResource]
  'show-row-plugin': [row: ILocalImportedResource]
  'toggle-row-unchecked': [row: ILocalImportedResource]
}>();

const { t } = useI18n();

const sharedColumns = useResourcePreviewColumns({
  isAiGateway: () => isAiGateway,
});

const columns = computed<ITableColumn<ILocalImportedResource>[]>(() => [
  ...sharedColumns.value,
  {
    title: t('资源文档'),
    colKey: 'doc',
    ellipsis: true,
    cell: (_h, { row }) => (
      showDoc
        ? (
          <bk-button text theme="primary" disabled={readonly} onClick={() => handleShowResourceDoc(row)}>
            <ag-icon name="doc-2" class="mr-4px color-#3A84FF" />
            {t('详情')}
          </bk-button>
        )
        : <span>{t('未生成')}</span>
    ),
  },
  {
    title: t('插件数量'),
    colKey: 'plugin_configs',
    width: 85,
    ellipsis: true,
    cell: (_h, { row }) => (
      <bk-button
        theme="primary"
        text
        class="text-12px!"
        disabled={readonly}
        onClick={() => handleShowPluginsSlider(row)}
      >
        <span v-bk-tooltips={{ content: `${row.plugin_configs?.map(c => c.name || c.type).join('，') || t('无插件')}` }}>
          {row.plugin_configs?.length ?? 0}
        </span>
      </bk-button>
    ),
  },
  ...(!readonly
    ? [
      {
        title: t('操作'),
        colKey: 'act',
        fixed: 'right',
        width: 100,
        ellipsis: true,
        cell: (_h, { row }) => (
          <bk-button text theme="primary" onClick={() => toggleRowUnchecked(row)}>
            {t('恢复导入')}
          </bk-button>
        ),
      },
    ] satisfies ITableColumn<ILocalImportedResource>[]
    : []),
]);

const handleShowResourceDoc = (row: ILocalImportedResource) => {
  emit('show-row-doc', row);
};

const handleShowPluginsSlider = (row: ILocalImportedResource) => {
  emit('show-row-plugin', row);
};

const toggleRowUnchecked = (row: ILocalImportedResource) => {
  emit('toggle-row-unchecked', row);
};

</script>
