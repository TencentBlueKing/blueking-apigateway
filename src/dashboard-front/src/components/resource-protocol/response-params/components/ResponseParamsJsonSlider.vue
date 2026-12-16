<!--
  TencentBlueKing is pleased to support the open source community by making
  蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
  Copyright (C) Tencent. All rights reserved.
  Licensed under the MIT License (the "License"); you may not use this file except
  in compliance with the License. You may obtain a copy of the License at

  http://opensource.org/licenses/MIT

  Unless required by applicable law or agreed to in writing, software distributed under
  the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
  either express or implied. See the License for the specific language governing permissions and
  limitations under the License.

  We undertake not to change the open source license (MIT license) applicable
  to the current version of the project delivered to anyone in the future.
-->

<template>
  <AgSideslider
    v-model="visible"
    :scrollbar="false"
    :title="t('通过 JSON 生成')"
    render-directive="if"
  >
    <div class="response-params-json-slider">
      <div class="response-params-json-slider__actions">
        <AgIconButton
          icon="upload"
          theme="primary"
          @click="handleImportJSON"
        >
          {{ t('导入 JSON') }}
        </AgIconButton>
      </div>

      <BkAlert
        class="response-params-json-slider__alert"
        theme="info"
        :title="t('请粘贴接口真实的响应体 JSON，或通过「导入 JSON」上传文件。内容可从接口文档、调试工具或实际调用结果中获取，系统将据此自动生成参数结构。')"
      />

      <div class="editor-layout">
        <header class="editor-toolbar">
          <span>{{ t('编辑 JSON') }}</span>
          <BkButton
            v-bk-tooltips="{ content: t('格式化') }"
            text
            @click="handleFormat"
          >
            <AgIcon
              name="geshihua"
              size="16"
            />
          </BkButton>
        </header>
        <main class="flex-1 min-h-0">
          <AgCodeEditor
            ref="editorRef"
            :minimap="false"
            :model-value="source"
            language="json"
          />
        </main>
      </div>
    </div>

    <template #footer>
      <div class="response-params-json-slider__footer">
        <BkButton
          class="w-88px mr-8px"
          theme="primary"
          @click="handleEditorConfirm"
        >
          {{ t('确定') }}
        </BkButton>
        <BkButton
          class="w-88px"
          @click="visible = false"
        >
          {{ t('取消') }}
        </BkButton>
      </div>
    </template>
  </AgSideslider>
</template>

<script lang="ts" setup>
import AgSideslider from '@/components/base/ag-sideslider/Index.vue';
import AgCodeEditor, { type AgCodeEditorInstance } from '@/components/base/ag-code-editor/async';
import { useFileSystemAccess } from '@vueuse/core';
import { Message } from 'bkui-vue';

interface IEmits {
  confirm: [json: unknown]
}

const visible = defineModel<boolean>({ default: false });

const source = defineModel<string>('source', { default: '{}' });

const emit = defineEmits<IEmits>();

const { t } = useI18n();

const editorRef = useTemplateRef<AgCodeEditorInstance>('editorRef');

const {
  data: importedJsonText,
  fileSize,
  open,
} = useFileSystemAccess({
  dataType: 'Text',
  types: [{
    accept: {
      'application/json': ['.json'],
      'text/plain': ['.txt'],
    },
    description: 'JSON',
  }],
});

watch(visible, async (value) => {
  if (!value) {
    return;
  }

  await nextTick();
  editorRef.value?.setValue(source.value);
});

/** 读取本地 JSON 文件，完成大小与内容检查后写入 Monaco 编辑器。 */
const handleImportJSON = async () => {
  await open();

  if (fileSize.value > 10 * 1024) {
    Message({
      message: t('文件大小超过 10KB'),
      theme: 'warning',
    });
    return;
  }

  if (typeof importedJsonText.value !== 'string' || !importedJsonText.value) {
    Message({
      message: t('请选择合法的 JSON'),
      theme: 'warning',
    });
    return;
  }

  source.value = importedJsonText.value;
  editorRef.value?.setValue(importedJsonText.value);
};

/** 解析编辑器内容并向父组件提交 JSON，格式错误时阻止关闭侧栏。 */
const handleEditorConfirm = () => {
  try {
    const editorValue = editorRef.value?.getValue() ?? source.value;
    source.value = editorValue;
    emit('confirm', JSON.parse(editorValue));
    visible.value = false;
  }
  catch {
    Message({
      message: t('请输入合法的 JSON'),
      theme: 'warning',
    });
  }
};

/** 调用 Monaco 的文档格式化能力整理当前 JSON。 */
const handleFormat = () => {
  editorRef.value?.handleFormat();
};
</script>

<style lang="scss" scoped>
.response-params-json-slider {
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  height: calc(100vh - 106px);
  min-height: 0;
  padding: 32px 40px 0;
  font-size: var(--ag-font-size-xs);

  &__actions {
    flex-shrink: 0;
    margin-bottom: 16px;
  }

  &__alert {
    flex-shrink: 0;
    margin-bottom: 12px;
    font-size: var(--ag-font-size-xs);
  }

  &__footer {
    padding-left: 40px;
  }
}

.editor-layout {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  background: #1e1e1e;
  border-radius: 3px;

  .editor-toolbar {
    position: relative;
    z-index: 6;
    display: flex;
    flex: 0 0 40px;
    align-items: center;
    justify-content: space-between;
    height: 40px;
    padding: 0 12px 0 20px;
    font-size: var(--ag-font-size-xs);
    color: #ccc;
    background: #2e2e2e;
    box-shadow: 0 2px 4px rgb(0 0 0 / 20%);

    :deep(.bk-button) {
      color: #999;

      &:hover {
        color: #ccc;
      }
    }
  }
}
</style>
