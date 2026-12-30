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
  <div class="query-log">
    <div class="page-header">
      <BkInput
        v-model.trim="requestId"
        class="w-640px mr-8px"
        clearable
        :placeholder="t('请输入 X-Bkapi-Request-ID 进行查询')"
        @enter="getDetailData"
        @clear="handleClear"
      />

      <BkButton
        theme="primary"
        @click="getDetailData"
      >
        {{ t('查询') }}
      </BkButton>
    </div>

    <div class="query-log-body">
      <div class="body-header">
        <div class="body-title">
          {{ t('查询结果') }}
        </div>

        <div class="text-12px">
          <BkButton
            v-show="!isEmpty"
            theme="primary"
            text
            @click="() => handleClickCopyLink(details.result)"
          >
            <AgIcon
              class="icon"
              name="copy-shape"
            />
            <span class="ml-2px">
              {{ t('复制日志链接') }}
            </span>
          </BkButton>
        </div>
      </div>

      <BkLoading
        :loading="isDataLoading"
        color="#fafbfd"
        :opacity="1"
      >
        <div
          v-show="!isEmpty"
          class="body-content"
        >
          <dl class="details">
            <template v-for="({ label, field }, index) in details.fields">
              <div
                v-if="field !== 'llm_summary' || (field === 'llm_summary' && isAIGateway)"
                :key="index"
                class="item"
              >
                <dt class="label">
                  {{ label }}
                  <span class="fields">
                    ( <span
                      v-bk-tooltips="t('复制')"
                      class="fields-main"
                      @click.stop="copyToClipboard(field)"
                    >
                      {{ field }}
                    </span> ) :
                  </span>
                </dt>
                <dd class="value">
                  <span
                    v-if="field === 'response_body' && details.result?.status === '200'"
                    class="response-status"
                  >
                    <!-- <info-line class="respond-icon" /> -->
                    <span>{{ t('状态码为 200 时不记录响应正文') }}</span>
                  </span>
                  <span v-else>
                    {{ formatValue(details.result[field], field) }}
                  </span>

                  <span
                    v-if="details.result[field]"
                    class="action-btns"
                  >
                    <AgIcon
                      v-bk-tooltips="t('复制')"
                      class="text-14px"
                      name="copy-shape"
                      @click="() => handleRowCopy(field, details.result)"
                    />
                  </span>
                </dd>
              </div>
            </template>
          </dl>
        </div>

        <div
          v-show="isEmpty"
          class="pt-126px"
        >
          <AgTableEmpty
            :empty-type="tableEmptyConf.emptyType"
            :abnormal="tableEmptyConf.isAbnormal"
            @refresh="refreshData"
            @clear-filter="refreshData"
          />
        </div>
      </BkLoading>
    </div>
  </div>
</template>

<script lang="ts" setup>
import AgIcon from '@/components/base/ag-icon/Index.vue';
import { copy as copyToClipboard } from '@/utils/copy';
import { buildToolboxLink } from '@/utils/toolbox-link';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';
import { queryAccessLogByRequestId } from '@/services/source/platform/toolbox';
import type { IRequestLogDetailOutput } from '@/services/types/gateway/access-log.ts';
import dayjs from 'dayjs';
import { useGateway } from '@/stores/useGateway';

interface IQueryLogDetails {
  fields: IRequestLogDetailOutput['fields']
  result: Record<string, unknown> & {
    request_id?: string
    status?: string | number
  }
}

const route = useRoute();
const router = useRouter();
const { t } = useI18n();
const gatewayStore = useGateway();

const createEmptyDetails = (): IQueryLogDetails => ({
  fields: [],
  result: {},
});

const requestId = ref<string>('');
const tableEmptyConf = ref<{
  emptyType: 'error' | 'empty' | 'search-empty' | 'searchEmpty' | undefined
  isAbnormal: boolean
}>({
  emptyType: undefined,
  isAbnormal: false,
});

