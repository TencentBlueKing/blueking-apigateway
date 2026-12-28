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
    ref="containerRef"
    class="resource-split-layout"
    :class="{
      'is-collapsed': isCollapsed,
      'is-dragging': isDragging,
    }"
  >
    <div
      class="split-left-pane"
      :style="leftPaneStyle"
    >
      <slot name="left" />
    </div>

    <div
      v-if="!isCollapsed"
      class="split-divider"
      role="separator"
      aria-orientation="vertical"
      :aria-valuenow="resolvedLeftWidth"
      :aria-valuemin="splitBounds.min"
      :aria-valuemax="splitBounds.max"
      tabindex="0"
      @pointerdown="handlePointerDown"
      @keydown="handleDividerKeydown"
    >
      <span
        class="split-divider-dots"
        aria-hidden="true"
      />
      <button
        v-if="collapsible"
        type="button"
        class="split-collapse-btn"
        :aria-label="t('收起')"
        @pointerdown.stop
        @click.stop="handleToggleCollapse"
      >
        <AngleRight
          :width="18"
          :height="18"
        />
      </button>
    </div>

    <button
      v-else-if="collapsible"
      type="button"
      class="split-collapse-btn is-edge-collapsed"
      :aria-label="t('展开')"
      @click="handleToggleCollapse"
    >
      <AngleLeft
        :width="18"
        :height="18"
      />
    </button>

    <div
      v-if="!isCollapsed"
      class="split-right-pane"
    >
      <slot name="right" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { useElementSize } from '@vueuse/core';
import { AngleLeft, AngleRight } from 'bkui-vue/lib/icon';
import {
  clampLeftWidth,
  computeLeftRatio,
  getSplitLeftBounds,
  resolveLeftWidth,
} from '../split-layout';

interface IProps {
  isCollapsed?: boolean
  collapsible?: boolean
  initialLeftWidth?: number
  minLeftWidth?: number
  minRightWidth?: number
}

const {
  isCollapsed = false,
  collapsible = true,
  initialLeftWidth = 240,
  minLeftWidth = 220,
  minRightWidth = 360,
} = defineProps<IProps>();

const emit = defineEmits<{
  'collapse-change': [collapsed: boolean]
}>();

const DIVIDER_WIDTH = 1;
const KEYBOARD_STEP = 16;

const { t } = useI18n();

const containerRef = useTemplateRef<HTMLElement>('containerRef');
const { width: containerWidth } = useElementSize(containerRef, undefined, { box: 'border-box' });

// 相对分栏比例：仅在首次展开与主动调节分割线时写入；容器 resize 时读取该比例重算，避免暂态触底覆盖用户偏好。
const leftRatio = shallowRef<number | null>(null);
const isDragging = shallowRef(false);
const dragLeftWidth = shallowRef<number | null>(null);

const availableWidth = computed(() => Math.max(0, containerWidth.value - DIVIDER_WIDTH));

const splitBounds = computed(() => getSplitLeftBounds(
  availableWidth.value,
  minLeftWidth,
  minRightWidth,
));

const resolvedLeftWidth = computed(() => {
  if (isDragging.value && dragLeftWidth.value !== null) {
    return clampLeftWidth(
      dragLeftWidth.value,
      availableWidth.value,
      minLeftWidth,
      minRightWidth,
    );
  }
  return resolveLeftWidth(
    {
      availableWidth: availableWidth.value,
      initialLeftWidth,
      minLeftWidth,
      minRightWidth,
    },
    leftRatio.value,
  );
});

const leftPaneStyle = computed(() => {
  if (isCollapsed) {
    return undefined;
  }
  return {
    flexBasis: `${resolvedLeftWidth.value}px`,
  };
});

// 首次在非折叠态获得有效容器宽度时，固化初始分栏比例（默认 240 / availableWidth）
watch(
  [() => isCollapsed, availableWidth],
  ([collapsed, width]) => {
    if (!collapsed && width > 0 && leftRatio.value === null) {
      const initialWidth = clampLeftWidth(initialLeftWidth, width, minLeftWidth, minRightWidth);
      leftRatio.value = computeLeftRatio(initialWidth, width);
    }
  },
  { immediate: true },
);

let dragStartX = 0;
let dragStartWidth = 0;
let activePointerId: number | null = null;
let activeDividerEl: HTMLElement | null = null;

const getLiveAvailableWidth = () => {
  const measured = containerRef.value?.getBoundingClientRect().width ?? containerWidth.value;
  return Math.max(0, measured - DIVIDER_WIDTH);
};

const cleanupDrag = () => {
  if (!isDragging.value) {
    return;
  }
  window.removeEventListener('pointermove', handlePointerMove);
  window.removeEventListener('pointerup', handlePointerUp);
  window.removeEventListener('pointercancel', handlePointerUp);
  if (activeDividerEl && activePointerId !== null && activeDividerEl.hasPointerCapture?.(activePointerId)) {
    activeDividerEl.releasePointerCapture(activePointerId);
  }
  activeDividerEl = null;
  activePointerId = null;
  isDragging.value = false;
  dragLeftWidth.value = null;
};

