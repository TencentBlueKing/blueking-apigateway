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
  <div class="observability-time-interval">
    <div>
      <BkSelect
        v-model="interval"
        :input-search="false"
        :clearable="false"
        :filterable="false"
        :popover-options="{
          width: ['off'].includes(interval) ? 'auto' : undefined,
        }"
        @toggle="handleRefreshTimeToggle"
        @change="handleRefreshTimeChange"
      >
        <template #trigger="{ selected }">
          <div class="refresh-time-trigger">
            <div
              v-bk-tooltips="{ content: t('自动刷新间隔') }"
              class="label"
            >
              <AgIcon name="lishijilu" />
            </div>
            <div
              class="value"
              :class="[
                { 'is-active': selected[0]?.label !== 'Off'}
              ]"
            >
              <span
                v-show="selected[0]?.label !== 'Off'"
                class="text"
              >
                {{ selected[0]?.label }}
              </span>
              <AgIcon
                name="down-small"
                class="apigateway-select-icon color-#979ba5"
                :class="{ 'is-open': isOpenInterval }"
              />
            </div>
          </div>
        </template>
        <BkOption
          v-for="inter of INTERVAL_TIME_LIST"
          :id="inter.value"
          :key="inter.value"
          :name="inter.label"
        />
      </BkSelect>
    </div>
    <div class="ml-8px">
      <BkSelect
        v-model="searchParams.step"
        :input-search="false"
        :clearable="false"
        :filterable="false"
        :popover-options="{
          width: ['auto'].includes(searchParams.step ?? '') ? 'auto' : undefined,
        }"
        @toggle="handleStepToggle"
        @change="handleStepChange"
      >
        <template #trigger="{ selected }">
          <div class="refresh-time-trigger">
            <div
              v-bk-tooltips="{ content: t('精度') }"
              class="label"
            >
              <AgIcon name="xuanzejingdu" />
            </div>
            <div
              class="value"
              :class="[
                { 'is-active': selected[0]?.label !== 'Auto'}
              ]"
            >
              <span
                v-show="selected[0]?.label !== 'Auto'"
                class="text"
              >
                {{ selected[0]?.label }}
              </span>
              <AgIcon
                name="down-small"
                class="apigateway-select-icon color-#979ba5"
                :class="{ 'is-open': isOpenStep }"
              />
            </div>
          </div>
        </template>
        <BkOption
          v-for="st of PRECISION_STEPS_LIST"
          :id="st.value"
          :key="st.value"
          :name="st.label"
        />
      </BkSelect>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { t } from '@/locales';
import { INTERVAL_TIME_LIST, PRECISION_STEPS_LIST } from '@/constants';
import { useObservabilityDashboard } from '../observability/use-observability-dashboard';
import AgIcon from '@/components/base/ag-icon/Index.vue';

const {
  interval,
  isOpenStep,
  isOpenInterval,
  searchParams,
  handleStepChange,
  handleRefreshTimeChange,
  handleResetTime,
} = useObservabilityDashboard();

const handleRefreshTimeToggle = (isVisible: boolean) => {
  isOpenInterval.value = isVisible;
};

const handleStepToggle = (isVisible: boolean) => {
  isOpenStep.value = isVisible;
};

// 只修改共享状态；定时器由仪表盘组件根据 interval 启停
const handleResetForm = () => {
  handleResetTime();
};

defineExpose({ handleResetForm });
</script>

<style lang="scss" scoped>
.observability-time-interval {
  display: flex;
  align-items: center;

  .refresh-time-trigger {
    display: flex;
    align-items: center;
    cursor: pointer;
    border: 1px solid var(--ag-border-color-strong);
    border-radius: var(--ag-radius-sm);

    .label {
      min-width: 26px;
      height: 26px;
      font-size: var(--ag-font-size-base);
      line-height: 26px;
      color: #737987;
      text-align: center;
      border-right: 1px solid var(--ag-border-color-strong);
    }

    .value {
      display: flex;
      align-items: center;
      justify-content: space-between;
      height: 26px;
      line-height: 26px;
      cursor: pointer;

      :deep(.bk-input) {
        display: flex;
        align-items: center;
      }

      :deep(.apigateway-select-icon) {
        font-size: var(--ag-font-size-xl) !important;
        color: var(--ag-text-muted);
        transition: transform var(--ag-transition-slow);

        &.is-open {
          transform: rotate(180deg);
        }
      }

      &.is-focus {
        :deep(.bk-input--default) {
          box-shadow: none;
        }
      }

      &.is-active {
        padding: 0 12px;

        .text {
          margin-right: 12px;
        }
      }
    }
  }
}
</style>