const {
  data: details,
  loading: isDataLoading,
  run: fetchDetailData,
  reset: resetDetailData,
} = useAgRequest(
  async (id: string): Promise<IQueryLogDetails> => {
    const res = await queryAccessLogByRequestId(id);
    return {
      result: (res.results?.[0] as unknown as IQueryLogDetails['result']) || {},
      fields: res.fields ?? [],
    };
  },
  {
    immediate: false,
    initialData: createEmptyDetails,
    onError: (error) => {
      console.error(error);
      details.value = createEmptyDetails();
    },
    onFinally: updateTableEmptyConfig,
  },
);

const isAIGateway = computed(() => gatewayStore.isAIGateway);

const isEmpty = computed(() => {
  return !Object.keys(details.value.result)?.length;
});

function updateTableEmptyConfig() {
  if (requestId.value) {
    tableEmptyConf.value.emptyType = 'searchEmpty';
    return;
  }
  tableEmptyConf.value.emptyType = undefined;
}

onMounted(() => {
  init();
});

const init = () => {
  const id = route.query.request_id as string;

  if (id) {
    requestId.value = id;
    getDetailData();
  }
};

const handleClear = () => {
  requestId.value = '';
  resetDetailData();
  updateTableEmptyConfig();
};

const getDetailData = () => {
  if (!requestId.value) {
    handleClear();
    return;
  }
  fetchDetailData(requestId.value);
};

const refreshData = () => {
  handleClear();
};

const formatValue = (value: unknown, field: string) => {
  if (value && ['timestamp'].includes(field)) {
    return dayjs.unix(Number(value)).format('YYYY-MM-DD HH:mm:ss ZZ');
  }
  if (field === 'llm_summary') {
    return JSON.stringify(value, null, 2);
  }
  return value || '--';
};

const handleRowCopy = (field: string, row: Record<string, unknown>) => {
  let copyStr = `${field}: ${row[field]}`;
  if (field === 'llm_summary') {
    copyStr = `${field}: ${JSON.stringify(row[field], null, 2)}`;
  }
  copyToClipboard(copyStr);
};

const handleClickCopyLink = ({ request_id }: { request_id?: string }) => {
  if (!request_id) {
    return;
  }
  copyToClipboard(buildToolboxLink(router, request_id));
};

</script>

<style lang="scss" scoped>
.query-log {
  padding-top: 36px;

  .page-header {
    display: flex;
    align-items: center;
    justify-content: center;
    margin-bottom: 24px;
  }

  .query-log-body {
    padding: 0 76px 26px 68px;

    .body-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 12px;

      .body-title {
        font-size: var(--ag-font-size-base);
        font-weight: bold;
        line-height: 22px;
        color: var(--ag-text-secondary);
      }
    }

    .body-content {
      box-sizing: border-box;
      height: calc(100vh - 276px);
      padding: 24px;
      overflow-y: auto;
      border: 1px solid var(--ag-border-color);
    }
  }
}

.details {
  position: relative;
  font-size: var(--ag-font-size-xs);
  background-color: var(--ag-bg-surface);

  .item {
    display: flex;
    align-items: center;
    margin-bottom: 8px;

    .label {
      position: relative;
      flex: none;
      width: 212px;
      margin-right: 12px;
      font-size: var(--ag-font-size-xs);
      color: var(--ag-text-regular);
      text-align: right;

      .fields {
        color: var(--ag-text-muted);

        .fields-main {
          cursor: pointer;

          &:hover {
            background-color: var(--ag-bg-hover);
          }
        }
      }
    }

    .value {
      display: flex;
      flex: none;
      align-items: center;
      width: calc(100% - 400px);
      font-family: var(--ag-font-family-mono);
      line-height: 20px;
      color: var(--ag-text-primary);
      overflow-wrap: break-word;
      white-space: pre-wrap;

      .response-status {
        display: flex;
        align-items: center;
        font-size: var(--ag-font-size-xs);
        color: var(--ag-color-warning);
      }

      .action-btns {
        padding-top: 3px;
        margin-left: 10px;
        font-size: var(--ag-font-size-md);
        color: var(--ag-text-muted);

        &:hover {
          color: var(--ag-color-primary-hover);
        }

        span {
          margin-right: -4px;
          cursor: pointer;
        }
      }
    }
  }
}
</style>
