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
  <div class="stage-top-bar">
    <div class="top-title-wrapper">
      <div class="title">
        {{ t('环境概览') }}
      </div>
      <div class="model-type">
        <div
          v-for="item in modeList"
          :key="item.key"
          class="item"
          :class="[{ active: item.key === mode }]"
          @click="() => switchMode(item)"
        >
          {{ item?.text }}
        </div>
      </div>
    </div>
    <!-- 详情模式环境 -->
    <div
      v-if="mode === 'detail-mode'"
      class="stage-list-container"
    >
      <ul
        class="stage-list"
        :style="{ transform: `translateX(${scrollState.offset}px)` }"
      >
        <li
          v-for="item in displayStageList"
          :key="item.stage.id"
          class="stage-item"
          :title="item.stage.name"
          :class="{ active: stageId === item.stage.id }"
          @click="() => handleChangeStage(item.stage)"
        >
          <Spinner
            v-if="item.status === 'doing'"
            fill="#3A84FF"
          />
          <span
            v-else
            v-bk-tooltips="{
              content: item.statusText,
              disabled: !item.statusText,
            }"
            class="dot"
            :class="[item.status]"
          />
          <span>{{ item.stage.name }}</span>
        </li>
      </ul>

      <AgIcon
        v-if="scrollState.isShowIcon"
        v-bk-tooltips="{ content: t('已显示最前'), disabled: prevDisabled }"
        name="pa-arrow-left"
        :class="[prevDisabled ? 'is-enabled' : '']"
        @click="handlePrev"
      />
      <AgIcon
        v-if="scrollState.isShowIcon"
        v-bk-tooltips="{ content: t('没有更多了'), disabled: nextDisabled }"
        name="ps-arrow-right"
        :class="[nextDisabled ? 'is-enabled' : '']"
        @click="handleNext"
      />
      <!-- 添加环境 -->
      <BkButton
        v-if="!gatewayStore.isProgrammableGateway"
        text
        class="ml-28px"
      >
        <AgIcon
          v-bk-tooltips="t('新建环境')"
          name="add-small"
          size="28"
          class="hover:color-#3a84ff"
          @click="handleAddStage"
        />
      </BkButton>
    </div>

    <!-- 新建/编辑环境 -->
    <CreateStage
      ref="stageSidesliderRef"
      @done="handleCreateDone"
    />
  </div>
</template>

<script setup lang="ts">
import { Spinner } from 'bkui-vue/lib/icon';
import { getStageStatus, getStageStatusText } from '@/utils/stage-status';
import { useGateway } from '@/stores/useGateway';
import CreateStage from '@/views/stage-management/overview/components/CreateStage.vue';
import type { IStageWithPaasInfo } from '@/types/stage';
import type { OverviewMode } from '../hooks/use-stage-overview';

interface IProps {
  stageId: number | string
  stageList?: IStageWithPaasInfo[]
}

const mode = defineModel<OverviewMode>('mode', { default: 'card-mode' });

const {
  stageId,
  stageList = [],
} = defineProps<IProps>();

const emit = defineEmits<{
  'change-stage': [stageId: number]
  'created': [void]
}>();

const { t } = useI18n();
const gatewayStore = useGateway();

const prevDisabled = shallowRef(false);
const nextDisabled = shallowRef(true);

// 新建环境
const stageSidesliderRef = useTemplateRef('stageSidesliderRef');

// 滚动数据
const scrollState = ref({
  position: 'left',
  offset: 24,
  width: 0,
  containerWidth: 0,
  isShowIcon: false,
});

// 最大偏移量
const maxScrollLeft = shallowRef(0);
// 单次滚动偏移量
const curScrollOffset = 200;
const envContainerElement = shallowRef<HTMLElement | null>(null);
const envListElement = shallowRef<HTMLElement | null>(null);
// 左侧按钮宽度
const leftIconWidth = 24;
// 窗口拖动是否为拖大
const isWiden = shallowRef(false);
let isNextClick = false;

const modeList: {
  key: OverviewMode
  text: string
}[] = [
  {
    key: 'card-mode',
    text: t('缩略模式'),
  },
  {
    key: 'detail-mode',
    text: t('详情模式'),
  },
];

const displayStageList = computed(() =>
  stageList.map((stage) => {
    const status = getStageStatus(stage, gatewayStore.isProgrammableGateway);
    return {
      stage,
      status,
      statusText: getStageStatusText(status),
    };
  }));

// 监听环境列表与展示模式变化，在详情模式下更新对应 DOM 滚动尺寸
watch(
  [() => stageList, () => mode.value],
  async ([, currentMode]) => {
    if (currentMode !== 'detail-mode') {
      return;
    }
    await nextTick(() => {
      // 容器
      envContainerElement.value = document.querySelector('.stage-list-container') as HTMLElement;
      scrollState.value.containerWidth = envContainerElement.value?.offsetWidth || 0;

      // 环境列表元素
      envListElement.value = document.querySelector('.stage-list-container .stage-list') as HTMLElement;
      scrollState.value.width = envListElement.value?.offsetWidth || 0;

      calculateMaxScroll();
    });
  },
  { immediate: true },
);

// 切换模式
const switchMode = (item: typeof modeList[number]) => {
  mode.value = item.key;
  if (item.key === 'detail-mode' && stageList.length && !stageList.some(stage => stage.id === Number(stageId))) {
    emit('change-stage', stageList[0].id);
  }
};

// 切换环境
const handleChangeStage = (stage: IStageWithPaasInfo) => {
  emit('change-stage', stage.id);
};

const handleAddStage = () => {
  stageSidesliderRef.value?.handleShowSideslider('add');
};

