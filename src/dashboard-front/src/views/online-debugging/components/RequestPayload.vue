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
  <BkTab
    v-model:active="active"
    type="unborder-card"
    class="payload-tab"
  >
    <BkTabPanel
      label="Body"
      name="Body"
    >
      <template #label>
        <div
          class="tab-label"
          :class="[active?.includes('Body') ? 'active' : '']"
        >
          <span class="title">Body</span>
          <span class="count">{{ bodyData?.list?.length || 0 }}</span>
        </div>
      </template>
      <PayloadBody
        ref="payloadBodyRef"
        :raw-payload="schema.rawPayload"
        @change="handleBodyChange"
      />
    </BkTabPanel>
    <BkTabPanel
      label="Params"
      name="Params"
    >
      <template #label>
        <div
          class="tab-label"
          :class="[active?.includes('Params') ? 'active' : '']"
        >
          <span class="title">Params</span>
          <span class="count">{{ queryList?.length }}</span>
        </div>
      </template>
      <PayloadParams
        ref="payloadParamsRef"
        :query-payload="schema.queryPayload"
        :path-payload="schema.pathPayload"
        :priority-path="schema.priorityPath"
        @query-change="queryChange"
      />
    </BkTabPanel>
    <BkTabPanel
      label="Headers"
      name="Headers"
    >
      <template #label>
        <div
          class="tab-label"
          :class="[active?.includes('Headers') ? 'active' : '']"
        >
          <span class="title">Headers</span>
          <span class="count">{{ headersList?.length }}</span>
        </div>
      </template>
      <PayloadHeaders
        ref="payloadHeadersRef"
        :headers-payload="schema.headersPayload"
        @change="headersChange"
      />
    </BkTabPanel>
  </BkTab>
</template>

<script lang="ts" setup>
import PayloadBody from './PayloadBody.vue';
import PayloadParams from './PayloadParams.vue';
import PayloadHeaders from './PayloadHeaders.vue';
import type { IDebugPayloadSchema, IEditTableRow } from '@/views/online-debugging/types';

interface IProps {
  tab?: string
  schema?: IDebugPayloadSchema
}

const {
  tab = 'Params',
  schema = {} as IDebugPayloadSchema,
} = defineProps<IProps>();

const emit = defineEmits<{ 'active-change': [tab: string] }>();

const active = ref<string>(tab);
const payloadBodyRef = useTemplateRef('payloadBodyRef');
const payloadParamsRef = useTemplateRef('payloadParamsRef');
const payloadHeadersRef = useTemplateRef('payloadHeadersRef');

watch(
  () => tab,
  (value: string) => {
    active.value = value;
  },
);

watch(
  active,
  (value: string) => {
    emit('active-change', value);
  },
  { immediate: true },
);

const validate = async () => {
  const bodyValidate = await payloadBodyRef.value?.validate();
  const paramsValidate = await payloadParamsRef.value?.validate();
  const headersValidate = await payloadHeadersRef.value?.validate();

  if (bodyValidate && paramsValidate && headersValidate) {
    return true;
  }
  return false;
};

const getData = (expectedSchema: IDebugPayloadSchema) => {
  // 等待新草稿传给编辑器后，才读取该资源的表单。
  if (schema !== expectedSchema) return;

  return {
    body: payloadBodyRef.value?.getData(),
    params: payloadParamsRef.value?.getData(),
    headers: payloadHeadersRef.value?.getData(),
  };
};

const headersList = ref<IEditTableRow[]>([]);
const headersChange = (list: IEditTableRow[]) => {
  headersList.value = list;
};

const queryList = ref<IEditTableRow[]>([]);
const queryChange = (list: IEditTableRow[]) => {
  queryList.value = list;
};

const bodyData = ref<{
  list?: unknown[]
  [key: string]: unknown
}>({});
const handleBodyChange = (data: {
  list?: unknown[]
  [key: string]: unknown
}) => {
  bodyData.value = data;
};

defineExpose({
  validate,
  getData,
});

</script>

<style lang="scss" scoped>
.payload-tab {
  height: 100%;

  :deep(.bk-tab-content) {
    padding: 12px 24px 12px 0;
  }

  .tab-label {
    .title {
      margin-right: 4px;
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-regular);
    }

    .count {
      padding: 0 8px;
      font-size: var(--ag-font-size-xs);
      color: var(--ag-text-muted);
      background: var(--ag-bg-hover);
      border-radius: var(--ag-radius-lg);
    }

    &.active {
      .title {
        color: var(--ag-color-primary);
      }

      .count {
        color: var(--ag-color-primary);
        background: var(--ag-color-primary-light);
      }
    }
  }
}
</style>
