/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) 2026 Tencent. All rights reserved.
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
  <AgSideslider
    v-model="isShow"
    v-bind="$attrs"
    :width="960"
    :title="t('自定义使用指引')"
    :init-data="defaultFormData"
    @compare="handleCompare"
    @closed="handleCancel"
  >
    <template #default>
      <BkForm
        ref="formRef"
        :model="formData"
        :rules="rules"
      >
        <BkFormItem
          property="content"
          :label-width="0"
          class="mb-0! h-full markdown-guide-editor"
          required
        >
          <AgMarkdownEditor
            v-if="isShow"
            ref="markdownRef"
            v-model="formData.content"
            default-open="preview"
            toolbars-flag
            :tab-size="4"
            font-size="14"
            :subfield="isSubfield"
            :toolbars="customToolbars"
          />
        </BkFormItem>
      </BkForm>
    </template>
    <template #footer>
      <div class="flex p-l-40px">
        <BkButton
          theme="primary"
          class="min-w-88px"
          :loading="submitLoading"
          @click="handleConfirm"
        >
          {{ t('确认') }}
        </BkButton>
        <BkButton
          class="min-w-88px m-l-8px"
          @click="handleCancel"
        >
          {{ t('取消') }}
        </BkButton>
      </div>
    </template>
  </AgSideslider>
</template>

<script setup lang="ts">
import { cloneDeep } from 'lodash-es';
import { Form, Message } from 'bkui-vue';
import AgMarkdownEditor, {
  type IMarkdownEditorInstance,
  type IMarkdownEditorToolbars,
} from '@/components/base/ag-markdown-editor';
import type { IFormMethod } from '@/types/common';
import {
  addCustomServerGuideDoc,
  updateCustomServerGuideDoc,
} from '@/services/source/gateway/mcp-server/server';
import AgSideslider from '@/components/base/ag-sideslider/Index.vue';

interface IProps {
  gatewayId?: number
  guideType?: string
  markdownText?: string
}

const isShow = defineModel<boolean>('isShow', { default: false });

const {
  gatewayId = 0,
  guideType = '',
  markdownText = '',
} = defineProps<IProps>();

const emit = defineEmits<{ confirm: [content: string] }>();

enum GuideType {
  ADD = 'add',
  CUSTOM = 'CUSTOM',
}

const route = useRoute();
const { t } = useI18n();

const formRef = useTemplateRef<InstanceType<typeof Form> & IFormMethod>('formRef');
const markdownRef = useTemplateRef<IMarkdownEditorInstance>('markdownRef');
const isSubfield = ref(true);
const defaultFormData = ref({ content: '' });
// 仅作为抽屉内部表单状态使用，避免未绑定父 v-model 时 defineModel(Object) 丢失深层响应式
const formData = ref({ content: '' });
const serverId = computed(() => Number(route.params.serverId));

const {
  loading: submitLoading,
  run: submitGuideDoc,
} = useAgRequest(
  async (payload: { content: string }, isAdd: boolean) => {
    if (isAdd) {
      await addCustomServerGuideDoc(gatewayId, serverId.value, payload);
    }
    else {
      await updateCustomServerGuideDoc(gatewayId, serverId.value, payload);
    }
    return {
      content: payload.content,
      isAdd,
    };
  },
  {
    immediate: false,
    concurrency: 'drop',
    onSuccess: ({ content, isAdd }) => {
      Message({
        message: isAdd ? t('新增成功') : t('编辑成功'),
        theme: 'success',
      });
      handleCancel();
      emit('confirm', content ?? '');
    },
  },
);

const rules = reactive({
  content: [
    {
      required: true,
      message: t('请填写自定义使用指引'),
      trigger: 'change',
    },
  ],
});

// 自定义工具栏配置
const customToolbars: IMarkdownEditorToolbars = {
  bold: true,
  italic: true,
  header: true,
  underline: true,
  strikethrough: true,
  mark: true,
  quote: true,
  ol: true,
  ul: true,
  link: true,
  image: true,
  table: true,
  fullscreen: true,
  subfield: true,
  preview: true,
  code: true,
  undo: true,
  redo: true,
};

function setFormData({ content }: { content: string }) {
  [defaultFormData.value, formData.value] = [cloneDeep({ content }), cloneDeep({ content })];
}

watch(() => markdownText, (newVal: string) => {
  setFormData({ content: newVal });
}, { immediate: true });

const handleCompare = (callback: (data: object) => void) => {
  callback(cloneDeep(formData.value));
};

const handleConfirm = async () => {
  if (submitLoading.value) {
    return;
  }
  try {
    await formRef.value?.validate();
  }
  catch {
    return;
  }
  submitGuideDoc({ content: formData.value.content }, GuideType.ADD === guideType);
};

function handleCancel() {
  nextTick(() => {
    markdownRef.value?.exitFullscreen();
    setFormData(defaultFormData.value);
    formRef.value?.clearValidate();
    isShow.value = false;
  });
}
</script>

<style lang="scss" scoped>
.markdown-guide-editor {
  height: calc(100vh - 124px);
  margin-right: 24px;
  margin-left: 40px;

  :deep(.bk-form-content) {
    height: 100%;
  }

  &.is-error {
    :deep(.ag-md-editor) {
      height: calc(100% - 22px);
    }
  }
}
</style>