// 获取最大偏移量/拖动偏移量
function calculateMaxScroll() {
  if (envListElement.value === null) {
    envListElement.value = document.querySelector('.stage-list-container .stage-list') as HTMLElement;
  }
  const actionbuts = 52;
  const previousMaxScrollLeft = maxScrollLeft.value;
  if (envListElement.value?.scrollWidth && envContainerElement.value?.clientWidth) {
    maxScrollLeft.value = (envListElement.value.scrollWidth - envContainerElement.value.clientWidth) + actionbuts;
  }

  // 当元素滚动到最右侧，拖动窗口列表需要跟随滚动
  if (isWiden.value && scrollState.value.isShowIcon && isNextClick) {
    const curMaxScrollLeft = maxScrollLeft.value - leftIconWidth;
    if (scrollState.value.offset <= -previousMaxScrollLeft && curMaxScrollLeft > previousMaxScrollLeft) {
      scrollState.value.offset -= curMaxScrollLeft - previousMaxScrollLeft;
    }
    else {
      // 更新当前位置以避免超出新的滚动边界值
      scrollState.value.offset = Math.max(scrollState.value.offset, -curMaxScrollLeft);
    }
    if (scrollState.value.offset > leftIconWidth) {
      scrollState.value.offset = leftIconWidth;
    }
  }
}

// 左侧点击滚动
const handlePrev = () => {
  if (scrollState.value.offset < leftIconWidth) {
    scrollState.value.offset = Math.min(scrollState.value.offset + curScrollOffset, leftIconWidth);
    prevDisabled.value = true;
  }
  else {
    prevDisabled.value = false;
    nextDisabled.value = true;
  }
};

// 右侧点击滚动
const handleNext = () => {
  // 边界判断
  if (Math.abs(scrollState.value.offset) < maxScrollLeft.value) {
    scrollState.value.offset = Math.max(scrollState.value.offset - curScrollOffset, -maxScrollLeft.value);
    isNextClick = true;
    nextDisabled.value = true;
  }
  else {
    isNextClick = true;
    nextDisabled.value = false;
    prevDisabled.value = true;
  }
};

const handleCreateDone = () => {
  emit('created');
};
</script>

<style lang="scss" scoped>
.stage-top-bar {
  position: absolute;
  top: -1px;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: calc(100% - 48px);
  height: 52px;
  background: var(--ag-bg-surface);

  .top-title-wrapper {
    display: flex;
    flex-shrink: 0;
    align-items: center;
    width: 326px;
  }

  .title {
    font-size: var(--ag-font-size-md);
    color: var(--ag-text-primary);
  }

  .model-type {
    display: flex;
    align-items: center;
    height: 32px;
    padding: 4px;
    margin-right: 8px;
    margin-left: 18px;
    color: var(--ag-text-regular);
    background: var(--ag-bg-hover);
    border-radius: var(--ag-radius-sm);

    .item {
      padding: 0 10px;
      font-size: var(--ag-font-size-xs);
      line-height: 24px;

      &:hover {
        cursor: pointer;
      }

      &.active {
        color: var(--ag-color-primary);
        background: var(--ag-bg-surface);
        border-radius: var(--ag-radius-sm);
      }
    }
  }

  .stage-list-container {
    position: relative;
    display: flex;
    flex: 1;
    min-width: 360px;
    height: 100%;
    overflow: hidden;
  }

  .stage-list {
    position: relative;
    display: flex;
    height: 100%;
    transform: translateX(24px);
    transition: all var(--ag-transition-slow);

    .stage-item {
      box-sizing: border-box;
      display: flex;
      flex-shrink: 0;
      align-items: center;
      justify-content: center;
      width: 100px;
      height: 100%;
      padding: 0 5px;
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-regular);
      cursor: pointer;

      span {
        display: inline-block;
        padding-left: 6px;
        overflow: hidden;
        text-overflow: ellipsis;
        text-align: center;
        white-space: nowrap;
      }

      .dot {
        width: 8px;
        height: 8px;
        border-radius: var(--ag-radius-full);

        &.success {
          background: var(--ag-color-success-light);
          border: 1px solid #3fc06d;
        }

        &.unreleased {
          background: var(--ag-bg-hover);
          border: 1px solid var(--ag-border-color-strong);
        }

        &.delist {
          background: var(--ag-bg-hover);
          border: 1px solid var(--ag-border-color-strong);
        }

        &.failure {
          background: var(--ag-color-danger-light);
          border: 1px solid var(--ag-color-danger);
        }
      }

      &:hover {
        background-color: var(--ag-color-primary-lighter);
      }

      &.active {
        font-weight: bold;
        color: var(--ag-color-primary);
        background-color: var(--ag-color-primary-lighter);
        border-top: 3px solid var(--ag-color-primary);
      }
    }
  }

  .icon-ag-pa-arrow-left,
  .icon-ag-ps-arrow-right {
    position: absolute;
    top: 50%;
    right: 0;
    height: 52px;
    background: var(--ag-bg-surface);
    transform: translateY(-50%);
  }

  .icon-ag-pa-arrow-left,
  .icon-ag-ps-arrow-right {
    width: 24px;
    font-size: var(--ag-font-size-md);
    font-weight: 700;
    line-height: 51px;
    color: var(--ag-text-muted);
    cursor: not-allowed;
  }

  .icon-ag-pa-arrow-left {
    left: 0;
    box-shadow: 4px 0 8px 0 #0000001a;
  }

  .icon-ag-ps-arrow-right {
    right: 28px;
    box-shadow: -4px 0 8px 0 #0000001a;
  }

  .is-enabled {
    cursor: pointer;

    &:hover {
      color: var(--ag-color-primary);
      background: var(--ag-color-primary-lighter);
    }
  }
}
</style>
