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
  <CardContainer>
    <div class="stage-card-item">
      <div class="card-header">
        <div
          v-if="!loading"
          class="status-indicator"
          :style="{ top: status === 'doing' ? '4px' : '9px' }"
        >
          <Spinner
            v-if="status === 'doing'"
            class="text-16px color-#3a84ff"
          />
          <div
            v-else
            v-bk-tooltips="{
              content: getStageStatusText(status),
              disabled: !getStageStatusText(status),
            }"
            class="dot"
            :class="[status]"
          />
        </div>
        <div class="name">
          {{ stage.name }}
        </div>
      </div>
      <div class="card-main">
        <div class="text-info">
          <div class="row url">
            <div class="label">
              {{ t('访问地址') }}：
            </div>
            <div
              v-bk-tooltips="getStageUrl(stage.name)"
              class="value"
            >
              {{ getStageUrl(stage.name) }}
            </div>
          </div>
          <div class="row version">
            <div class="label">
              {{ t('当前资源版本') }}：
            </div>
            <div
              v-if="status === 'unreleased'"
              class="value"
            >
              <BkTag
                size="small"
                class="font-normal"
                theme="warning"
              >
                {{ t('未发布') }}
              </BkTag>
            </div>
            <div
              v-else
              class="value"
            >
              <BkBadge
                v-if="!gatewayStore.isProgrammableGateway && stage.new_resource_version"
                v-bk-tooltips="{
                  content: t('有新版本 {version} 可以发布', { version: stage.new_resource_version || '--'}),
                }"
                :count="999"
                dot
                position="top-right"
                theme="danger"
              >
                <span>{{ stage.resource_version.version || '--' }}</span>
              </BkBadge>
              <span v-else>{{ stage.resource_version.version || '--' }}</span>
              <!-- 发布失败 -->
              <span
                v-if="status === 'failure'"
                class="suffix"
                :class="[status]"
              >{{ t('（{version} 版本发布失败，', {
                version: stage.paasInfo?.latest_deployment?.version
                  || stage.paasInfo?.version
                  || stage?.publish_version
                  || '--'
              }) }}<span><BkButton
                text
                theme="primary"
                @click.stop="handleCheckLog"
              >{{
                t('查看日志')
              }}</BkButton></span>）</span>
              <!-- 发布中 -->
              <span
                v-else-if="status === 'doing'"
                class="suffix"
              >（<span
                class="font-bold"
              >{{
                stage.paasInfo?.latest_deployment?.version || stage.publish_version || '--'
              }}</span>{{ t('版本正在发布中，') }}<span><BkButton
                text
                theme="primary"
                @click.stop="handleCheckLog"
              >{{
                t('查看日志')
              }}</BkButton></span>）</span>
              <!-- 发布成功 -->
              <span
                v-else
                v-bk-tooltips="{
                  content: t('于 {time} 发布成功', { time: stage.release.created_time || '--' }),
                }"
                class="suffix"
              >{{ t('（于 {time} 发布成功）', {
                time: stage.release.created_time || '--'
              }) }}</span>
            </div>
          </div>
        </div>
        <div>
          <BkButton
            v-bk-tooltips="actionTooltipConfig"
            class="mr-12px"
            size="small"
            theme="primary"
            :disabled="isActionDisabled"
            :loading="status === 'doing'"
            @click.stop="handlePublishClick"
          >
            {{ t('发布资源') }}
          </BkButton>
          <BkButton
            v-bk-tooltips="actionTooltipConfig"
            size="small"
            :disabled="isUnlistDisabled"
            :loading="status === 'doing'"
            @click.stop="handleDelistClick"
          >
            {{ t('下架') }}
          </BkButton>
        </div>
      </div>
      <template v-if="featureFlagStore.flags.ENABLE_RUN_DATA_METRICS">
        <div class="divider" />
        <div
          class="card-chart"
          @click.stop="handleChartClick"
        >
          <div
            :class="{ 'empty-state': stage.status === 0 }"
            class="request-counter"
          >
            <div class="label">
              {{ t('总请求数') }}
            </div>
            <div class="value">
              {{ stage.status === 0 ? t('尚未发布，无数据') : requestCount }}
            </div>
          </div>
          <div class="flex-1 min-w-0">
            <StageCardLineChart
              :data="isUnreleased ? EMPTY_CHART_DATA : data"
              :mount-id="chartMountId"
              :tone="isUnreleased ? 'unreleased' : 'zero'"
            />
          </div>
        </div>
      </template>
    </div>
  </CardContainer>
