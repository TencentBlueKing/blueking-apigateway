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
  <div class="page-wrapper-padding model-service-container">
    <BkAlert
      class="model-service-alert"
      closable
      theme="info"
      :title="t('模型服务用于管理你的大模型后端连接信息（如地址、密钥、模型名称等）。配置完成后，即可通过网关统一调用这些模型')"
    />
    <div class="flex justify-between items-center header">
      <BkButton
        class="new-btn"
        theme="primary"
        @click="handleAdd"
      >
        {{ t('新建') }}
      </BkButton>
      <BkInput
        v-model="filterData.name"
        class="search-input"
        :placeholder="t('请输入模型服务名称')"
        clearable
        type="search"
        @enter="handleSearch"
      />
    </div>
    <div class="model-service-content">
      <AgTable
        ref="tableRef"
        cache-identifier="ModelService"
        show-settings
        resizable
        :api-method="getTableData"
        :columns="columns"
        hover
        @clear-filter="handleClearFilterKey"
      />
    </div>
    <AddModelService
      ref="addModelServiceRef"
      @done="handleModelServiceAdded"
    />
  </div>
</template>

<script setup lang="tsx">
import { Message } from 'bkui-vue';
import AgTable, {
  type IAgTableInstance,
  type ITableColumn,
  type ITableQuery,
} from '@/components/base/ag-table';
import { popInfoBox } from '@/utils/pop-info-box';
import { deleteBackendService, getBackendServiceList } from '@/services/source/gateway/backend';
import type { IBackendListOutput } from '@/services/types/gateway/backend.ts';
import { useGateway } from '@/stores/useGateway';
import AddModelService from './components/AddModelService.vue';

const { t } = useI18n();
const gatewayStore = useGateway();
const route = useRoute();
const router = useRouter();

const filterData = ref({
  name: '',
});

const tableRef = useTemplateRef<IAgTableInstance<IBackendListOutput>>('tableRef');
const addModelServiceEl = useTemplateRef<InstanceType<typeof AddModelService> & {
  show: (serviceId?: number) => Promise<void>
  showClone: (serviceId: number) => Promise<void>
}>(
  'addModelServiceRef',
);

const gatewayId = computed(() => gatewayStore.apigwId);

const columns = computed<ITableColumn<IBackendListOutput>[]>(() => [
  {
    title: t('名称'),
    colKey: 'name',
    ellipsis: true,
    cell: (_h, { row }) => (
      <span
        class="color-#3a84ff cursor-pointer"
        onClick={() => handleEdit(row)}
      >
        { row.name }
      </span>
    ),
  },
  {
    title: t('描述'),
    colKey: 'description',
    ellipsis: true,
    cell: (_h, { row }) => <span>{ row.description || '--' }</span>,
  },
  {
    colKey: 'resource_count',
    displayTitle: t('关联的资源'),
    title: () => (
      <span
        v-bk-tooltips={t('当前【资源配置编辑区】及所有【已发布环境】关联的资源数')}
        class="underline decoration-dashed underline-offset-4"
      >
        {t('关联的资源')}
      </span>
    ),
    cell: (_h, { row }) => {
      return !row.resource_count || gatewayStore.isProgrammableGateway
        ? (
          <span>
            { row.resource_count || '--' }
          </span>
        )
        : (
          <bk-button
            text
            theme="primary"
            onClick={() => handleResource(row.id)}
          >
            { row.resource_count }
          </bk-button>
        );
    },
  },
  {
    title: t('更新时间'),
    colKey: 'updated_time',
    width: 260,
  },
  {
    title: t('操作'),
    colKey: 'operation',
    fixed: 'right',
    width: 210,
    cell: (_h, { row }) => (
      <div class="flex">
        <bk-button
          text
          theme="primary"
          onClick={() => handleEdit(row)}
        >
          {t('编辑')}
        </bk-button>
        <div
          class="ml-12px"
          onClick={(e: MouseEvent) => e.preventDefault()}
        >
          <bk-dropdown
            trigger="click"
            popoverOptions={{
              clickContentAutoHide: true,
              hideIgnoreReference: true,
            }}
          >
            {{
              default: () => (
                <ag-icon
                  class="flex items-center justify-center w-20px h-20px cursor-pointer rounded-2px  hover:bg-#EAEBF0"
                  name="more-fill"
                  size="16"
                />
              ),
              content: () => (
                <bk-dropdown-menu>
                  <div>
                    <bk-dropdown-item onClick={() => handleClone(row)}>
                      <bk-button
                        text
                        theme="primary"
                      >
                        {t('克隆')}
                      </bk-button>
                    </bk-dropdown-item>
                    {
                      row.resource_count
                        ? (
                          <bk-dropdown-item onClick={() => handleDelete(row)}>
                            <bk-button
                              v-bk-tooltips={{
                                content: row.name === 'default'
                                  ? t('默认后端服务，且被{resourceCount}个资源引用了，不能删除', {
                                    resourceCount: row.resource_count,
                                  })
                                  : t('服务被{resourceCount}个资源引用了，不能删除', {
                                    resourceCount: row.resource_count,
                                  }),
                              }}
                              text
                              theme="primary"
                              disabled
                            >
                              {t('删除')}
                            </bk-button>
                          </bk-dropdown-item>
                        )
                        : (
                          <bk-dropdown-item onClick={() => handleDelete(row)}>
                            <bk-button
                              v-bk-tooltips={{
                                content: t('默认后端服务，不能删除'),
                                disabled: row.name !== 'default',
                              }}
                              text
                              theme="primary"
                              disabled={row.name === 'default'}
                            >
                              {t('删除')}
                            </bk-button>
                          </bk-dropdown-item>
                        )
                    }
                  </div>
                </bk-dropdown-menu>
              ),
            }}
          </bk-dropdown>
        </div>
      </div>
    ),
  },
]);

