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
  <BkCollapse
    v-model="activeIndex"
    class="params-collapse"
  >
    <BkCollapsePanel :name="1">
      <template #header>
        <div class="params-header">
          <div class="params-header-title">
            <AgIcon
              name="down-shape"
              class="params-header-fold"
              :class="[activeIndex?.includes(1) ? '' : 'fold']"
            />
            <span>{{ t('Headers 参数') }}</span>
          </div>
          <div
            class="preset-header-bar"
            @click="stopEvent"
          >
            <BkSelect
              v-model="presuppose"
              class="w-300px"
              :placeholder="t('预设')"
              :clearable="false"
              :filterable="false"
              :popover-min-width="238"
              @select="handleHeadersChange"
              @blur="handleBlur"
            >
              <BkOption
                v-for="(option, index) in localHeadersNames"
                :id="option.value"
                :key="option.value"
                :name="option.name"
              >
                <template #default>
                  <div
                    v-if="!option.isEdited"
                    class="select-option-row"
                    @mouseenter="() =>handleMouseEnter(index)"
                    @mouseleave="handleMouseLeave"
                  >
                    <div
                      class="select-option-row-name"
                      :title="option.name"
                    >
                      {{ option.name }}
                    </div>
                    <div
                      v-if="hoverIndex === index"
                      class="icon-container"
                    >
                      <AgIcon
                        name="edit-line"
                        class="mr-3px"
                        @click.stop="() => handleEditOptionItem(option)"
                      />
                      <BkPopConfirm
                        :title="t('确认删除该预设？')"
                        width="288"
                        trigger="click"
                        @confirm="() => handleDeleteOptionItemConfirm(option)"
                      >
                        <AgIcon
                          name="delet"
                          @click.stop="handleDeleteOptionItem"
                        />
                      </BkPopConfirm>
                    </div>
                  </div>
                  <div
                    v-else
                    class="w-full"
                  >
                    <BkInput
                      ref="editInputRef"
                      :value="option.name"
                      :maxlength="20"
                      size="small"
                      :placeholder="t('请输入名称，enter保存')"
                      @click="stopEvent"
                      @change="(v: string, e: Event) => handlePresupposeChange(option, v, e)"
                      @blur="stopEvent"
                      @enter="() => updateOption(option)"
                    />
                  </div>
                </template>
              </BkOption>
            </BkSelect>
            <BkButton
              theme="primary"
              class="text-12px!"
              text
              @click="setPresuppose"
            >
              {{ t('保存为预设') }}
            </BkButton>
          </div>
        </div>
      </template>
      <template #content>
        <div>
          <EditTable
            ref="editTableRef"
            :list="propsHeaders"
            type="headers"
            @change="handleChange"
          />
        </div>
      </template>
    </BkCollapsePanel>
  </BkCollapse>

  <BkDialog
    v-model:is-show="dialogData.isShow"
    :title="t('保存为预设 Header')"
    width="480px"
    quick-close
  >
    <div class="dialog-content">
      <div class="input-wrapper">
        <BkForm
          ref="formRef"
          form-type="vertical"
          :model="dialogData"
          :rules="rules"
        >
          <BkFormItem
            :label="t('名称')"
            property="name"
            required
            class="name"
          >
            <BkInput
              v-model="dialogData.name"
              :maxlength="20"
              :placeholder="t('请输入 20 个字符以内的名称')"
            />
          </BkFormItem>
        </BkForm>
      </div>

      <div class="header-list">
        <div class="tips">
          {{ t('保存后可通过预设名称直接渲染当前表格中的 Header') }}
        </div>
        <BkTable
          empty-cell-text="--"
          stripe
          :data="dialogData.table"
          :columns="dialogData.columns"
          show-overflow-tooltip
        />
      </div>
    </div>

    <template #footer>
      <BkButton
        theme="primary"
        :loading="dialogData.loading"
        @click="handleConfirm"
      >
        {{ t('确定') }}
      </BkButton>
      <BkButton
        class="ml-8px"
        @click="handleClosed"
      >
        {{ t('取消') }}
      </BkButton>
    </template>
  </BkDialog>
