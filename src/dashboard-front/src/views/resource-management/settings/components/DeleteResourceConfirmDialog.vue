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
    :is-show="isShow"
    :is-loading="loading"
    :title="dialogTitle"
    :width="dialogWidth"
    :quick-close="!loading"
    header-align="center"
    footer-align="center"
    theme="primary"
    @update:is-show="handleUpdateShow"
    @closed="handleClosed"
  >
    <template #header>
      <div class="dialog-header-content">
        <div
          v-if="showWarningIcon"
          class="warning-icon"
        >
          <AgIcon
            name="infobox-warning"
            size="42"
            svg
          />
        </div>
        <div>{{ dialogTitle }}</div>
      </div>
    </template>
    <div
      v-if="!loading"
      class="resource-delete-confirm"
    >
      <!-- 单删：无 MCP 引用，简短不可逆提示 -->
      <template v-if="mode === 'single' && !hasMcpReferences">
        <div class="simple-tip">
          {{ t('删除的任务将') + ' ' }}<span class="danger-text">{{ t('无法撤回') }}</span>{{ t('，请谨慎操作！') }}
        </div>
      </template>

      <!-- 单删：已被 MCP Server 引用，危险确认 -->
      <template v-else-if="mode === 'single'">
        <div class="notice-box">
          {{ t('该资源在以下 MCP Server 中使用到，生成版本并发布到对应环境后，会从 MCP Server 中移除。') }}
        </div>
        <BkTable
          :columns="singleMcpColumns"
          :data="mcpRows"
          border="outer"
          max-height="200"
          show-overflow-tooltip
        />
        <div class="mt-16px">
          {{ t('该操作无法撤回，请输入资源名称 {name} 以确认', { name: singleName }) }}
        </div>
        <BkInput
          v-model="confirmInput"
          class="mt-8px"
          :placeholder="t('请输入待删除的资源名')"
        />
      </template>

      <!-- 批量删：无 MCP 引用，资源清单 -->
      <template v-else-if="!hasMcpReferences">
        <BkTable
          :columns="resourceColumns"
          :data="resources"
          border="outer"
          max-height="280"
          row-hover="auto"
          show-overflow-tooltip
        />
        <BkAlert
          :title="t('删除资源后，需要生成新的版本，并发布到目标环境才能生效')"
          class="mt-10px"
          theme="warning"
        />
      </template>

      <!-- 批量删：涉及 MCP 引用，风险分区明细 -->
      <template v-else>
        <template v-if="safeResources.length">
          <div class="section-title">
            {{ t('未绑定 MCP 的资源（{count} 个，无关联风险）', { count: safeResources.length }) }}
          </div>
          <BkTable
            :columns="resourceColumns"
            :data="safeResources"
            border="outer"
            max-height="180"
            row-hover="auto"
            show-overflow-tooltip
          />
        </template>
        <div class="section-title mt-16px">
          {{ t('已绑定 MCP 的资源（{count} 个，存在关联风险）', { count: riskResourceCount }) }}
        </div>
        <div class="section-desc">
          {{ t('删除这些资源，会同步移除对应 MCP Server 内绑定的工具') }}
        </div>
        <BkTable
          :columns="riskColumns"
          :data="mcpRows"
          border="outer"
          max-height="220"
          show-overflow-tooltip
        />
        <BkInput
          v-model="confirmInput"
          class="mt-12px"
          :placeholder="t('请输入「{text}」以继续', { text: t('确认删除') })"
        />
        <BkAlert
          :title="t('删除资源后，需要生成新的版本，并发布到目标环境才能生效')"
          class="mt-10px"
          theme="warning"
        />
      </template>
    </div>
    <template #footer>
      <BkButton
        theme="danger"
        :disabled="!canConfirm"
        :loading="confirmLoading"
        @click="handleConfirm"
      >
        {{ t('删除') }}
      </BkButton>
      <BkButton
        class="ml-8px"
        :disabled="confirmLoading"
        @click="handleClose"
      >
        {{ t('取消') }}
      </BkButton>
    </template>
  </BkDialog>
</template>

<script setup lang="tsx">
import { Message, Table } from 'bkui-vue';
import { checkResourceDeleteMcpReferences } from '@/services/source/gateway/resource';
import type { Component } from 'vue';
import type { IResourceDeleteCheckOutput } from '@/services/types/gateway/resource.ts';

interface IResourceToDelete {
  id: number
  name: string
  path?: string
}

interface IMcpTableRow {
  key: string
  resource_name: string
  server_title: string
  server_name: string
  stage_name: string
  show_resource_name: boolean
}

interface IProps {
  isShow: boolean
  mode: 'single' | 'batch'
  resources: IResourceToDelete[]
  gatewayId: number
  confirmLoading?: boolean
}

interface IEmits {
  'update:isShow': [value: boolean]
  'confirm': []
}

const {
  isShow,
  mode,
  resources,
  gatewayId,
  confirmLoading = false,
} = defineProps<IProps>();
const emit = defineEmits<IEmits>();

