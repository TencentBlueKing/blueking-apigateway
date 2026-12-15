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
  <!-- 下载 dialog -->
  <BkDialog
    :is-show="isShow"
    width="600"
    :title="config.title"
    theme="primary"
    quick-close
    :is-loading="config.loading"
    @confirm="handleConfirm"
    @closed="isShow = false"
  >
    <BkForm
      ref="formRef"
      :model="params"
      :rules="rules"
      label-position="left"
      label-width="100"
    >
      <BkFormItem :label="t('下载内容')">
        <BkRadioGroup
          v-model="config.docType"
          @change="params.file_type = ''"
        >
          <BkRadio label="resource">
            {{ t('资源配置') }}
          </BkRadio>
          <BkRadio label="docs">
            {{ t('资源文档') }}
          </BkRadio>
        </BkRadioGroup>
      </BkFormItem>
      <BkFormItem
        v-if="config.docType === 'resource'"
        property="file_type"
        :label="t('下载格式')"
      >
        <BkRadioGroup v-model="params.file_type">
          <BkRadio label="yaml">
            {{ t('YAML格式') }}
          </BkRadio>
          <BkRadio label="json">
            {{ t('JSON格式') }}
          </BkRadio>
        </BkRadioGroup>
      </BkFormItem>
      <BkFormItem
        v-else
        property="file_type"
        :label="t('下载格式')"
      >
        <BkRadioGroup v-model="params.file_type">
          <BkRadio label="zip">
            Zip
          </BkRadio>
          <BkRadio label="tgz">
            Tgz
          </BkRadio>
        </BkRadioGroup>
      </BkFormItem>
    </BkForm>
  </BkDialog>
</template>

<script setup lang="ts">
import { type IDialog } from '@/types/common';
import { Message } from 'bkui-vue';
import { exportDocs } from '@/services/source/gateway/resource-doc';
import { exportResources } from '@/services/source/gateway/resource';
import { getRequestErrorMessage } from '@/utils/error';
import { useRouteParams } from '@vueuse/router';

const isShow = defineModel<boolean>({
  required: true,
  default: false,
});

const { t } = useI18n();
const gatewayId = useRouteParams('id', 0, { transform: Number });

interface IExportDialog extends Partial<IDialog> { docType: string }

// 下载参数
const params = reactive({
  export_type: 'all',
  file_type: 'yaml',
});

// 下载dialog
const config: IExportDialog = reactive({
  title: t('请选择下载的格式'),
  loading: false,
  docType: 'resource',
});

const formRef = useTemplateRef('formRef');
const rules = {
  file_type: [
    {
      required: true,
      message: t('请选择下载的格式'),
      trigger: 'change',
    },
  ],
};

// 下载
const handleConfirm = async () => {
  await formRef.value?.validate();
  config.loading = true;
  try {
    const fetchMethod = config.docType === 'resource' ? exportResources : exportDocs;
    await fetchMethod(gatewayId.value, params);
    Message({
      message: t('下载成功'),
      theme: 'success',
      width: 'auto',
    });
    isShow.value = false;
  }
  catch (err: unknown) {
    Message({
      message: await getRequestErrorMessage(err, t('下载出错，请重试')),
      theme: 'error',
      width: 'auto',
    });
  }
  finally {
    config.loading = false;
  }
};
</script>
