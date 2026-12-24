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
  <BkSelect
    ref="selectRef"
    v-model="curLabelIds"
    :style="{ maxWidth: `${width}px` }"
    class="select-wrapper"
    :class="{ 'is-focus': _forceFocus }"
    filterable
    multiple
    multiple-mode="tag"
    :show-on-init="!isAdd"
    selected-style="checkbox"
    disable-focus-behavior
    :popover-options="{
      extCls: 'select-check-box-popover-wrapper'
    }"
    @toggle="handleToggle"
    @blur="handleBlur"
  >
    <BkOption
      v-for="(option, index) in labelsData"
      :id="option.id"
      :key="option.name"
      :name="option.name"
    >
      <template #default>
        <div
          v-if="!option.isEdited"
          v-bk-tooltips="{
            content: t('标签最多只能选择10个'),
            disabled: !(!curLabelIds.includes(option.id) && curLabelIds.length >= 10) }"
          :disabled="!curLabelIds.includes(option.id) && curLabelIds.length >= 10"
          class="select-option-row"
          @mouseenter="() => handleMouseEnter(index)"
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
              class="icon mr-3px"
              @click.stop="() => handleEditOptionItem(option)"
            />
            <BkPopConfirm
              :title="t('确认删除该标签？')"
              width="288"
              trigger="click"
              @confirm="() => handleDeleteOptionItemConfirm(option)"
            >
              <AgIcon
                class="icon"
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
            size="small"
            :placeholder="t('请输入标签，enter保存')"
            @click="stopEvent"
            @change="(v: string, e: Event) => handleChange(option, v, e)"
            @blur="stopEvent"
            @keydown="(v: string, e: KeyboardEvent) => handleEditInputKeydown(option, v, e)"
            @enter="(v: string, e: KeyboardEvent) => handleEditInputEnter(option, v, e)"
          />
        </div>
      </template>
    </BkOption>
    <template #extension>
      <div class="custom-extension">
        <div
          v-if="showEdit"
          class="flex items-center justify-center"
        >
          <BkInput
            ref="inputRef"
            :model-value="optionName"
            class="w-95%!"
            size="small"
            :disabled="isAddingOption"
            :placeholder="t('请输入标签，enter保存')"
            @update:model-value="handleOptionNameUpdate"
            @compositionstart="handleCompositionStart"
            @compositionend="handleCompositionEnd"
            @keydown="handleAddInputKeydown"
            @enter="handleAddInputEnter"
          />
        </div>
        <div
          v-else
          class="flex items-center justify-center color-#63656e"
          :class="isAddingOption ? 'cursor-not-allowed opacity-60' : 'cursor-pointer'"
        >
          <div
            class="flex items-center justify-center"
            :aria-disabled="isAddingOption"
            @click="handleShowEdit"
          >
            <AgIcon
              name="plus-circle"
              class="plus-icon"
            />
            {{ t('新建标签') }}
          </div>
        </div>
      </div>
    </template>
  </BkSelect>
</template>

<script setup lang="ts">
import { Message } from 'bkui-vue';
import type { IBkInputInstance } from '@/types/bkui-extensions';
import { updateResourceLabels } from '@/services/source/gateway/resource';
import { createLabel, deleteLabel, updateLabel } from '@/services/source/gateway/label';
import { useRouteParams } from '@vueuse/router';

interface ILabelOption {
  id: number
  name: string
  isEdited?: boolean
}

interface IProps {
  modelValue?: number[]
  curSelectLabelIds?: number[]
  resourceId?: number
  labelsData?: ILabelOption[]
  width?: number
  isAdd?: boolean
  forceFocus?: boolean
  bathEdit?: boolean
}

const {
  modelValue = undefined,
  curSelectLabelIds = [],
  // 当前选中的label
  resourceId = 0,
  labelsData = [],
  width = 235,
  isAdd = false,
  // 用于某些场景下 select 框不展示 focus 态样式的问题
  forceFocus = false,
  // 批量编辑标签时，不需要更新某一资源的标签列表
  bathEdit = false,
} = defineProps<IProps>();

const emit = defineEmits<{
  'close': [data: ILabelOption[]]
  'updated': [void]
  'added': [id: number]
  'update:modelValue': [data: number[]]
}>();

const { t } = useI18n();
const gatewayId = useRouteParams('id', 0, { transform: Number });

const curLabelIds = ref<number[]>([...(modelValue !== undefined ? modelValue : curSelectLabelIds)]);
const curLabelIdsbackUp = ref<number[]>([...curLabelIds.value]);
const showEdit = shallowRef(false);
const optionName = shallowRef('');
const isComposing = shallowRef(false);
const isAddingOption = shallowRef(false);
const inputRef = useTemplateRef<IBkInputInstance>('inputRef');
const selectRef = useTemplateRef<{ showPopover?: () => void }>('selectRef');
// eslint-disable-next-line vue/prefer-use-template-ref -- v-for 列表引用保留 ref
const editInputRef = ref<IBkInputInstance[] | null>(null);
const hoverIndex = ref<number | null>(null);
const isIconClick = ref(false); // 是否点击了icon
const _forceFocus = ref(forceFocus);
const isUpdatingOption = ref(false);

