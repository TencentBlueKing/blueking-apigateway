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
  <div class="response-params">
    <!-- 只读且没有响应定义时展示统一空态，否则展示响应卡片列表。 -->
    <div
      v-if="readonly && !responseList.length"
      class="response-params__empty"
    >
      {{ t('暂无数据') }}
    </div>

    <div
      v-else
      class="response-params__list"
    >
      <!-- 每个状态码对应一张可折叠卡片，内部维护各自的响应字段树。 -->
      <section
        v-for="response in responseList"
        :key="response.id"
        class="response-card"
        :class="{ 'is-collapsed': !response.expanded }"
      >
        <div
          class="response-card__header"
          @click="response.expanded = !response.expanded"
        >
          <AngleUpFill
            class="response-card__arrow"
            :class="{ 'is-collapsed': !response.expanded }"
          />

          <!-- 状态码编辑时使用输入框，非编辑态展示已确认的状态码。 -->
          <div
            v-if="editingResponseId === response.id"
            class="response-card__code-editor"
            @click.stop
          >
            <BkInput
              v-model="codeDraft"
              :class="{ 'is-error': Boolean(validationErrors[response.id]) }"
              :placeholder="t('请输入 HTTP 状态码或 default，按 Enter 确认')"
              @blur="() => cancelCodeEdit(response)"
              @enter="() => finishCodeEdit(response)"
              @input="() => clearValidationError(response.id)"
            />
            <!-- 阻止按下时输入框失焦，避免先触发失焦取消导致按钮点击失效。 -->
            <div
              class="response-card__code-actions"
              @mousedown.prevent
            >
              <BkButton
                v-bk-tooltips="{ content: t('保存') }"
                class="save-button"
                text
                @click="() => finishCodeEdit(response)"
              >
                <AgIcon
                  name="check-1"
                  size="24"
                />
              </BkButton>
              <BkButton
                v-bk-tooltips="{ content: t('取消') }"
                text
                @click="() => cancelCodeEdit(response)"
              >
                <AgIcon
                  name="icon-close"
                  size="24"
                />
              </BkButton>
            </div>
          </div>
          <template v-else>
            <div
              class="response-card__code"
              :class="{ 'is-error': validationErrors[response.id] }"
            >
              {{ response.code || '--' }}
            </div>
            <!-- 只读模式隐藏状态码编辑入口。 -->
            <div
              v-if="!readonly"
              class="response-card__code-actions"
              @click.stop
            >
              <BkButton
                v-bk-tooltips="{ content: t('编辑') }"
                text
                @click="() => startCodeEdit(response)"
              >
                <AgIcon
                  name="edit-line"
                  size="15"
                />
              </BkButton>
            </div>
          </template>

          <span class="response-card__label">
            {{ t('状态码') }}
          </span>

          <AgIcon
            v-if="validationErrors[response.id]"
            v-bk-tooltips="{ content: validationErrors[response.id] }"
            class="response-card__error"
            name="exclamation-circle-fill"
            size="14"
          />

          <!-- 只读模式隐藏响应删除操作。 -->
          <div
            v-if="!readonly"
            class="response-card__actions"
            @click.stop
          >
            <BkButton
              v-bk-tooltips="{ content: t('删除') }"
              class="delete-button"
              text
              @click="() => deleteResponse(response)"
            >
              <AgIcon
                name="delet"
                size="15"
              />
            </BkButton>
          </div>
        </div>

        <div
          v-show="response.expanded"
          class="response-card__content"
        >
          <!-- 编辑态展示固定 Content-Type 和当前响应的 JSON 生成入口。 -->
          <div
            v-if="!readonly"
            class="response-card__toolbar"
          >
            <div class="response-card__media-type">
              <span>Content-Type: </span>
              <span class="response-card__media-type-value">
                application/json
              </span>
            </div>
            <AgIconButton
              theme="primary"
              @click="() => openJsonEditor(response)"
            >
              {{ t('通过 JSON 生成') }}
            </AgIconButton>
          </div>

          <!-- 响应字段树在查看态和编辑态共用同一张原生表格。 -->
          <ResponseParameterTable
            v-model="response.root"
            :errors="validationErrors"
            :readonly="readonly"
            @clear-error="clearValidationError"
          />
        </div>
      </section>
    </div>

    <!-- 仅编辑态允许新增状态码响应。 -->
    <BkButton
      v-if="!readonly"
      class="add-response-button"
      text
      theme="primary"
      @click="addResponse"
    >
      <AgIcon name="add-small" />
      {{ t('新增状态码') }}
    </BkButton>
  </div>

  <!-- JSON 侧栏针对当前选中的响应生成并回填字段树。 -->
  <ResponseParamsJsonSlider
    v-model="jsonEditorVisible"
    v-model:source="jsonSource"
    @confirm="handleJsonConfirm"
  />
