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
  <BkDialog
    theme="primary"
    :is-show="removeDialogConfig.isShow"
    :width="940"
    :title="removeDialogConfig.title"
    quick-close
    @closed="removeDialogConfig.isShow = false"
    @confirm="handleConfirm"
  >
    <div>
      <BkTable
        size="small"
        class="m-b-16px"
        :columns="tableColumns"
        :data="[curPermission]"
        show-overflow-tooltip
      />
    </div>
  </BkDialog>
</template>

<script lang="tsx" setup>
import { t } from '@/locales';
import { type IPermission } from '@/types/permission';
import type { Component } from 'vue';
import { Table } from 'bkui-vue';

type IDialogParams = {
  isShow: boolean
  title: string
};

interface IProps {
  permissions: IPermission
  dialogParams?: IDialogParams
}

interface IEmits {
  (e: 'update:dialogParams', value: IDialogParams): void
  (e: 'confirm'): void
}

const curPermission = defineModel('permissions', {
  type: Object as PropType<IPermission>,
  required: true,
  default: () => ({}) as IPermission,
});
const {
  dialogParams = {
    title: '',
    saveLoading: false,
    isShow: false,
  },
} = defineProps<IProps>();
const emits = defineEmits<IEmits>();

// bkui-vue@3.0.10 上游组件类型声明与运行时 props 存在偏差，以 Component 声明避免误报
const BkTable: Component = Table;

const tableColumns = shallowRef([
  {
    label: t('蓝鲸应用 ID'),
    field: 'bk_app_code',
  },
  {
    label: t('搜索维度'),
    field: 'grant_dimension',
    render: ({ row }: { row?: IPermission }) => {
      function getSearchDimensionText() {
        if (['resource'].includes(row!.grant_dimension)) return t('按资源');
        if (['api'].includes(row!.grant_dimension)) return t('按网关');
        return '--';
      }
      return (
        <span>{ getSearchDimensionText() }</span>
      );
    },
  },
  {
    label: t('资源名称'),
    field: 'resource_name ',
    render: ({ row }: { row?: IPermission }) => {
      return (
        <span>{ row!.resource_name || '--' }</span>
      );
    },
  },
  {
    label: t('请求路径'),
    field: 'resource_path ',
    render: ({ row }: { row?: IPermission }) => {
      return (
        <span>{ row!.resource_path || '--' }</span>
      );
    },
  },
  {
    label: t('过期时间'),
    field: 'expires',
    render: ({ row }: { row?: IPermission }) => {
      return (
        <span>{ row!.expires || t('永久有效') }</span>
      );
    },
  },

]);

const removeDialogConfig = computed({
  get: () => dialogParams,
  set: (params: IDialogParams) => {
    emits('update:dialogParams', params);
  },
});

const handleConfirm = () => {
  emits('confirm');
};
</script>
