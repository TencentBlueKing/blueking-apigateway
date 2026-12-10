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
  <section class="skill-base-info">
    <div class="header">
      <div class="flex items-center gap-8px min-w-0">
        <div class="title truncate">
          {{ skill.title }}
        </div>
        <BkTag
          v-if="showKind"
          :theme="skill.kind === 'gateway' ? 'info' : 'success'"
        >
          {{ skill.kind === 'gateway' ? t('网关') : t('平台内置') }}
        </BkTag>
        <BkTag
          theme="info"
        >
          v{{ skill.version }}
        </BkTag>
        <BkTag
          v-if="skill.status === 'archived'"
          theme="warning"
          class="h-18px"
        >
          {{ t('已归档') }}
        </BkTag>
      </div>
    </div>
    <div class="info-content">
      <div class="info-column">
        <div class="info-item">
          <div class="label">
            ID:
          </div>
          <div class="value">
            <span class="truncate">{{ skill.skillId }}</span>
            <AgIcon
              name="copy"
              size="16"
              class="icon-btn"
              @click="copy(skill.skillId)"
            />
          </div>
        </div>
        <div class="info-item">
          <div class="label">
            {{ t('关联网关') }}:
          </div>
          <div class="value">
            <div
              v-if="visibleGateways.length || hiddenGateways.length"
              class="gateway-list"
            >
              <span
                v-for="gateway in visibleGateways"
                :key="gateway.name"
                class="gateway-pair"
              >
                <span>{{ getGatewayDisplayName(gateway) }}</span>
                <span
                  v-if="hasDistinctDisplayName(gateway)"
                  class="gateway-id"
                >
                  ({{ gateway.name }})
                </span>
              </span>
              <template v-if="hiddenGateways.length">
                <span class="color-#979ba5 ml-8px">...</span>
                <BkPopover
                  theme="light"
                  placement="top"
                >
                  <span class="gateway-more">+{{ hiddenGateways.length }}</span>
                  <template #content>
                    <div
                      v-for="gateway in hiddenGateways"
                      :key="gateway.name"
                      class="gateway-pair gateway-popover-item"
                    >
                      <span class="ag-dot w-4px h-4px mr-4px" />
                      <span>{{ getGatewayDisplayName(gateway) }}</span>
                      <span
                        v-if="hasDistinctDisplayName(gateway)"
                        class="gateway-id"
                      >
                        ({{ gateway.name }})
                      </span>
                    </div>
                  </template>
                </BkPopover>
              </template>
            </div>
            <span
              v-else
              class="muted"
            >
              --
            </span>
          </div>
        </div>
        <div class="info-item">
          <div class="label">
            {{ t('描述') }}:
          </div>
          <div class="value">
            <span
              v-bk-tooltips="{
                content: skill.description || '--',
                placement: 'top-start',
                disabled: !descriptionOverflow,
                extCls: 'max-w-[calc(100%-450px)] break-all'
              }"
              class="truncate description"
              @mouseenter="handleDescriptionMouseEnter"
              @mouseleave="handleDescriptionMouseLeave"
            >
              {{ skill.description || '--' }}
            </span>
          </div>
        </div>
      </div>
      <div class="info-column">
        <div class="info-item">
          <div class="label">
            {{ t('标签') }}:
          </div>
          <div class="value">
            <template v-if="skill.tags?.length">
              <BkTag
                v-for="tag in skill.tags || []"
                :key="tag"
              >
                {{ tag }}
              </BkTag>
            </template>
            <span
              v-else
              class="muted"
            >
              --
            </span>
          </div>
        </div>
        <div class="info-item">
          <div class="label">
            {{ t('版本发布于') }}:
          </div>
          <div class="value">
            {{ skill.publishedAt || '--' }}
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script lang="ts" setup>
import type { IMarketSkillView } from '@/types/skill';
import { copy } from '@/utils/copy';
import { getGatewayDisplayName, hasDistinctDisplayName } from '@/utils/gateway-name';

interface IProps {
  skill: IMarketSkillView
  showKind?: boolean
}

const { skill, showKind = true } = defineProps<IProps>();

const { t } = useI18n();

const MAX_VISIBLE_GATEWAYS = 3;

const visibleGateways = computed(() => skill?.relatedGateways?.slice(0, MAX_VISIBLE_GATEWAYS) ?? []);
const hiddenGateways = computed(() => skill?.relatedGateways?.slice(MAX_VISIBLE_GATEWAYS) ?? []);

const descriptionOverflow = ref(false);

// 描述单行展示，仅在实际溢出时才展示 tooltip
const handleDescriptionMouseEnter = (e: MouseEvent) => {
  const target = e.currentTarget as HTMLElement;
  descriptionOverflow.value = target.scrollWidth > target.clientWidth;
};

const handleDescriptionMouseLeave = () => {
  descriptionOverflow.value = false;
};
</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

.skill-base-info {
  @include surface-card;

  padding: 16px;
  margin-bottom: 16px;

  .header {
    display: flex;
    align-items: center;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--ag-border-color);

    .title {
      font-size: var(--ag-font-size-md);
      font-weight: 700;
      color: var(--ag-text-primary);
    }
  }

  .info-content {
    display: grid;
    grid-template-columns: max-content minmax(0, 2fr) max-content minmax(0, 1fr);
    grid-auto-flow: row dense;
    align-items: baseline;
    padding: 9px 0 0 24px;

    .info-column {
      display: contents;

      &:first-child {
        .label {
          grid-column: 1;
        }

        .value {
          grid-column: 2;
        }
      }

      &:last-child {
        .label {
          grid-column: 3;
          padding-left: 24px;
        }

        .value {
          grid-column: 4;
        }
      }
    }

    .info-item {
      display: contents;
      font-size: var(--ag-font-size-xs);
      line-height: 32px;

      .label {
        margin-right: 8px;
        color: var(--ag-text-secondary);
        text-align: right;
      }

      .value {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        align-items: center;
        min-width: 0;
        min-height: 32px;
        color: var(--ag-text-primary);
      }

      // 描述固定单行，超出部分省略并配合 tooltip 展示完整内容

      .description {
        flex: 1;
        min-width: 0;
      }
    }

    .gateway-list {
      display: flex;
      flex-wrap: wrap;
      row-gap: 4px;
      align-items: center;
    }

    .gateway-more {
      padding: 0 4px;
      font-size: var(--ag-font-size-xs);
      line-height: 20px;
      color: var(--ag-color-primary);
      cursor: pointer;
      border-radius: var(--ag-radius-sm);
    }

    .gateway-pair {
      display: flex;
      gap: 4px;
      align-items: center;

      & + &::before {
        margin-right: 4px;
        margin-left: 4px;
        content: ',';
      }

      .gateway-id {
        font-size: var(--ag-font-size-xs);
        line-height: 20px;
        color: var(--ag-text-muted);
      }

      &.gateway-popover-item {
        display: flex;
        line-height: 24px;
      }
    }

    .icon-btn {
      color: var(--ag-color-primary);
      cursor: pointer;
    }

    .muted {
      color: var(--ag-text-muted);
    }
  }
}

</style>