</template>

<script lang="ts" setup>
import { isEqual } from 'lodash-es';
import { Message } from 'bkui-vue';
import { AngleUpFill } from 'bkui-vue/lib/icon';

import { isRecord } from '../schema-fields';
import ResponseParameterTable from './components/ResponseParameterTable.vue';
import ResponseParamsJsonSlider from './components/ResponseParamsJsonSlider.vue';
import {
  createResponseState,
  flattenResponseFields,
  openApiSchemaToResponses,
  parseResponseJson,
  responseFieldToSchema,
  responseStateToOpenApi,
  responseStatesToSnapshot,
  responseStatesToValue,
} from './utils';
import type {
  IResponseFieldRow,
  IResponseParamsDetail,
  IResponseState,
} from './types';

interface IProps {
  detail?: IResponseParamsDetail
  readonly?: boolean
}

const {
  detail = {},
  readonly = false,
} = defineProps<IProps>();

const { t } = useI18n();

const codeDraft = ref('');
const editingResponseId = ref('');
const jsonEditorResponseId = ref('');
const jsonEditorVisible = ref(false);
const jsonSource = ref('{}');
let jsonEditorHadContent = false;
let jsonEditorInitialPayload: unknown;
const responseList = ref<IResponseState[]>([]);
const validationErrors = ref<Record<string, string>>({});

const HTTP_STATUS_CODE_PATTERN = /^[1-5]\d{2}$/;
/** OpenAPI responses 中用于兜底未声明状态码的特殊键。 */
const DEFAULT_RESPONSE_CODE = 'default';

watch(
  () => detail,
  () => {
    const operation = detail.schema ?? detail.openapi_schema;
    responseList.value = openApiSchemaToResponses(operation);
    validationErrors.value = {};
    editingResponseId.value = '';
    jsonEditorVisible.value = false;
    jsonEditorResponseId.value = '';
    jsonEditorHadContent = false;
    jsonEditorInitialPayload = undefined;
  },
  {
    deep: true,
    immediate: true,
  },
);

/** 生成当前响应列表中尚未使用的状态码，默认从 200 开始递增。 */
const getNextResponseCode = () => {
  const usedCodes = new Set(responseList.value.map(response => response.code));
  let code = 200;

  while (usedCodes.has(String(code))) {
    code += 1;
  }

  return String(code);
};

/** 清除指定响应或字段的校验错误。 */
const clearValidationError = (id: string) => {
  delete validationErrors.value[id];
};

/** 新增一个使用未占用状态码的响应。 */
const addResponse = () => {
  responseList.value.push(createResponseState(getNextResponseCode()));
};

/** 删除响应及其字段错误，并关闭该响应正在使用的 JSON 编辑侧栏。 */
const deleteResponse = (response: IResponseState) => {
  flattenResponseFields(response.root).forEach(({ row }) => {
    clearValidationError(row.id);
  });
  clearValidationError(response.id);
  responseList.value = responseList.value.filter(item => item.id !== response.id);

  if (jsonEditorResponseId.value === response.id) {
    jsonEditorVisible.value = false;
    jsonEditorResponseId.value = '';
    jsonEditorHadContent = false;
    jsonEditorInitialPayload = undefined;
  }
};

/** 进入状态码编辑态，并使用当前状态码初始化输入值。 */
const startCodeEdit = (response: IResponseState) => {
  codeDraft.value = response.code;
  editingResponseId.value = response.id;
};

/** 校验状态码是否为 100 至 599 的三位 HTTP 状态码，或 OpenAPI 的 default 兜底响应。 */
const isValidResponseCode = (code: string) => {
  return code === DEFAULT_RESPONSE_CODE || HTTP_STATUS_CODE_PATTERN.test(code);
};

/** 取消状态码编辑并恢复原值。 */
const cancelCodeEdit = (response: IResponseState) => {
  if (editingResponseId.value !== response.id) {
    return;
  }

  codeDraft.value = response.code;
  editingResponseId.value = '';
  clearValidationError(response.id);
};