</template>

<script lang="ts" setup>
import AgIcon from '@/components/base/ag-icon/Index.vue';
import { Table as BkTable, Message } from 'bkui-vue';
import type { IBkInputInstance } from '@/types/bkui-extensions';
import EditTable from '@/views/online-debugging/components/EditTable.vue';
import { loadPresetHeaders, savePresetHeaders } from '@/views/online-debugging/preset-headers';
import type {
  IEditTableRow,
  IPayloadRowInput,
  IPresetHeaderGroup,
  IPresetHeaderOption,
} from '@/views/online-debugging/types';

interface IProps { headersPayload?: IPayloadRowInput[] }

const { headersPayload = [] } = defineProps<IProps>();

const emit = defineEmits<{ change: [data: IEditTableRow[]] }>();

const { t } = useI18n();

const activeIndex = ref<number[]>([1]);
const editTableRef = useTemplateRef('editTableRef');
const formRef = useTemplateRef('formRef');
const propsHeaders = ref<IPayloadRowInput[]>([]);
const newHeaders = ref<IEditTableRow[]>([]);
const presuppose = ref('');
const hoverIndex = ref<number | null>();
const isIconClick = ref<boolean>(false); // 是否点击了icon
// eslint-disable-next-line vue/prefer-use-template-ref -- v-for 列表引用保留 ref
const editInputRef = ref<IBkInputInstance[] | null>(null);
const localHeaders = ref<IPresetHeaderGroup[]>(loadPresetHeaders());
const dialogData = reactive({
  isShow: false,
  loading: false,
  name: '',
  table: [] as IEditTableRow[],
  columns: [
    {
      field: 'name',
      label: t('参数名'),
    },
    {
      field: 'value',
      label: t('参数值'),
    },
  ],
});
const rules = {
  name: [{
    required: true,
    message: t('请输入名称'),
    trigger: 'blur',
  }],
};
const localHeadersNames = ref<IPresetHeaderOption[]>([]);

watch(
  () => localHeaders.value,
  (v) => {
    localHeadersNames.value = v?.map(item => ({
      name: item.name,
      value: item.id,
      isEdited: false,
    })) || [];
  },
  {
    deep: true,
    immediate: true,
  },
);

const stopEvent = (event: Event) => {
  event.stopPropagation();
  event.preventDefault();
};

const setPresuppose = () => {
  dialogData.table = newHeaders.value.map(item => ({ ...item }));
  dialogData.isShow = true;
};

const handleConfirm = async () => {
  try {
    await formRef.value?.validate();
  }
  catch {
    dialogData.loading = false;
    return;
  }

  if (!newHeaders.value?.length) return;

  const nextHeaders: IPresetHeaderGroup[] = [
    ...localHeaders.value,
    {
      name: dialogData.name,
      id: String(+new Date()),
      list: newHeaders.value.map(item => ({ ...item })),
    },
  ];

  try {
    savePresetHeaders(nextHeaders);
    localHeaders.value = nextHeaders;
    handleClosed();

    Message({
      message: t('保存成功'),
      theme: 'success',
    });
  }
  catch (error) {
    // 本地存储写入异常不走全局 HTTP 拦截器，保留不含请求头内容的告警并避免假成功
    console.warn('[online-debugging] 保存预设请求头失败：', error);
    dialogData.loading = false;
  }
};

const handleMouseEnter = (index: number) => {
  hoverIndex.value = index;
};

const handleMouseLeave = () => {
  // 如果点击了icon 则不隐藏icon
  if (isIconClick.value) return;
  hoverIndex.value = null;
};

const handleDeleteOptionItem = () => {
  isIconClick.value = true;
};

const handleClosed = () => {
  dialogData.isShow = false;

  setTimeout(() => {
    dialogData.loading = false;
    dialogData.name = '';
    dialogData.table = [];
  }, 500);
};

const handlePresupposeChange = async (option: IPresetHeaderOption, value: string, event: Event) => {
  stopEvent(event);
  if (!value) return;
  option.name = value;
  await updateOption(option);
};