const handlePointerMove = (event: PointerEvent) => {
  if (!isDragging.value || event.pointerId !== activePointerId) {
    return;
  }
  const liveAvailableWidth = getLiveAvailableWidth();
  const deltaX = event.clientX - dragStartX;
  const nextWidth = clampLeftWidth(
    dragStartWidth + deltaX,
    liveAvailableWidth,
    minLeftWidth,
    minRightWidth,
  );
  dragLeftWidth.value = nextWidth;
  const nextRatio = computeLeftRatio(nextWidth, liveAvailableWidth);
  if (nextRatio !== null) {
    leftRatio.value = nextRatio;
  }
};

const handlePointerUp = (event: PointerEvent) => {
  if (!isDragging.value || event.pointerId !== activePointerId) {
    return;
  }
  cleanupDrag();
};

const handlePointerDown = (event: PointerEvent) => {
  if (event.button !== 0 || isCollapsed || isDragging.value) {
    return;
  }
  event.preventDefault();
  const target = event.currentTarget as HTMLElement | null;
  dragStartX = event.clientX;
  dragStartWidth = resolvedLeftWidth.value;
  dragLeftWidth.value = dragStartWidth;
  isDragging.value = true;
  activeDividerEl = target;
  activePointerId = event.pointerId;
  target?.setPointerCapture?.(event.pointerId);

  window.addEventListener('pointermove', handlePointerMove);
  window.addEventListener('pointerup', handlePointerUp);
  window.addEventListener('pointercancel', handlePointerUp);
};

const handleDividerKeydown = (event: KeyboardEvent) => {
  if (isCollapsed) {
    return;
  }
  const liveAvailableWidth = getLiveAvailableWidth();
  const liveBounds = getSplitLeftBounds(liveAvailableWidth, minLeftWidth, minRightWidth);
  let nextWidth: number | null = null;
  if (event.key === 'ArrowLeft') {
    nextWidth = resolvedLeftWidth.value - KEYBOARD_STEP;
  }
  else if (event.key === 'ArrowRight') {
    nextWidth = resolvedLeftWidth.value + KEYBOARD_STEP;
  }
  else if (event.key === 'Home') {
    nextWidth = liveBounds.min;
  }
  else if (event.key === 'End') {
    nextWidth = liveBounds.max;
  }
  if (nextWidth === null) {
    return;
  }
  event.preventDefault();
  const clamped = clampLeftWidth(nextWidth, liveAvailableWidth, minLeftWidth, minRightWidth);
  const nextRatio = computeLeftRatio(clamped, liveAvailableWidth);
  if (nextRatio !== null) {
    leftRatio.value = nextRatio;
  }
};

const handleToggleCollapse = () => {
  cleanupDrag();
  emit('collapse-change', !isCollapsed);
};

// 折叠态切换时确保终止任何在途拖拽
watch(() => isCollapsed, (collapsed) => {
  if (collapsed) {
    cleanupDrag();
  }
});

onBeforeUnmount(() => {
  cleanupDrag();
});
</script>

<style lang="scss" scoped>
.resource-split-layout {
  position: relative;
  display: flex;
  width: 100%;
  min-width: 0;
  height: 100%;
  overflow: hidden;

  &.is-collapsed {
    .split-left-pane {
      flex: 1 1 auto;
    }
  }

  &.is-dragging {
    cursor: col-resize;
    user-select: none;

    .split-divider {
      background-color: var(--ag-color-primary);
    }
  }
}

.split-left-pane {
  flex: 0 0 auto;
  min-width: 0;
  height: 100%;
  overflow: hidden;
}

.split-right-pane {
  flex: 1 1 0%;
  min-width: 0;
  height: 100%;
  overflow: hidden;
  background-color: var(--ag-bg-surface);
}

.split-divider {
  position: relative;
  z-index: 3;
  flex: 0 0 1px;
  height: 100%;
  touch-action: none;
  cursor: col-resize;
  background-color: var(--ag-border-color);

  // 扩大可抓取热区至 7px，视觉仍保持 1px 分割线
  &::before {
    position: absolute;
    inset: 0 -3px;
    content: '';
  }

  &:hover,
  &:focus-visible {
    outline: none;
    background-color: var(--ag-color-primary);
  }
}

.split-divider-dots {
  position: absolute;
  top: 50%;
  left: 2px;
  width: 2px;
  height: 2px;
  color: var(--ag-border-color-strong);
  pointer-events: none;
  background-color: currentcolor;
  box-shadow:
    0 4px 0 0 currentcolor,
    0 8px 0 0 currentcolor,
    0 -4px 0 0 currentcolor,
    0 -8px 0 0 currentcolor;
  transform: translateY(-50%);
}

.split-collapse-btn {
  position: absolute;
  top: 50%;
  right: 100%;
  z-index: 4;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 64px;
  padding: 0;
  color: var(--ag-text-inverse);
  cursor: pointer;
  background-color: var(--ag-border-color);
  border: none;
  border-radius: var(--ag-radius-md) 0 0 var(--ag-radius-md);
  transform: translateY(-50%);
  transition: background-color var(--ag-transition-fast);

  &:hover,
  &:focus-visible {
    outline: none;
    background-color: var(--ag-color-primary);
  }

  &.is-edge-collapsed {
    right: 0;
  }
}
</style>