/** 确认状态码编辑，校验失败时保留编辑态并给出提示。 */
const finishCodeEdit = (response: IResponseState) => {
  if (editingResponseId.value !== response.id) {
    return;
  }

  const code = codeDraft.value.trim();

  if (!isValidResponseCode(code)) {
    const message = t('请输入合法的状态码');
    validationErrors.value[response.id] = message;
    Message({
      theme: 'warning',
      message,
    });
    return;
  }

  response.code = code;
  editingResponseId.value = '';
  clearValidationError(response.id);
};

/** 将指定响应的 Schema 序列化后打开 JSON 编辑侧栏。 */
const openJsonEditor = (response: IResponseState) => {
  jsonEditorResponseId.value = response.id;
  const currentResponse = responseStateToOpenApi(response);
  const currentSchema = currentResponse.content?.['application/json']?.schema;
  const hasContent = currentSchema !== undefined;
  let editorSchema = currentSchema;
  if (!hasContent) {
    // 根行 description 属于响应级说明，无 content 回退为 Schema 骨架时不将其混入 schema.description。
    editorSchema = responseFieldToSchema(response.root);
    if (isRecord(editorSchema)) {
      delete editorSchema.description;
    }
  }
  const initialPayload = { schema: editorSchema };
  jsonEditorHadContent = hasContent;
  jsonEditorInitialPayload = initialPayload;
  jsonSource.value = JSON.stringify(initialPayload, null, 2);
  jsonEditorVisible.value = true;
};

/** 将 JSON 编辑器确认的数据解析并回填到当前响应字段树。 */
const handleJsonConfirm = (json: unknown) => {
  const response = responseList.value.find(item => item.id === jsonEditorResponseId.value);

  if (!response) {
    return;
  }

  // 对原本无 content 的响应（如 204），未修改直接确认时保持原样，避免新增空 content 并退化根节点类型。
  if (!jsonEditorHadContent && isEqual(json, jsonEditorInitialPayload)) {
    response.expanded = true;
    return;
  }

  try {
    flattenResponseFields(response.root).forEach(({ row }) => {
      clearValidationError(row.id);
    });
    const { responseDescription, root, schema } = parseResponseJson(json, response.code);
    const nextDescription = responseDescription ?? response.root.description;
    root.description = nextDescription;
    response.root = root;
    // 同步保存（含新建响应初始化）source.content，使响应说明与 Schema 自身说明保持独立。
    response.source = {
      ...response.source,
      description: nextDescription,
      content: {
        'application/json': {
          ...response.source?.content?.['application/json'],
          schema,
        },
      },
    };
    response.expanded = true;
  }
  catch {
    Message({
      message: t('生成 JSON Schema 失败'),
      theme: 'error',
    });
  }
};

/** 递归校验响应对象字段名是否为空或在同级重复。 */
const validateFieldRows = (
  row: IResponseFieldRow,
  errors: Record<string, string>,
) => {
  if (row.type === 'object') {
    const names = new Set<string>();

    row.children?.forEach((child) => {
      const name = child.name.trim();

      if (!name) {
        errors[child.id] = t('字段名不能为空');
      }
      else if (names.has(name)) {
        errors[child.id] = t('字段名“{name}”已存在', { name });
      }
      else {
        names.add(name);
      }

      validateFieldRows(child, errors);
    });
  }
  else if (row.type === 'array') {
    row.children?.slice(0, 1).forEach(child => validateFieldRows(child, errors));
  }
};

/** 校验状态码与字段树，并展开包含字段错误的响应卡片。 */
const validate = () => {
  const errors: Record<string, string> = {};
  const responseCodeMap = new Map<string, IResponseState>();
  let hasDuplicateCode = false;
  let hasIncompleteField = false;
  let hasInvalidStatusCode = false;

  responseList.value.forEach((response) => {
    const code = response.code.trim();

    if (!isValidResponseCode(code)) {
      errors[response.id] = t('请输入合法的状态码');
      hasIncompleteField = true;
      hasInvalidStatusCode = true;
    }
    else if (responseCodeMap.has(code)) {
      const duplicatedResponse = responseCodeMap.get(code);
      const error = t('响应参数中有重复的状态码，请修改');
      errors[response.id] = error;

      if (duplicatedResponse) {
        errors[duplicatedResponse.id] = error;
      }

      hasDuplicateCode = true;
    }
    else {
      responseCodeMap.set(code, response);
    }

    const previousErrorCount = Object.keys(errors).length;
    validateFieldRows(response.root, errors);

    if (Object.keys(errors).length > previousErrorCount) {
      hasIncompleteField = true;
      response.expanded = true;
    }
  });

  validationErrors.value = errors;

  return {
    hasDuplicateCode,
    hasIncompleteField,
    hasInvalidStatusCode,
    valid: Object.keys(errors).length === 0,
  };
};

