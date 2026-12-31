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
  <BkSideslider
    v-model:is-show="isShow"
    ext-cls="publish-event-slider"
    :width="960"
    quick-close
  >
    <template #header>
      <div class="log-details-title">
        <div class="flex items-center mr-8px">
          <div class="text-14px color-#313238 font-700">
            {{ t('发布日志详情') }}
          </div>
          <Divider
            direction="vertical"
            type="solid"
          />
          <div class="text-14px color-#979ba5">
            {{ logDetails?.stage?.name || '--' }}
          </div>
        </div>
        <BkTag
          v-if="logDetails?.status === 'success'"
          theme="success"
        >
          {{ t('发布成功') }}
        </BkTag>
        <BkTag
          v-else-if="logDetails?.status === 'doing'"
          theme="info"
        >
          {{ t('进行中') }}
        </BkTag>
        <BkTag
          v-else-if="logDetails?.status === 'failure'"
          theme="danger"
        >
          {{ t('发布失败') }}
        </BkTag>
        <div class="title-publish-info">
          {{ t('发布版本') }}: <span>{{ logDetails?.resource_version_display }}</span>
        </div>
        <div class="title-publish-info">
          {{ t('耗时') }}:
          <span>
            {{ state.totalDuration.toFixed(2) }} s
          </span>
        </div>
      </div>
    </template>
    <template #default>
      <div class="log-details-main">
        <div class="main-process">
          <div>
            <BkTimeline
              class="mb-20px"
              :list="state.objectSteps"
            />
          </div>
        </div>
        <div class="main-editor">
          <AgCodeEditor
            v-if="isShow"
            :model-value="logBody"
            read-only
          />
        </div>
      </div>
    </template>
  </BkSideslider>
</template>

<script lang="ts" setup>
import dayjs from 'dayjs';
import { Divider, Timeline } from 'bkui-vue';
import { Spinner } from 'bkui-vue/lib/icon';
import { useStage } from '@/stores/useStage';
import { getReleaseEvents } from '@/services/source/gateway/release';
import type { IReleaseHistoryEventRetrieveOutput } from '@/services/types/gateway/release';
import type { Component } from 'vue';
import AgCodeEditor from '@/components/base/ag-code-editor/async';

interface IStep {
  size?: string
  color?: string
  filled?: boolean
  tag?: string
  content?: string
  icon?: typeof Spinner
}

interface IProps { historyId?: number }

const { historyId = undefined } = defineProps<IProps>();

const emit = defineEmits<{
  'release-success': [void]
  'release-doing': [void]
}>();

// bkui-vue@3.0.10 上游组件类型声明与运行时 props 存在偏差，以 Component 声明避免误报
const BkTimeline: Component = Timeline;

const { t } = useI18n();
const route = useRoute();
const stageStore = useStage();

const apigwId = computed(() => +route.params?.id);

const isShow = ref(false);

const logDetails = ref<IReleaseHistoryEventRetrieveOutput>();
const state = reactive({
  objectSteps: [] as IStep[],
  totalDuration: 0,
});
const logBody = ref('');

// 发布日志轮询定时器：同一时间只保留一个
let timeId: ReturnType<typeof setInterval> | undefined;

watch(
  isShow,
  () => {
    if (!isShow.value && logDetails.value?.status === 'success') {
      emit('release-success');
    }
    if (!isShow.value && logDetails.value?.status !== 'success') {
      emit('release-doing');
    }
    if (!isShow.value) {
      stopPolling();
    }
  },
);

watch(
  () => historyId,
  () => {
    if (historyId && isShow.value) {
      // 切换到新的发布记录前先停止旧的轮询，避免多个定时器同时请求
      stopPolling();
      getLogsList();
      timeId = setInterval(() => {
        getLogsList();
      }, 1000 * 2);
    }
  },
);

const stopPolling = () => {
  if (timeId) {
    clearInterval(timeId);
    timeId = undefined;
  }
};

