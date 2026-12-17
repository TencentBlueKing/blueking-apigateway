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
  <div
    :style="descriptionWrapperStyle"
    class="w-full flex flex-col relative description-wrapper"
  >
    <div
      ref="contentRef"
      class="description-content"
      :class="{
        'expanded': isExpanded,
        'has-max-height': dynamicMaxHeight > 0 && !isExpanded
      }"
    >
      <section
        v-bk-tooltips="{
          content: slots?.description,
          disabled: !(isShowExpand && !showExpandIcon),
          extCls: 'max-w-480px break-all'
        }"
      >
        <slot name="description" />
      </section>
    </div>
    <BkButton
      v-if="displayExpand"
      theme="primary"
      text
      class="text-12px toggle-btn"
      @click="toggleExpand"
    >
      <i
        class="apigateway-icon text-20px"
        :class="isExpanded ? 'icon-ag-arrows-up' : 'icon-ag-arrows-down'"
      />
      <span>{{ isExpanded ? (collapseText ?? t('收起')) : (expandText ?? t('展开')) }}</span>
    </BkButton>
  </div>
</template>

<script setup lang="ts">
interface IProps {
  maxLines?: number // 默认显示行数（仅未设置dynamicMaxHeight时生效）
  expandText?: string // 展开按钮文字（调用方传入已翻译文案，缺省默认使用 t('展开')）
  collapseText?: string // 收起按钮文字（调用方传入已翻译文案，缺省默认使用 t('收起')）
  dynamicMaxHeight?: number // 动态最大高度（优先级高于maxLines）
  showExpandIcon?: boolean // 显示展开/收缩按钮
  fontSize?: number | string // 字体大小，支持数字(px)或字符串(如'16px'/'1.2rem')
  lineHeight?: number | string // 字体行高，支持数字(px)或字符串(如'16px'/'1.2rem')
}

const {
  maxLines = 3,
  dynamicMaxHeight = 0,
  expandText = undefined,
  collapseText = undefined,
  showExpandIcon = true,
  fontSize = 14,
  lineHeight = 1.5,
} = defineProps<IProps>();

const { t } = useI18n();

const slots = useSlots();

const contentRef = useTemplateRef<HTMLElement>('contentRef');
const isExpanded = ref(false);
const isShowExpand = ref(false);

// 处理字体大小格式，统一转为px值
const getFontSizeInPx = computed(() => {
  if (typeof fontSize === 'number') {
    return fontSize;
  }
  const num = parseFloat(fontSize);
  const unit = fontSize.replace(/\d+/g, '').trim();

  if (['rem', 'em'].includes(unit)) {
    return num * 16;
  }

  return num;
});

// 处理行高格式
const getLineHeightValue = computed(() => {
  if (typeof lineHeight === 'number') {
    return lineHeight;
  }

  const num = parseFloat(lineHeight);
  const unit = lineHeight.replace(/\d+/g, '').trim();

  if (['px'].includes(unit)) {
    return num / getFontSizeInPx.value;
  }

  return num;
});

const descriptionWrapperStyle = computed(() => {
  const styleList = [
    `--ag-expandable-font-size: ${typeof fontSize === 'number' ? `${fontSize}px` : fontSize}`,
    `--ag-expandable-line-height: ${lineHeight}`,
  ];
  if (Number(dynamicMaxHeight) > 0) {
    styleList.push(`--ag-expandable-max-height: ${dynamicMaxHeight}px`);
  }
  return styleList.join('; ');
});

const displayExpand = computed(() => isShowExpand.value && showExpandIcon);

const toggleExpand = () => {
  isExpanded.value = !isExpanded.value;
};

// 判断是否显示展开按钮
const checkOverflow = () => {
  if (!contentRef.value) return;

  let isOverflow = false;
  // 设置了dynamicMaxHeight, 仅超过该高度才显示按钮
  if (Number(dynamicMaxHeight) > 0) {
    const contentScrollHeight = contentRef.value.scrollHeight;
    isOverflow = contentScrollHeight > Number(dynamicMaxHeight);
  }
  // 未设置dynamicMaxHeight, 按maxLines行数判断
  else {
    // 计算maxLines对应的高度
    const fontSizeInPx = getFontSizeInPx.value;
    const lineHeightValue = getLineHeightValue.value;
    const maxLinesHeight = maxLines * fontSizeInPx * lineHeightValue;
    isOverflow = contentRef.value.scrollHeight > maxLinesHeight && contentRef.value.clientHeight >= maxLinesHeight;
  }

  isShowExpand.value = isOverflow;
};

const updateCheckOverflow = () => {
  setTimeout(checkOverflow, 0);
};

onMounted(() => {
  // 先强制渲染一次内容，再判断溢出
  updateCheckOverflow();
});

watchEffect(() => {
  updateCheckOverflow();
});

defineExpose({ updateCheckOverflow });
</script>

<style scoped lang="scss">
.description-wrapper {
  --ag-expandable-max-height: none;
  --ag-expandable-font-size: var(--ag-font-size-base);
  --ag-expandable-line-height: 1.5;

  .description-content {
    box-sizing: border-box;
    display: -webkit-box;
    max-height: fit-content;
    overflow: hidden;
    -webkit-line-clamp: v-bind(maxLines);
    font-size: var(--ag-expandable-font-size);
    line-height: var(--ag-expandable-line-height);
    transition: all var(--ag-transition-base) ease;
    -webkit-box-orient: vertical;

    // 收起状态 + 设置了dynamicMaxHeight：限制最大高度（优先级高于行数）
    &.has-max-height {
      max-height: var(--ag-expandable-max-height);
      -webkit-line-clamp: unset !important;
    }

    // 展开状态：完全移除所有限制，高度自适应
    &.expanded {
      max-height: unset !important;
      overflow: visible !important;
      -webkit-line-clamp: unset !important;
    }
  }

  .toggle-btn {
    width: fit-content;
  }
}
</style>