const isSameIdArray = (a: number[], b: number[]) => (
  a.length === b.length && a.every((id, index) => id === b[index])
);

// 相同的标签
const isSameLabels = computed(() => {
  const curLabelIdsString = JSON.stringify([...curLabelIds.value].sort((a, b) => a - b));
  const curLabelIdsbackUpString = JSON.stringify([...curLabelIdsbackUp.value].sort((a, b) => a - b));
  return curLabelIdsString === curLabelIdsbackUpString;
});

// 受控模式（传入 v-model）：同步外部已选标签 ID（含资源详情延迟挂载后的初始值与清空场景）
watch(
  () => modelValue,
  (newValue) => {
    if (newValue === undefined) {
      return;
    }
    if (!isSameIdArray(curLabelIds.value, newValue)) {
      curLabelIds.value = [...newValue];
    }
  },
  {
    immediate: true,
    deep: true,
  },
);

// 非受控内联编辑模式（仅传 curSelectLabelIds）：外部切换标签初始值时同步选中态与对比基线
watch(
  () => curSelectLabelIds,
  (newValue) => {
    if (modelValue !== undefined) {
      return;
    }
    const nextIds = newValue ?? [];
    if (!isSameIdArray(curLabelIds.value, nextIds)) {
      curLabelIds.value = [...nextIds];
    }
    if (!isSameIdArray(curLabelIdsbackUp.value, nextIds)) {
      curLabelIdsbackUp.value = [...nextIds];
    }
  },
  { deep: true },
);

watch(
  () => curLabelIds.value,
  () => {
    if (modelValue !== undefined) {
      emit('update:modelValue', curLabelIds.value || []);
    }
  },
  { deep: true },
);

const resetAddInput = () => {
  showEdit.value = false;
  optionName.value = '';
  isComposing.value = false;
};

// 仅在新增输入框处于编辑态时同步输入值，避免 v-if 卸载聚焦输入框触发原生 change 回写旧值
const handleOptionNameUpdate = (value: string | number) => {
  if (!showEdit.value) {
    return;
  }
  optionName.value = String(value ?? '');
};

const handleToggle = async (v: boolean) => {
  if (!v) {
    resetAddInput();
    // 面板收起后去掉强制 focus 态
    _forceFocus.value = false;
  }
  // 新增标签标识
  if (isAdd || bathEdit) return;

  // 提前获取 gatewayId，避免组件收起后 gatewayId 被重置为默认值
  const _gatewayId = gatewayId.value;
  setTimeout(async () => {
    // 关闭下拉框且
    if (!v) {
      // 变更了的标签数据请求接口
      if (!isSameLabels.value) {
        await updateResourceLabels(_gatewayId, resourceId, { label_ids: curLabelIds.value });
        Message({
          message: t('修改标签成功'),
          theme: 'success',
          width: 'auto',
        });
        emit('updated');
      }
      else {
        labelsData.forEach((item) => {
          item.isEdited = false;
        });
        // 把新的标签数据传递出去
        const newLabelData = labelsData.filter(label => curLabelIds.value.includes(label.id));
        emit('close', newLabelData);
      }
    }
  }, 500);
};

// 跟踪输入法合成状态，避免 IME 上屏后 BkInput 未同步 modelValue 导致回车读到空串
const handleCompositionStart = () => {
  isComposing.value = true;
};

const handleCompositionEnd = (e: CompositionEvent) => {
  isComposing.value = false;
  if (!showEdit.value) {
    return;
  }
  const target = e.target as HTMLInputElement | null;
  if (target && typeof target.value === 'string') {
    optionName.value = target.value;
  }
};

// 新增标签
const addOption = async (value?: string, e?: KeyboardEvent) => {
  if (e?.isComposing || isComposing.value || isAddingOption.value) {
    return;
  }
  const rawName = typeof value === 'string' ? value : optionName.value;
  const optionNameTmp = rawName.trim();
  if (!optionNameTmp) {
    return;
  }
  const currentGatewayId = gatewayId.value;
  isAddingOption.value = true;
  try {
    let ret: { id: number };
    try {
      ret = await createLabel(currentGatewayId, { name: optionNameTmp });
    }
    catch {
      // 创建标签接口失败提示由全局拦截器处理，保留当前输入方便用户修改重试
      return;
    }

    Message({
      message: t('标签新建成功'),
      theme: 'success',
      width: 'auto',
    });
    // 创建成功后立即退出编辑态并清空输入，防止卸载时原生 change 写回旧标签名
    resetAddInput();

    if (curLabelIds.value.length < 10 && !bathEdit) {
      const nextLabelIds = curLabelIds.value.includes(ret.id)
        ? [...curLabelIds.value]
        : [...curLabelIds.value, ret.id];
      if (isAdd) {
        curLabelIds.value = nextLabelIds;
      }
      else {
        try {
          await updateResourceLabels(currentGatewayId, resourceId, { label_ids: nextLabelIds });
          if (!curLabelIds.value.includes(ret.id)) {
            curLabelIds.value = [...curLabelIds.value, ret.id];
          }
        }
        catch {
          // 资源标签关联失败提示由全局拦截器处理，不写入本地选中态，但仍触发 added 刷新已创建的标签列表
        }
      }
    }
    emit('added', ret.id);
  }
  finally {
    isAddingOption.value = false;
  }
};