watch(filterData, () => {
  tableRef.value?.fetchData(filterData.value, { resetPage: true });
}, { deep: true });

// 不是 AI 网关，跳转到 standard 后端服务页面
watch(() => gatewayStore.currentGateway, () => {
  const kind = gatewayStore.currentGateway?.kind;
  if (kind === 0 || kind === 1) {
    router.replace({ name: 'BackendService' });
  }
}, { deep: true });

const getTableData = (params: ITableQuery) => getBackendServiceList(gatewayId.value, {
  ...params,
  kind: 'ai',
});

const handleAdd = () => {
  addModelServiceEl.value?.show();
};

const handleEdit = (row: IBackendListOutput) => {
  addModelServiceEl.value?.show(row.id);
};

const handleClone = (row: IBackendListOutput) => {
  addModelServiceEl.value?.showClone(row.id);
};

const handleSearch = () => {
  tableRef.value?.fetchData(filterData.value, { resetPage: true });
};

const handleClearFilterKey = () => {
  filterData.value.name = '';
};

// 点击关联的资源数
const handleResource = (id: number) => {
  const params = {
    name: 'ResourceSetting',
    params: { id: gatewayId.value },
    query: { backend_id: id },
  };
  router.push(params);
};

const handleDelete = (row: IBackendListOutput) => {
  if (row.resource_count || row.name === 'default') {
    return;
  }
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t(`确定删除【${row.name}】该服务？`),
    subTitle: t('删除操作无法撤回，请谨慎操作'),
    confirmText: t('删除'),
    confirmButtonTheme: 'danger',
    onConfirm: async () => {
      await deleteBackendService(gatewayId.value, row.id);
      Message({
        message: t('删除成功'),
        theme: 'success',
      });
      tableRef.value?.fetchData(filterData.value);
    },
  });
};

const handleModelServiceAdded = () => {
  tableRef.value?.fetchData(filterData.value);
};

watch(() => route.query.mode, (value) => {
  if (value === 'add') {
    nextTick(() => {
      handleAdd();
      const restQuery = { ...route.query };
      delete restQuery.mode;
      router.replace({ query: restQuery });
    });
  }
}, {
  immediate: true,
});

</script>

<style lang="scss" scoped>
.model-service-container {
  overflow: hidden;

  .model-service-alert {
    margin-bottom: 16px;

    // bkui 默认把关闭图标顶在内容顶部，这里让它和 16px 高的标题行垂直居中
    :deep(.bk-alert-close) {
      display: flex;
      height: 16px;
      padding-top: 0;
      margin-top: 0;
      align-items: center;
    }
  }

  .header {
    margin-bottom: 16px;

    .new-btn {
      min-width: 80px;
    }

    .search-input {
      width: 30%;
      min-width: 300px;
    }
  }
}
</style>