// bkui-vue@3.0.10 上游组件类型声明与运行时 props 存在偏差，以 Component 声明避免误报
const BkTable: Component = Table;

const { t } = useI18n();

const loading = ref(false);
const confirmInput = ref('');
const references = ref<IResourceDeleteCheckOutput[]>([]);

const hasMcpReferences = computed(() => references.value.length > 0);
const showWarningIcon = computed(() => mode === 'single' && hasMcpReferences.value);
const singleName = computed(() => resources[0]?.name ?? '');
const referencedIds = computed(() => new Set(references.value.map(item => item.resource_id)));
const safeResources = computed(() => resources.filter(item => !referencedIds.value.has(item.id)));
const riskResourceCount = computed(() => referencedIds.value.size);
const mcpRows = computed<IMcpTableRow[]>(() => references.value.map((item, index) => ({
  key: `${item.resource_id}-${item.mcp_server.id}-${item.stage.id}-${index}`,
  resource_name: item.resource_name,
  server_title: item.mcp_server.title,
  server_name: item.mcp_server.name,
  stage_name: item.stage.name,
  // 同一资源对应多条引用时，仅首行显示资源名称，呈现合并单元格效果
  show_resource_name: index === 0 || references.value[index - 1].resource_id !== item.resource_id,
})));

const dialogTitle = computed(() => mode === 'single'
  ? t('确定删除资源 {resourceName} ？', { resourceName: singleName.value })
  : t('确定删除以下 {count} 个资源？', { count: resources.length }));

const dialogWidth = computed(() => {
  if (mode === 'batch') {
    return 680;
  }
  return hasMcpReferences.value ? 520 : 480;
});

const canConfirm = computed(() => {
  if (loading.value) {
    return false;
  }
  if (!hasMcpReferences.value) {
    return true;
  }
  return mode === 'single'
    ? confirmInput.value === singleName.value
    : confirmInput.value === t('确认删除');
});

const resourceColumns = computed(() => [
  {
    label: t('资源名称'),
    field: 'name',
  },
  {
    label: t('请求路径'),
    field: 'path',
  },
]);

const singleMcpColumns = computed(() => [
  {
    label: 'MCP Server',
    render: ({ row }: { row?: IMcpTableRow }) => (
      <span class="mcp-server-link">{ `${row?.server_title}（${row?.server_name}）` }</span>
    ),
  },
  {
    label: t('所属环境'),
    render: ({ row }: { row?: IMcpTableRow }) => <bk-tag>{ row?.stage_name }</bk-tag>,
  },
]);

const riskColumns = computed(() => [
  {
    label: t('资源名称'),
    render: ({ row }: { row?: IMcpTableRow }) => (
      <span>{ row?.show_resource_name ? row.resource_name : '' }</span>
    ),
  },
  {
    label: 'MCP Server',
    render: ({ row }: { row?: IMcpTableRow }) => (
      <span class="mcp-server-link">{ `${row?.server_title}（${row?.server_name}）` }</span>
    ),
  },
  {
    label: t('所属环境'),
    render: ({ row }: { row?: IMcpTableRow }) => <bk-tag>{ row?.stage_name }</bk-tag>,
  },
]);

const fetchReferences = async () => {
  loading.value = true;
  confirmInput.value = '';
  references.value = [];
  try {
    references.value = await checkResourceDeleteMcpReferences(gatewayId, {
      ids: resources.map(item => item.id),
    });
  }
  catch {
    Message({
      message: t('操作失败，请稍后再试！'),
      theme: 'error',
      width: 'auto',
    });
    emit('update:isShow', false);
  }
  finally {
    loading.value = false;
  }
};

watch(() => isShow, (visible) => {
  if (visible) {
    void fetchReferences();
  }
}, { immediate: true });

const handleUpdateShow = (value: boolean) => {
  emit('update:isShow', value);
};

const handleClosed = () => {
  confirmInput.value = '';
  references.value = [];
};

const handleClose = () => {
  emit('update:isShow', false);
};

const handleConfirm = () => {
  if (!canConfirm.value) {
    return;
  }
  emit('confirm');
};
</script>

<style lang="scss" scoped>
.dialog-header-content {
  .warning-icon {
    display: flex;
    justify-content: center;
    margin-bottom: 24px;
  }
}

.resource-delete-confirm {
  font-size: var(--ag-font-size-base);
  color: var(--ag-text-secondary);

  .simple-tip,
  .notice-box {
    padding: 12px 16px;
    line-height: 22px;
    background: var(--ag-bg-page);
    border-radius: var(--ag-radius-sm);
  }

  .danger-text {
    color: var(--ag-color-danger);
  }

  .notice-box {
    margin-bottom: 16px;
  }

  .section-title {
    margin-bottom: 8px;
    font-size: var(--ag-font-size-base);
    font-weight: 700;
    color: var(--ag-text-primary);
  }

  .section-desc {
    margin-bottom: 8px;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-secondary);
  }

  :deep(.mcp-server-link) {
    color: var(--ag-color-primary);
  }
}
</style>