const handleAddInputEnter = (value: string, e?: KeyboardEvent) => {
  addOption(value, e);
};

// BkInput 内置仅识别主键盘 Enter，补充兼容小键盘 NumpadEnter
const handleAddInputKeydown = (value: string, e?: KeyboardEvent) => {
  if (e?.code === 'NumpadEnter' && !e.isComposing && !isComposing.value) {
    e.preventDefault();
    addOption(value, e);
  }
};

const handleEditInputEnter = (option: ILabelOption, value: string, e?: KeyboardEvent) => {
  if (e?.isComposing) {
    return;
  }
  if (typeof value === 'string') {
    option.name = value;
  }
  updateOption(option);
};

const handleEditInputKeydown = (option: ILabelOption, value: string, e?: KeyboardEvent) => {
  if (e?.code === 'NumpadEnter' && !e.isComposing) {
    e.preventDefault();
    if (typeof value === 'string') {
      option.name = value;
    }
    updateOption(option);
  }
};

const handleChange = async (option: ILabelOption, v: string, e: Event) => {
  e.stopPropagation();
  e.preventDefault();
  option.name = v;
  await updateOption(option);
};

const stopEvent = (e: Event) => {
  e.stopPropagation();
  e.preventDefault();
};

// 更新标签
const updateOption = async (option: ILabelOption) => {
  await new Promise(resolve => setTimeout(resolve, 100));
  if (isUpdatingOption.value) {
    return;
  }

  const { name, id } = option;
  try {
    if (name.trim()) {
      isUpdatingOption.value = true;
      await updateLabel(gatewayId.value, id, { name });
      Message({
        message: t('标签修改成功'),
        theme: 'success',
        width: 'auto',
      });
      labelsData.forEach((item) => {
        item.isEdited = false;
      });
      emit('updated');
    }
  }
  catch {
    Message({
      message: t('标签修改失败'),
      theme: 'error',
      width: 'auto',
    });
  }
  finally {
    setTimeout(() => {
      isUpdatingOption.value = false;
    }, 200);
  }
};

// 展示新建标签input
const handleShowEdit = () => {
  if (isAddingOption.value) {
    return;
  }
  optionName.value = '';
  isComposing.value = false;
  showEdit.value = true;
  setTimeout(() => {
    inputRef.value?.focus?.();
  });
};

const handleEditOptionItem = (e: ILabelOption) => {
  labelsData.forEach((item) => {
    item.isEdited = false;
  });
  e.isEdited = true;
  setTimeout(() => {
    editInputRef.value?.[0]?.focus?.();
  }, 500);
};

// 点击了删除icon
const handleDeleteOptionItem = () => {
  isIconClick.value = true;
};

// 删除某个标签
const handleDeleteOptionItemConfirm = async (e: ILabelOption) => {
  curLabelIds.value = curLabelIds.value.filter((item: number) => item !== e.id);
  await deleteLabel(gatewayId.value, e.id);
  Message({
    message: t('删除标签成功'),
    theme: 'success',
    width: 'auto',
  });
  selectRef.value?.showPopover?.();
  emit('updated');
};

// 输入框聚焦
// const handleInputFocus = () => {
//   nextTick(() => {
//     editInputRef.value[0].focus();
//   });
// };
// 鼠标移入事件
const handleMouseEnter = (i: number) => {
  hoverIndex.value = i;
};
// 处理鼠标移出
const handleMouseLeave = () => {
  // 如果点击了icon 则不隐藏icon
  if (isIconClick.value) return;
  hoverIndex.value = null;
};

// select 失焦时，移除所有 input 的编辑态
const handleBlur = () => {
  labelsData.forEach((item) => {
    item.isEdited = false;
  });
};
</script>

<style scoped lang="scss">
.select-wrapper {
  margin-top: 5px;

  :deep(.bk-select-tag-wrapper) {
    padding: 0;
  }

  :deep(.bk-select-tag) {
    padding-top: 4px;
    padding-bottom: 4px;

    .bk-tag {
      margin-top: 0;
      margin-right: 2px;
      margin-bottom: 0;
    }
  }
}

.select-check-box-popover-wrapper {
  &.bk-popover.bk-pop2-content.bk-select-popover {
    .bk-select-content-wrapper {
      .bk-select-option.is-multiple {
        padding-right: 10px;
      }
    }
  }

  .custom-extension {
    width: 100%;
    margin: 0 auto;

    .plus-icon {
      margin-right: 5px;
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-muted);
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
}
</style>
