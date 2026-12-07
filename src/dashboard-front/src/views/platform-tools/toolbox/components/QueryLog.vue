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
        class="header-input"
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

        <div class="body-copy-btn">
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
            <span class="copy-text">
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
                    class="respond"
                  >
                    <!-- <info-line class="respond-icon" /> -->
                    <span>{{ t('状态码为 200 时不记录响应正文') }}</span>
                  </span>
                  <span v-else>
                    {{ formatValue(details.result[field], field) }}
                  </span>

                  <span
                    v-if="details.result[field]"
                    class="opt-btns"
                  >
                    <AgIcon
                      v-bk-tooltips="t('复制')"
                      class="opt-copy"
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
          class="empty-wrapper"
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
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';
import { queryAccessLogByRequestId } from '@/services/source/platform/toolbox';
import type { IRequestLogDetailOutput } from '@/services/types/gateway/access-log.ts';
import dayjs from 'dayjs';
import { useGateway } from '@/stores';

interface IQueryLogDetails {
  fields: IRequestLogDetailOutput['fields']
  result: Record<string, unknown> & {
    request_id?: string
    status?: string | number
  }
}

const route = useRoute();
const { t } = useI18n();
const gatewayStore = useGateway();

const isDataLoading = ref<boolean>(false);
const requestId = ref<string>('');
const details = ref<IQueryLogDetails>({
  fields: [],
  result: {},
});
const tableEmptyConf = ref<{
  emptyType: 'error' | 'empty' | 'search-empty' | 'searchEmpty' | undefined
  isAbnormal: boolean
}>({
  emptyType: undefined,
  isAbnormal: false,
});

const isAIGateway = computed(() => gatewayStore.isAIGateway);

const isEmpty = computed(() => {
  return !Object.keys(details.value.result)?.length;
});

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
  details.value = {
    fields: [],
    result: {},
  };
  updateTableEmptyConfig();
};

const getDetailData = async () => {
  if (!requestId.value) {
    handleClear();
    return;
  }

  isDataLoading.value = true;

  try {
    const res = await queryAccessLogByRequestId(requestId.value);
    details.value.result = (res.results?.[0] as unknown as IQueryLogDetails['result']) || {};
    details.value.fields = res.fields ?? [];
  }
  catch (error) {
    console.error(error);
    details.value = {
      fields: [],
      result: {},
    };
  }
  finally {
    isDataLoading.value = false;
    updateTableEmptyConfig();
  }
};

const refreshData = () => {
  handleClear();
};

const updateTableEmptyConfig = () => {
  if (requestId.value) {
    tableEmptyConf.value.emptyType = 'searchEmpty';
    return;
  }
  tableEmptyConf.value.emptyType = undefined;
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

  try {
    const link = `${window.location.href}/?request_id=${request_id}`;
    copyToClipboard(link || '');
  }
  catch (e) {
    console.error(e);
  }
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

    .header-input {
      width: 640px;
      margin-right: 8px;
    }
  }

  .query-log-body {
    padding: 0 76px 26px 68px;

    .body-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 12px;

      .body-title {
        font-size: 14px;
        font-weight: bold;
        line-height: 22px;
        color: #4D4F56;
      }

      .body-copy-btn {
        font-size: 12px;

        .copy-text {
          margin-left: 2px;
        }
      }
    }

    .body-content {
      height: calc(100vh - 276px);
      padding: 24px;
      overflow-y: auto;
      border: 1px solid #DCDEE5;
      box-sizing: border-box;
    }
  }

  .empty-wrapper {
    padding-top: 126px;

    .exception-part {

      :deep(.bk-exception-img) {
        width: 220px;
        height: 112px;
      }

      :deep(.bk-exception-title) {
        margin-top: -8px;
        font-size: 14px;
        color: #4D4F56;
      }

      :deep(.bk-exception-description) {
        font-size: 12px;
        color: #979BA5;
      }
    }
  }
}

.details {
  position: relative;
  font-size: 12px;
  background-color: #fff;

  .item {
    display: flex;
    align-items: center;
    margin-bottom: 8px;

    .label {
      position: relative;
      width: 212px;
      margin-right: 12px;
      font-size: 12px;
      color: #63656E;
      text-align: right;
      flex: none;

      .fields {
        color: #979BA5;

        .fields-main {
          cursor: pointer;

          &:hover {
            background-color: #f0f1f5;
          }
        }
      }

      .copy-btn {
        position: absolute;
        top: 4px;
        right: -18px;
        font-size: 12px;
        color: #c4c6cc;
        cursor: pointer;

        &:hover {
          color: #3a84ff;
        }
      }
    }

    .value {
      display: flex;
      width: calc(100% - 400px);
      font-family: "Courier New", Courier, monospace;
      line-height: 20px;
      color: #313238;
      word-break: break-word;
      white-space: pre-wrap;
      flex: none;
      align-items: center;

      .respond {
        display: flex;
        font-size: 12px;
        color: #FF9C01;
        align-items: center;

        .respond-icon {
          margin-top: -2px;
          margin-right: 4px;
        }
      }

      .opt-btns {
        padding-top: 3px;
        margin-left: 10px;
        font-size: 16px;
        color: #979BA5;

        &:hover {
          color: #1768EF;
        }

        .opt-copy {
          font-size: 14px;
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