</template>

<script lang="ts" setup>
import { Spinner } from 'bkui-vue/lib/icon';
import StageCardLineChart from './StageCardLineChart.vue';
import { getStageStatusText } from '@/utils/stage-status';
import { queryMetricsInstant, queryMetricsRange } from '@/services/source/gateway/metrics';
import type { IStageListItem } from '@/types/stage';
import { getProgrammableStageDetail } from '@/services/source/gateway/programmable';
import dayjs from 'dayjs';
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { debounce, uniqueId } from 'lodash-es';
import CardContainer from './CardContainer.vue';

type IPaasInfo = Awaited<ReturnType<typeof getProgrammableStageDetail>>;

interface IStageItem extends IStageListItem { paasInfo?: IPaasInfo }

interface IProps {
  stage: IStageItem
  loading?: boolean
}

const {
  stage,
  loading = false,
} = defineProps<IProps>();

const emit = defineEmits<{
  'check-log': [void]
  'publish': [void]
  'delist': [void]
}>();

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const gatewayStore = useGateway();
const envStore = useEnv();
const featureFlagStore = useFeatureFlag();

const EMPTY_CHART_DATA: number[] = [];
const data = ref<number[]>([]);
const requestCount = ref(0);
const chartMountId = uniqueId('stage-chart-');
// 未发布环境使用空数组（灰线占位），已发布但无请求量使用全 0 数据（绿线占位）
const isUnreleased = computed(() => stage.status === 0);

const gatewayId = computed(() => Number(route.params.id));

const status = computed(() => {
  if (!stage) {
    return '';
  }
  if (gatewayStore.isProgrammableGateway) {
    if (stage.paasInfo?.status === 'doing'
      || stage.paasInfo?.status === 'pending'
      || stage.paasInfo?.latest_deployment?.status === 'doing'
      || stage.paasInfo?.latest_deployment?.status === 'pending') {
      return 'doing';
    }
    // 未发布
    if (stage.status === 0 || stage.release?.status === 'unreleased') {
      return 'unreleased';
    }
    return stage.paasInfo?.status
      || stage.paasInfo?.latest_deployment?.status
      || stage.release?.status
      || '';
  }
  // 未发布
  if (stage.status === 0 || stage.release?.status === 'unreleased') {
    return 'unreleased';
  }
  return stage.release?.status;
});

// 发布操作是否禁用
const isActionDisabled = computed(() => {
  return status.value === 'doing' || !!stage.publish_validate_msg;
});

// 下架操作是否禁用
const isUnlistDisabled = computed(() => {
  return status.value === 'doing' || status.value === 'unreleased' || !!stage.publish_validate_msg;
});

const actionTooltipConfig = computed(() => {
  if (status.value === 'doing') {
    return {
      content: t('发布中'),
      disabled: false,
    };
  }
  if (stage.publish_validate_msg) {
    return {
      content: stage.publish_validate_msg,
      disabled: false,
    };
  }
  return { disabled: true };
});

const fetchMetrics = debounce(() => {
  if (stage.status === 1) {
    Promise.all([
      getRequestCount(),
      getRequestTrend(),
    ]);
  }
}, 300);

watch(
  () => stage,
  () => {
    if (!stage || !featureFlagStore.flags.ENABLE_RUN_DATA_METRICS) {
      return;
    }
    fetchMetrics();
  },
  {
    immediate: true,
    deep: true,
  },
);

async function getRequestCount() {
  const now = dayjs().unix();
  const sixHoursAgo = now - 6 * 60 * 60;
  const { instant } = await queryMetricsInstant(gatewayId.value, {
    stage_id: stage.id,
    time_start: sixHoursAgo,
    time_end: now,
    metrics: 'requests_total',
  });
  requestCount.value = Number(instant ?? 0);
}

