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
  <!--  sdk内容展示  -->
  <div class="data-box wrapper">
    <div class="row-item mb-10px">
      <div class="key">
        <span class="column-key"> {{ t('SDK包名称') }}: </span>
      </div>
      <div class="value">
        <BkOverflowTitle
          :key="sdkName"
          type="tips"
          resizeable
        >
          {{ sdkName }}
        </BkOverflowTitle>
      </div>
    </div>
    <div
      v-if="sdkDescription"
      class="row-item mb-10px"
    >
      <div class="key">
        <span class="column-key"> {{ t('SDK描述') }}: </span>
      </div>
      <div class="value">
        <BkOverflowTitle
          :key="sdkDescription"
          type="tips"
          resizeable
        >
          {{ sdkDescription }}
        </BkOverflowTitle>
      </div>
    </div>
    <div class="row-item mb-10px">
      <div class="key">
        <span class="column-key"> {{ t('SDK版本') }}: </span>
      </div>
      <div class="value">
        <BkOverflowTitle
          :key="sdkVersion"
          type="tips"
          resizeable
        >
          {{ sdkVersion }}
        </BkOverflowTitle>
      </div>
    </div>

    <div class="row-item mb-10px">
      <div class="key">
        <span class="column-key"> {{ t('SDK地址') }}: </span>
      </div>
      <div class="value">
        <BkPopover
          placement="top"
          width="600"
          :disabled="!sdk?.url && !sdk?.sdk_download_url"
        >
          <main class="column-value ">
            {{ sdk?.url || sdk?.sdk_download_url || '--' }}
          </main>
          <template #content>
            <div class="break-all whitespace-normal">
              {{ sdk?.url || sdk?.sdk_download_url }}
            </div>
          </template>
        </BkPopover>
      </div>
      <aside class="suffix">
        <i
          v-if="sdk?.url || sdk?.sdk_download_url"
          v-bk-tooltips="t('复制')"
          class="icon-hover apigateway-icon icon-ag-copy ag-doc-icon"
          @click="copy((sdk?.url || sdk?.sdk_download_url) ?? '')"
        />
        <i
          v-if="sdk?.url || sdk?.sdk_download_url"
          v-bk-tooltips="t('下载')"
          class="ag-doc-icon icon-hover apigateway-icon icon-ag-download-line"
          @click="handleDownload"
        />
      </aside>
    </div>

    <div class="row-item mb-10px">
      <div class="key">
        <span class="column-key"> {{ t('安装') }}: </span>
      </div>
      <div class="value">
        <BkPopover
          v-if="sdk?.install_command || sdk?.sdk_install_command"
          placement="top"
          width="600"
        >
          <main class="column-value ">
            {{ sdk?.install_command || sdk?.sdk_install_command }}
          </main>
          <template #content>
            <div class="break-all whitespace-normal">
              {{ sdk?.install_command || sdk?.sdk_install_command }}
            </div>
          </template>
        </BkPopover>
        <span v-else>--</span>
      </div>
      <aside class="suffix">
        <i
          v-if="sdk?.install_command || sdk?.sdk_install_command"
          v-bk-tooltips="t('复制')"
          class="ag-doc-icon icon-hover apigateway-icon icon-ag-copy"
          @click="() => copy((sdk?.install_command || sdk?.sdk_install_command) ?? '')"
        />
      </aside>
    </div>

    <template v-if="isApigw && doc">
      <div class="row-item mb-10px">
        <div class="key">
          <span class="column-key">
            {{ t('资源版本') }}
            <HelpFill
              v-bk-tooltips="t('该SDK关联的API资源版本')"
              class="ml-4px! text-16px!"
            />
            :
          </span>
        </div>
        <div class="value">
          <span
            v-bk-tooltips="{ content: doc.resource_version ?? '--', placement: 'top', allowHTML: false }"
            class="column-value"
          >
            {{ doc.resource_version ?? '--' }}
          </span>
        </div>
      </div>

      <div
        v-if="doc.stage?.name"
        class="row-item mb-10px"
      >
        <div class="key">
          <span class="column-key">
            {{ t('版本已发环境') }}:
          </span>
        </div>
        <div class="value">
          <span
            v-bk-tooltips="{ content: doc.stage?.name ?? '', placement: 'top' }"
            class="column-value"
          >{{ doc.stage?.name || '--' }}</span>
        </div>
      </div>
    </template>
  </div>
</template>

<script lang="ts" setup>
import { openExternalLink } from '@/utils/safe-open';
import { copy } from '@/utils/copy';
import { HelpFill } from 'bkui-vue/lib/icon';
import type { IDocsEsbBoardsSdksListResponse } from '@/services/types/docs/esb.ts';
import type { IDocsGatewaySDK, IDocsGatewaysSdksListResponse } from '@/services/types/docs/gateway.ts';

// 展示层同时兼容网关 SDK 与组件 SDK 的字段命名。
export interface ISdk extends Partial<IDocsGatewaySDK>, Partial<IDocsEsbBoardsSdksListResponse> {}

export interface ISdkDoc {
  resource_version: IDocsGatewaysSdksListResponse['resource_version'] | string
  stage?: IDocsGatewaysSdksListResponse['stage']
}

interface IProps {
  isApigw?: boolean
  sdk?: ISdk | null
  doc?: ISdkDoc | null
}

const {
  isApigw = false,
  sdk = null,
  doc = null,
} = defineProps<IProps>();

const { t } = useI18n();

const sdkName = computed(() => sdk?.name || sdk?.sdk_name || '--');
const sdkDescription = computed(() => sdk?.sdk_description ?? '');
const sdkVersion = computed(() => sdk?.version || sdk?.sdk_version_number || '--');

const handleDownload = () => {
  const url = sdk?.url || sdk?.sdk_download_url;
  if (url) {
    openExternalLink(url);
  }
};
</script>

<style lang="scss" scoped>
.data-box {
  padding: 12px 16px;
  background: var(--ag-bg-subtle);

  .row-item {
    display: flex;

    .key {
      flex-shrink: 0;
      width: 90px;
      padding-right: 10px;
      text-align: right;
    }

    .value {
      width: calc(100% - 140px);
    }

    .suffix {
      display: flex;
      flex-shrink: 0;
      align-items: center;
      width: 50px;
      padding-left: 4px;
    }
  }
}

.column-key {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  font-size: var(--ag-font-size-base);
  line-height: 22px;
  color: var(--ag-text-regular);
}

.column-value {
  display: -webkit-box;
  overflow: hidden;
  -webkit-line-clamp: 1;
  line-clamp: 1;
  word-break: break-all;
  -webkit-box-orient: vertical;
}

.ag-doc-icon {
  margin-right: 5px;
  font-size: var(--ag-font-size-md);
  color: var(--ag-text-muted);
  cursor: pointer;
}

.icon-hover:hover {
  color: var(--ag-color-primary);
}
</style>