defineExpose({
  /** 采集当前响应参数的草稿快照，不触发校验或展开面板等副作用。 */
  getSnapshot: () => responseStatesToSnapshot(responseList.value),
  /** 校验并返回以状态码为键的 OpenAPI responses 对象。 */
  getValue: async () => {
    const result = validate();

    if (!result.valid) {
      const message = result.hasInvalidStatusCode
        ? t('请输入合法的状态码')
        : result.hasIncompleteField
          ? t('请填写完整的响应参数')
          : t('响应参数中有重复的状态码，请修改');
      Message({
        theme: 'warning',
        message,
      });
      throw new Error('invalid response params');
    }

    return responseStatesToValue(responseList.value);
  },
});
</script>

<style lang="scss" scoped>
.response-params {
  padding-bottom: 24px;

  &__list {
    min-width: 0;
  }

  &__empty {
    display: flex;
    align-items: center;
    justify-content: center;
    min-height: 96px;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-muted);
    background: var(--ag-bg-subtle);
    border: 1px dashed var(--ag-border-color);
    border-radius: 3px;
  }

  :deep(.bk-input),
  :deep(.bk-select),
  :deep(.bk-select-trigger) {
    font-size: var(--ag-font-size-xs);
  }

  :deep(.bk-input--text) {
    font-size: var(--ag-font-size-xs) !important;

    &::placeholder {
      font-size: var(--ag-font-size-xs) !important;
    }
  }
}

.response-card {
  min-width: 0;
  margin-bottom: 12px;
  overflow: hidden;
  border: 1px solid var(--ag-border-color);
  border-radius: 3px;

  &__header {
    display: flex;
    align-items: center;
    height: 44px;
    padding: 0 12px;
    cursor: pointer;
    background: var(--ag-bg-page);
    border-bottom: 1px solid var(--ag-border-color);
  }

  &__arrow {
    flex: 0 0 auto;
    margin-right: 10px;
    color: var(--ag-text-muted);
    transition: transform var(--ag-transition-base);

    &.is-collapsed {
      transform: rotate(-90deg);
    }
  }

  &__code {
    font-size: var(--ag-font-size-base);
    font-weight: 600;
    color: var(--ag-text-primary);

    &.is-error {
      color: var(--ag-color-danger);
    }
  }

  &__code-editor {
    display: flex;
    flex: 0 1 auto;
    align-items: center;
    min-width: 0;
    height: 30px;

    :deep(.bk-input) {
      flex: 0 1 260px;
      min-width: 0;
      height: 30px;

      &.is-error,
      &.is-error.is-focused:not(.is-readonly) {
        border-color: var(--ag-color-danger);
        box-shadow: none;
      }
    }
  }

  &__label {
    margin-left: 8px;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-muted);
  }

  &__error {
    margin-left: 8px;
    color: var(--ag-color-danger);
  }

  &__code-actions,
  &__actions {
    display: flex;
    gap: 2px;
    align-items: center;

    :deep(.bk-button) {
      width: 28px;
      min-width: 28px;
      height: 28px;
      padding: 0;
      color: var(--ag-text-regular);

      &:hover {
        color: var(--ag-color-primary);
        background: var(--ag-color-primary-light);
      }
    }
  }

  &__code-actions {
    flex: 0 0 auto;
    margin-left: 4px;

    .save-button {
      color: var(--ag-color-primary);
    }
  }

  &__actions {
    margin-left: auto;

    .delete-button:hover {
      color: var(--ag-color-danger);
      background: #fff0f0;
    }
  }

  &__content {
    min-width: 0;
    padding: 16px;
  }

  &__toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    min-height: 34px;
    margin-bottom: 12px;
  }

  &__media-type {
    display: flex;
    gap: 8px;
    align-items: center;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-regular);
  }

  &__media-type-value {
    color: var(--ag-text-primary);
  }

  &.is-collapsed &__header {
    border-bottom: 0;
  }
}

.add-response-button {
  margin-top: 2px;
  font-size: var(--ag-font-size-xs);
}
</style>