// 获取日志列表
const getLogsList = async () => {
  try {
    const response = await getReleaseEvents(apigwId.value, historyId!);
    stageStore.setDoing(true);
    if (response.status !== 'doing') {
      stageStore.setDoing(false);
      if (['success'].includes(response.status)) {
        emit('release-success');
      }
      stopPolling();
    }

    logDetails.value = response;

    // 整理步骤
    state.objectSteps = [];
    state.totalDuration = 0;
    logBody.value = '';

    // 展示数据面
    if (response.data_plane?.id) {
      logBody.value += `[data_plane: ${response.data_plane.name}]\n\n`;
    }

    const events = response.events || [];
    const eventTemplates = response.events_template || [];

    // 生成步骤节点
    state.objectSteps = eventTemplates.map((eventTemplate) => {
      const step: IStep = {
        size: 'large',
        tag: eventTemplate.description,
      };
      const currentEvents = events.filter(event => event.step === eventTemplate.step);
      let status: 'doing' | 'success' | 'failure';

      // 根据步骤状态赋予不同的图标样式
      if (currentEvents.some(event => event.status === 'failure')) {
        step.color = 'red';
        status = 'failure';
      }
      else if (currentEvents.some(event => event.status === 'success')) {
        step.color = 'green';
        step.filled = true;
        status = 'success';
      }
      else {
        status = 'doing';
        // 整个发布任务在进行中时才处理图标样式
        if (logDetails.value?.status === 'doing') {
          // 给已结束步骤的下一个在 doing 状态的步骤显示加载图标
          const prevEvents = events.filter(event => event.step === eventTemplate.step - 1);
          if (prevEvents.find(event => event.status === 'success' || event.status === 'failure')) {
            step.color = 'blue';
            step.icon = Spinner;
          }
        }
      }

      // 计算每个步骤使用的时间
      const startTime = dayjs(currentEvents.find(event => event.status === 'doing')?.created_time);
      let duration = 0;
      const nextEvents = events.filter(event => event.step === eventTemplate.step + 1);

      // 当前步骤未完成，则计算当前步骤已使用的时间
      if (status === 'doing') {
        duration = dayjs().diff(startTime, 's', true) || 0;
      }
      else {
        // 如果当前步骤已结束，则用下一个步骤的开始时间计算时间差
        if (nextEvents.length) {
          const endTime = dayjs(nextEvents.find(event => event.status === 'doing')?.created_time);
          duration = endTime.diff(startTime, 's', true) || 0;
        }
        else {
          // 没有下一个步骤就用当前步骤自己的 created_time 计算时间差
          const endTime = dayjs(currentEvents.find(event => event.status === 'success' || event.status === 'failure')?.created_time);
          duration = endTime.diff(startTime, 's', true) || 0;
        }
      }

      // 步骤展示文本
      const fixedDuration = +duration.toFixed(2);
      step.content = `<span style="font-size: 12px;">${fixedDuration} s</span>`;
      // 计算总耗时
      state.totalDuration += fixedDuration;

      // 步骤日志
      const stepLogs = currentEvents.map(event => (event.status === 'failure'
        ? `  err_msg: ${event.detail?.err_msg ?? 'unknown error'}`
        : `${event.created_time}  ${event.name}  ${event.status}`));

      logBody.value += `${stepLogs.join('\n')}\n\n`;
      return step;
    });
  }
  catch {
    stopPolling();
  }
};

const showSideslider = () => {
  isShow.value = true;
};

// 侧栏随页面卸载时停止轮询
onBeforeUnmount(() => {
  stopPolling();
});

defineExpose({ showSideslider });
</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

.publish-event-slider {
  @include flex-sideslider;
}

.log-details-title {
  display: flex;
  align-items: center;

  .title-publish-info {
    margin-left: 16px;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-regular);

    span {
      color: #2c2e35;
    }
  }
}

.log-details-main {
  box-sizing: border-box;
  display: flex;
  flex: 1;
  align-items: stretch;
  min-height: 0;
  padding: 24px 8px 24px 24px;

  .main-process {
    box-sizing: border-box;
    flex-shrink: 0;
    width: 270px;
    height: 100%;
    padding: 16px;
    margin-right: 24px;
    overflow-y: auto;
    background-color: var(--ag-bg-page);

    :deep(.bk-timeline .bk-timeline-dot .bk-timeline-icon .bk-timeline-icon-inner>:first-child) {
      font-size: var(--ag-font-size-xl) !important;
    }

    :deep(.bk-timeline .bk-timeline-dot .bk-timeline-section) {
      display: flex;
      align-items: center;
      justify-content: space-between;

      .bk-timeline-title {
        padding-bottom: 0;
        margin-top: 0;
      }
    }

    :deep(.bk-timeline .bk-timeline-dot) {
      padding-bottom: 16px !important;
      border-left: 1px dashed #d8d8d8;

      &:last-child {
        padding-bottom: 0 !important;
        border-left-color: transparent;
      }

      &.bk-timeline-large {
        margin-top: 0;

        &::before {
          top: -10px;
          left: -5px;
          width: 9px;
          height: 9px;
        }
      }

      .bk-timeline-icon {
        top: -12px;
        left: -6px;
        width: 9px;
        height: 9px;
      }
    }
  }

  .main-editor {
    flex: 1;
    min-width: 0;
    height: 100%;
  }
}
</style>
