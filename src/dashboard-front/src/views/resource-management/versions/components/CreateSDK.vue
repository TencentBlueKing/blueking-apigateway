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
  <div>
    <BkDialog
      :is-show="dialogConfig.isShow"
      :title="dialogConfig.title"
      :is-loading="dialogConfig.loading"
      theme="primary"
      quick-close
      width="600"
      class="dialog-scroll-y"
      @closed="handleClosed"
      @confirm="handleCreate"
    >
      <BkAlert
        theme="info"
        class="mb-15px"
        :title="t('SDK 包含所有资源，生成后会上传到 pypi 源或 bkrepo')"
      />
      <BkForm
        ref="baseInfoRef"
        form-type="vertical"
        :model="formData"
        :rules="rules"
      >
        <BkFormItem
          :label="t('资源版本')"
          property="resource_version_id"
          required
        >
          <BkSelect v-model="formData.resource_version_id">
            <BkOption
              v-for="item in versionOpts"
              :key="item.id"
              :value="item.id"
              :label="item.version"
            />
          </BkSelect>
        </BkFormItem>
        <BkFormItem
          :label="t('SDK 版本号')"
          required
          property="version"
        >
          <BkInput
            v-model="formData.version"
            :placeholder="t('请输入 SDK 版本号')"
            clearable
          />
        </BkFormItem>
        <BkFormItem
          :label="t('生成语言')"
          required
          property="language"
        >
          <SdkLanguageSelector v-model="formData.language" />
        </BkFormItem>
      </BkForm>
    </BkDialog>
  </div>
</template>

<script setup lang="ts">
import { type IDialog } from '@/types/common';
import { createSDK } from '@/services/source/gateway/sdk';
import { getVersionList } from '@/services/source/gateway/resource-version';
import type { IVersionItem } from '@/types/resource-version';
import { Message } from 'bkui-vue';
import SdkLanguageSelector from './SdkLanguageSelector.vue';

interface ICreateDialog {
  resource_version_id: number | string
  version: string
  language: string
}

interface IProps {
  versionList?: IVersionItem[]
  resourceVersionId?: string
}

const {
  versionList = [],
  resourceVersionId = '',
} = defineProps<IProps>();

const emit = defineEmits<{ done: [void] }>();

const { t } = useI18n();
const route = useRoute();

// 网关id
const apigwId = computed(() => +route.params.id);

const baseInfoRef = useTemplateRef('baseInfoRef');
// 版本列表
const versionOpts = ref<IVersionItem[]>([]);

// 导出dialog
const dialogConfig: IDialog = reactive({
  isShow: false,
  title: t('生成 SDK'),
  loading: false,
});

// 提交表单
const formData: ICreateDialog = reactive({
  resource_version_id: '',
  version: '',
  language: 'python',
});

// 正则校验
const rules = {
  resource_version_id: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'change',
    },
  ],
  version: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'blur',
    },
  ],
  language: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'change',
    },
  ],
};

// 获取版本列表
const getResourceVersions = async () => {
  const query = {
    offset: 0,
    limit: 1000,
  };
  const res = await getVersionList(apigwId.value, query);
  versionOpts.value = res.results as unknown as IVersionItem[];
};

watch(
  () => [resourceVersionId, versionList, dialogConfig.isShow] as const,
  ([rawId, opts, show]) => {
    if (show) {
      if (rawId && opts) {
        const id = Number(rawId);
        versionOpts.value = opts;
        formData.resource_version_id = id;
        formData.version = opts?.filter(item => item.id === id)[0]?.version ?? '';
      }
      else {
        getResourceVersions();
      }
    }
    else {
      setTimeout(() => {
        formData.resource_version_id = '';
        formData.version = '';
        formData.language = 'python';
      }, 500);
    }
  },
  { immediate: true },
);

// 生成sdk
const handleCreate = async () => {
  try {
    await baseInfoRef.value?.validate();
    dialogConfig.loading = true;

    await createSDK(apigwId.value, {
      ...formData,
      resource_version_id: Number(formData.resource_version_id),
    });

    Message({
      message: t('创建成功'),
      theme: 'success',
    });
    handleClosed();
    setTimeout(() => {
      emit('done');
    }, 300);
  }
  finally {
    dialogConfig.loading = false;
  }
};

const handleClosed = () => {
  dialogConfig.isShow = false;
  baseInfoRef.value?.clearValidate();
};

// 显示弹窗
const showCreateSdk = () => {
  dialogConfig.isShow = true;
};

defineExpose({ showCreateSdk });
</script>

<style lang="scss" scoped>

:deep(.bk-button-group) {
  display: flex;
}

</style>