async function getRequestTrend() {
  if (!featureFlagStore.flags.ENABLE_RUN_DATA_METRICS) {
    return;
  }
  const now = dayjs().unix();
  const sixHoursAgo = now - 6 * 60 * 60;

  const { series } = await queryMetricsRange(gatewayId.value, {
    stage_id: stage.id,
    time_start: sixHoursAgo,
    time_end: now,
    metrics: 'requests',
  });

  const seriesDataPoints = series?.[0]?.datapoints ?? [];
  const results = [] as number[];
  let count = 0;

  seriesDataPoints.forEach((dataPoint, index) => {
    count += (dataPoint[0] || 0);
    if (index % 12 === 11) {
      results.push(count);
      count = 0;
    }
  });

  while (results.length < 6) {
    results.push(0);
  }

  data.value = results;
}

const handleCheckLog = () => {
  emit('check-log');
};

// 访问地址
const getStageUrl = (name: string) => {
  const keys: Record<string, string> = {
    api_name: gatewayStore.currentGateway?.name || '--',
    stage_name: name,
    resource_path: '',
  };

  let url = envStore.env.BK_API_RESOURCE_URL_TMPL;

  for (const name of Object.keys(keys)) {
    const reg = new RegExp(`{${name}}`);
    url = url?.replace(reg, keys[name]);
  }
  return url;
};

const handlePublishClick = () => {
  emit('publish');
};

const handleDelistClick = () => {
  emit('delist');
};

const handleChartClick = () => {
  router.push({
    name: 'Dashboard',
    query: {
      time_span: 'now-6h',
      stage_id: stage.id,
    },
  });
};

</script>

<style lang="scss" scoped>
.stage-card-item {
  padding: 16px 24px 8px 44px;
  font-size: var(--ag-font-size-xs);

  .card-header {
    position: relative;
    margin-bottom: 4px;

    .name {
      font-size: var(--ag-font-size-md);
      font-weight: 700;
      line-height: 22px;
      color: var(--ag-text-primary);
      letter-spacing: 0;
    }

    .status-indicator {
      position: absolute;
      top: 9px;
      left: -22px;

      &:has(.dot) {
        left: -15px;
      }

      .dot {
        width: 8px;
        height: 8px;
        cursor: pointer;
        background: var(--ag-color-success-light);
        border: 1px solid #3fc06d;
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
    }
  }

  .card-main {
    .text-info {
      margin-bottom: 12px;

      .row {
        display: flex;
        align-items: center;
        font-size: var(--ag-font-size-xs);
        line-height: 28px;
        color: var(--ag-text-primary);

        .label {
          flex-shrink: 0;
        }

        .value {
          .suffix {
            margin-left: 4px;
            color: var(--ag-text-muted);

            &.failure {
              color: var(--ag-color-danger);
            }
          }
        }

        &.url {
          max-width: 430px;

          .value {
            overflow: hidden;
            text-overflow: ellipsis;
            color: var(--ag-text-primary);
            white-space: nowrap;
          }
        }

        &.version {
          max-width: 430px;

          .value {
            overflow: hidden;
            text-overflow: ellipsis;
            font-weight: 700;
            white-space: nowrap;

            :deep(.bk-badge-main .bk-badge.pinned.top-right) {
              top: 10px;
              right: -6px;
            }

            .suffix {
              font-weight: normal;
            }
          }
        }
      }
    }
  }

  .divider {
    height: 1px;
    margin-block: 16px;
    background-color: var(--ag-bg-muted);
  }

  .card-chart {
    display: flex;
    gap: 16px;
    align-items: stretch;
    height: 60px;
    cursor: pointer;

    .request-counter {
      display: flex;
      flex-shrink: 0;
      flex-direction: column;
      gap: 16px;
      align-items: center;

      .label {
        line-height: 16px;
        color: var(--ag-text-regular);
      }

      .value {
        font-size: var(--ag-font-size-md);
        font-weight: 700;
        line-height: 18px;
        color: var(--ag-text-primary);
        text-align: center;
      }

      &.empty-state {
        align-items: flex-start;

        .value {
          font-size: var(--ag-font-size-xs);
          font-weight: normal;
          color: var(--ag-text-muted);
          white-space: nowrap;
        }
      }
    }
  }
}

</style>