const handleEditOptionItem = (option: IPresetHeaderOption) => {
  localHeadersNames.value.forEach((item) => {
    item.isEdited = false;
  });
  option.isEdited = true;
  setTimeout(() => {
    editInputRef.value?.[0]?.focus?.();
  }, 500);
};

// 删除
const handleDeleteOptionItemConfirm = async (option: IPresetHeaderOption) => {
  const { value } = option;
  const nextHeaders = localHeaders.value.filter(item => item.id !== value);

  try {
    savePresetHeaders(nextHeaders);
    localHeaders.value = nextHeaders;

    if (presuppose.value === value) {
      presuppose.value = '';
    }

    Message({
      message: t('删除成功'),
      theme: 'success',
    });
  }
  catch (error) {
    console.warn('[online-debugging] 删除预设请求头失败：', error);
  }
};

const isUpdatingOption = ref(false);
// 更新
const updateOption = async (option: IPresetHeaderOption) => {
  await new Promise(resolve => setTimeout(resolve, 100));
  if (isUpdatingOption.value) {
    return;
  }

  const { name, value } = option;
  if (!name.trim()) {
    return;
  }

  isUpdatingOption.value = true;
  const nextHeaders = localHeaders.value.map(item => (
    item.id === value
      ? {
        ...item,
        name,
      }
      : item
  ));

  try {
    savePresetHeaders(nextHeaders);
    localHeaders.value = nextHeaders;

    Message({
      message: t('修改成功'),
      theme: 'success',
    });

    localHeadersNames.value.forEach((item) => {
      item.isEdited = false;
    });
  }
  catch (error) {
    console.warn('[online-debugging] 修改预设请求头失败：', error);
    const persisted = localHeaders.value.find(item => item.id === value);
    if (persisted) {
      option.name = persisted.name;
    }
  }
  finally {
    setTimeout(() => {
      isUpdatingOption.value = false;
    }, 200);
  }
};

// select 失焦时，移除所有 input 的编辑态
const handleBlur = () => {
  localHeadersNames.value.forEach((item) => {
    item.isEdited = false;
  });
};

const handleHeadersChange = () => {
  const found = localHeaders.value.find(item => item.id === presuppose.value);
  if (found) {
    propsHeaders.value = found.list.map(item => ({ ...item }));
  }
};

const validate = async () => {
  return await editTableRef.value?.validate();
};

const getData = () => {
  return editTableRef.value?.getTableData();
};

const handleChange = (list: IEditTableRow[]) => {
  newHeaders.value = list;
  emit('change', list);
};

watch(
  () => headersPayload,
  (value) => {
    propsHeaders.value = value;
    presuppose.value = '';
  },
  {
    deep: true,
    immediate: true,
  },
);

defineExpose({
  validate,
  getData,
});

</script>

<style lang="scss" scoped>
.params-header {
  margin-bottom: 8px;
  cursor: pointer;

  .params-header-title {
    display: flex;
    align-items: center;
    margin-bottom: 8px;
    font-size: var(--ag-font-size-base);
    font-weight: 700;
    color: var(--ag-text-primary);

    .params-header-fold {
      margin-right: 8px;
      transition: all var(--ag-transition-base);

      &.fold {
        transform: rotate(-90deg);
      }
    }
  }

  .preset-header-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
}

.params-collapse {
  :deep(.bk-collapse-content) {
    padding: 0;
  }
}

.dialog-content {
  .input-wrapper {
    margin-bottom: 12px;

    .name {
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-secondary);
    }
  }

  .header-list {
    padding-bottom: 18px;

    .tips {
      margin-bottom: 12px;
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-muted);
    }
  }
}

.select-option-row {
  position: relative;
  display: inline-block;
  width: 100%;
  overflow: hidden;

  .icon-container {
    position: absolute;
    top: 0;
    right: 0;

    .icon {
      &:hover {
        color: var(--ag-color-primary);
      }
    }
  }

  .select-option-row-name {
    width: 74%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}
</style>
