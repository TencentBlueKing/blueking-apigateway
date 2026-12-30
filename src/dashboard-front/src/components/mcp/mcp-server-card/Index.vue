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
    class="ag-mcp-card-wrapper"
    :class="[{
      'is-open': Boolean(server.status),
      'is-checked': isChecked
    }]"
  >
    <section
      v-if="showCheckbox"
      @click.stop
    >
      <BkCheckbox
        v-model="isChecked"
        class="ag-mcp-card-checkbox"
        @change="handleChecked"
      />
    </section>
    <div class="p-23px">
      <header class="w-full flex items-center justify-between lh-1 card-header">
        <!-- mcp启用、停用、精选状态 -->
        <slot name="mcpStatus" />
        <div class="flex items-baseline">
          <div class="w-full flex items-center gap-8px">
            <AgExpandableText
              class="color-#313238 text-16px font-700 break-all mcp-card-title"
              :max-lines="2"
              :font-size="16"
              line-height="24px"
              :show-expand-icon="false"
            >
              <template #description>
                <slot name="title">
                  {{ server?.title }}
                </slot>
              </template>
            </AgExpandableText>
            <div
              v-if="isEnabledOAuth"
              v-bk-tooltips="oauth2Tooltip"
              class="external-oauth-tag bg-#e1ecff"
            >
              <AgIcon
                name="deqiu"
                size="14"
                color="#3a84ff"
              />
            </div>
            <div
              v-if="isEnablePersonalClient"
              v-bk-tooltips="personalClientTooltip"
              class="external-oauth-tag bg-#e1ecff"
            >
              <AgIcon
                name="key-fill"
                size="14"
                color="#3a84ff"
              />
            </div>
            <slot name="externalTag" />
          </div>
        </div>
        <div
          v-if="showActions"
          class="header-actions"
        >
          <div class="mx-8px">
            <BkButton
              v-if="server.status"
              size="small"
              text
              class="operate-icon"
              @click.stop="handleEditClick"
            >
              <AgIcon
                name="edit-small"
                size="24"
              />
              {{ t("编辑") }}
            </BkButton>
            <BkButton
              v-else
              size="small"
              text
              class="operate-icon"
              @click.stop="handleEnableClick"
            >
              <AgIcon
                name="yuan-tishi"
                size="14"
                class="mr-4px"
              />
              {{ t("启用") }}
            </BkButton>
          </div>
          <div
            class="dropdown-wrapper"
            @click.stop="preventDefault"
          >
            <BkDropdown
              trigger="hover"
              :popover-options="{
                trigger: 'hover',
              }"
            >
              <AgIcon
                class="flex items-center justify-center w-16px h-16px cursor-pointer dropdown-wrapper-icon"
                name="more-fill"
                size="18"
              />
              <template #content>
                <BkDropdownMenu
                  :popover-options="{
                    clickContentAutoHide: true,
                    hideIgnoreReference: true,
                  }"
                >
                  <BkDropdownItem
                    v-if="!server.status"
                    @click.stop="handleEditClick"
                  >
                    <BkButton
                      size="small"
                      text
                    >
                      {{ t("编辑") }}
                    </BkButton>
                  </BkDropdownItem>
                  <BkDropdownItem
                    v-if="Boolean(server.status)"
                    @click.stop="handleSuspendClick"
                  >
                    <BkButton
                      size="small"
                      text
                    >
                      {{ t("停用") }}
                    </BkButton>
                  </BkDropdownItem>
                  <BkDropdownItem
                    v-bk-tooltips="{
                      content: t('请先停用再删除'),
                      disabled: !server.status,
                    }"
                    :class="[{'cursor-not-allowed!': Boolean(server.status) }]"
                    @click.stop="handleDeleteClick"
                  >
                    <BkButton
                      :disabled="Boolean(server.status)"
                      text
                    >
                      {{ t("删除") }}
                    </BkButton>
                  </BkDropdownItem>
                  <BkDropdownItem
                    v-if="Boolean(server.status)"
                    @click.stop="handleCopyConfigClick"
                  >
                    <BkButton
                      size="small"
                      text
                    >
                      {{ t("复制配置") }}
                    </BkButton>
                  </BkDropdownItem>
                  <BkDropdownItem
                    v-if="featureFlagStore.flags.ENABLE_MCP_SERVER_OBSERVABILITY"
                    @click.stop="handleNavObservability"
                  >
                    <BkButton
                      size="small"
                      text
                    >
                      {{ t("可观测") }}
                    </BkButton>
                  </BkDropdownItem>
                </BkDropdownMenu>
              </template>
            </BkDropdown>
          </div>
        </div>
      </header>

      <AgExpandableText
        class="color-#979ba5 text-12px lh-20px mt-2px break-all"
        :show-expand-icon="false"
        :max-lines="1"
        :font-size="12"
        line-height="20px"
      >
        <template #description>
          <slot name="name">
            {{ server.name }}
          </slot>
        </template>
      </AgExpandableText>

      <div class="flex flex-wrap gap-8px items-baseline mt-12px">
        <BkTag
          v-if="server?.stage?.name"
          class="server-tag max-w-full bg-#e1ecff color-#1768ef hover:bg-#e1ecff"
        >
          <span
            v-overflow-tips
            class="tag-label"
          >
            {{ server?.stage?.name }}
          </span>
        </BkTag>

        <BkTag
          v-if="showPublic"
          :theme="server?.is_public ? 'success' : 'warning'"
        >
          {{ server?.is_public ? t('公开') : t('不公开') }}
        </BkTag>

        <template v-if="categoriesFilter?.length">
          <template
            v-for="category of categoriesFilter"
            :key="category.id"
          >
            <BkTag class="server-tag max-w-full color-#313238">
              <span
                v-overflow-tips
                class="tag-label"
              >
                {{ category.display_name }}
              </span>
            </BkTag>
          </template>
        </template>
      </div>

      <div class="divider" />

      <div class="mb-57px">
        <AgExpandableText
          v-if="server?.description"
          class="color-#4d4f56 text-12px lh-20px break-all"
          :show-expand-icon="false"
          line-height="20px"
          :font-size="12"
        >
          <template #description>
            <slot name="description">
              {{ server?.description }}
            </slot>
          </template>
        </AgExpandableText>
        <slot name="cardExtra" />
      </div>

      <div class="text-14px lh-20px color-#979ba5 absolute bottom-24px left-24px right-24px mcp-footer-content">
        <div class="flex items-center justify-between text-12px">
          <div
            v-bk-tooltips="{
              content: `${t('发布于')} ${getUtcTimeAgo(server?.updated_time as string)}`,
              disabled: !isOverflow,
            }"
            class="flex items-baseline gap-4px min-w-100px"
            :style="{ maxWidth: `calc(100% - ${operateIconWidth}px)` }"
          >
            <i class="apigateway-icon icon-ag-time-circle color-#979ba5 text-14px" />
            <div
              class="truncate"
              @mouseenter="handleMouseenter"
              @mouseleave="handleMouseleave"
            >
              {{ t("发布于") }} {{ getUtcTimeAgo(server?.updated_time as string) }}
            </div>
          </div>
          <div
            :ref="(el: Element | ComponentPublicInstance | null) => setMapRefs(el, operateIconRefs, 'item-value-')"
            class="flex items-center"
          >
            <slot name="mcpCopyConfig" />
            <slot name="footerMeta">
              <div
                v-bk-tooltips="{
                  content: `${t('工具数量')}: ${String(server?.tools_count)}`,
                }"
                class="flex items-baseline gap-4px"
              >
                <i class="apigateway-icon icon-ag-manual-shoudongchuli color-#979ba5 text-14px" />
                <div class="truncate max-w-60px">
                  {{ server?.tools_count }}
                </div>
              </div>
              <div
                v-if="isEnablePrompt"
                v-bk-tooltips="{
                  content: `${t('Prompt 数量')}: ${String(server?.prompts_count)}`,
                  disabled: !isEnablePrompt,
                }"
                class="flex items-baseline gap-4px ml-16px"
              >
                <i class="apigateway-icon icon-ag-tishici color-#979ba5 text-14px" />
                <div class="truncate max-w-60px">
                  {{ server?.prompts_count }}
                </div>
              </div>
            </slot>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { locale, t } from '@/locales';
import type { IMCPServer, IMCPServerCategory, IMCPServerWithUIState } from '@/types/mcp-server';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { getUtcTimeAgo, setupDayjsLocale } from './day-utc';
import AgExpandableText from '@/components/base/ag-expandable-text/Index.vue';

interface IProps {
  server?: IMCPServerWithUIState
  showActions?: boolean
  showPublic?: boolean
  showCheckbox?: boolean
  oauth2Tooltip?: string
  personalClientTooltip?: string
}

interface IEmits {
  'edit': [id: number]
  'suspend': [id: number]
  'enable': [id: number]
  'delete': [id: number]
  'copy-config': [row: IMCPServerWithUIState]
  'checked': [value: boolean]
}

const {
  server = {} as IMCPServer,
  showActions = true,
  showPublic = true,
  showCheckbox = true,
  oauth2Tooltip = '',
  personalClientTooltip = t('可用个人令牌调用该 MCP Server'),
} = defineProps<IProps>();

const emit = defineEmits<IEmits>();

const featureFlagStore = useFeatureFlag();
const router = useRouter();

const isOverflow = ref(false);
const operateIconWidth = ref(0);
const operateIconRefs: Ref<Map<string, HTMLElement | null>> = ref(new Map());

const isChecked = computed(() => server?.is_checked ?? false);
const isEnablePrompt = computed(() =>
  featureFlagStore?.flags?.ENABLE_MCP_SERVER_PROMPT && (server?.prompts_count ?? 0) > 0);
const isEnablePersonalClient = computed(() =>
  featureFlagStore?.flags?.ENABLE_MCP_SERVER_OAUTH2_PERSONAL_CLIENT && server?.oauth2_personal_client_enabled);
const isEnabledOAuth = computed(() =>
  featureFlagStore?.flags?.ENABLE_MCP_SERVER_OAUTH2_PUBLIC_CLIENT && server?.oauth2_public_client_enabled);
const categoriesFilter = computed(() =>
  (server?.categories ?? []).filter((cg: IMCPServerCategory) => !['Official', 'Featured'].includes(cg.name)));

setupDayjsLocale(locale.value);

const setMapRefs = (
  el: Element | ComponentPublicInstance | null,
  refsMap: Map<string, HTMLElement | null>,
  prefix: string,
) => {
  if (el) {
    refsMap?.set(`${prefix}${server?.id}`, el as HTMLElement);
  }
};

const getOperateWidth = () => {
  nextTick(() => {
    operateIconWidth.value = (operateIconRefs.value.get(`item-value-${server?.id}`)?.offsetWidth ?? 0) + 8 || 0;
  });
};
getOperateWidth();

const handleNavObservability = () => {
  router.push({
    name: 'MCPServerObservability',
    query: {
      mcp_server_name: server.name,
    },
  });
};

const handleEditClick = () => {
  emit('edit', server.id);
};

const handleSuspendClick = () => {
  emit('suspend', server.id);
};

const handleCopyConfigClick = () => {
  emit('copy-config', server);
};

const handleEnableClick = () => {
  emit('enable', server.id);
};

const handleDeleteClick = () => {
  if (server.status) return;
  emit('delete', server.id);
};

const handleChecked = (value: boolean) => {
  emit('checked', value);
};

const handleMouseenter = (e: MouseEvent) => {
  const cell = (e?.target as HTMLElement)?.closest<HTMLElement>('.truncate');
  isOverflow.value = (cell?.scrollWidth ?? 0) > (cell?.clientWidth ?? 0);
};

const handleMouseleave = () => {
  isOverflow.value = false;
};

const preventDefault = (e: MouseEvent) => {
  e.preventDefault();
};

onUnmounted(() => {
  operateIconRefs.value?.clear();
});
</script>

<style lang="scss" scoped>
.ag-mcp-card-wrapper {
  position: relative;
  box-sizing: border-box;
  cursor: pointer;
  background-color: var(--ag-bg-surface);
  border-radius: var(--ag-radius-sm);
  box-shadow: var(--ag-shadow-card);
  isolation: isolate;

  .ag-mcp-card-checkbox {
    position: absolute;
    top: 8px;
    left: 8px;
    z-index: 10;
    opacity: 0%;
    transition: opacity var(--ag-transition-base) ease;
  }

  .card-header {
    .header-actions {
      display: flex;
      align-items: center;

      .dropdown-wrapper {
        width: 0;
        margin-right: 12px;

        &-icon {
          display: flex;
          align-items: center;
          justify-content: center;
          width: 24px;
          height: 24px;
          cursor: pointer;
          border: none;
          border-radius: var(--ag-radius-full);

          &:hover {
            background-color: #e5e6eb;
          }
        }
      }
    }

    :deep(.bk-tag-text) {
      font-size: var(--ag-font-size-xs) !important;
    }
  }

  .operate-icon {
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-muted);
  }

  .divider {
    width: 100%;
    height: 1px;
    margin-block: 16px;
    background-color: var(--ag-bg-muted);
  }

  :deep(.card-header-status) {
    position: absolute;
    top: 0;
    right: 0;
    display: flex;
    gap: 8px;
    align-items: center;
    justify-content: flex-end;
    min-width: 52px;
    height: 22px;
    padding: 0 6px 1px;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-inverse);
    border-radius: 0 var(--ag-radius-sm) 0 99px;

    &.featured {
      min-width: 44px;
    }
  }

  :deep(.external-oauth-tag) {
    position: relative;
    box-sizing: border-box;
    flex-shrink: 0;
    width: 18px !important;
    height: 18px !important;
    font-size: 0;
    line-height: 1;
    border-radius: var(--ag-radius-sm);

    .apigateway-icon {
      position: absolute;
      top: 50%;
      left: 50%;
      transform: translate(-50%, -50%);
    }
  }

  .server-tag {
    max-width: 100%;
  }

  .tag-label {
    display: block;
  }

  &:hover,
  &.is-checked {
    background: linear-gradient(149deg, #d7e8ff 0%, var(--ag-bg-surface) 57.14%);
    border-radius: 0 var(--ag-radius-sm) var(--ag-radius-sm);
    box-shadow: 0 4px 6px 0 #1919291f;

    .operate-icon {
      color: var(--ag-color-primary-hover);
    }

    &.is-open {
      .ag-mcp-card-checkbox {
        opacity: 100%;
      }
    }
  }

  &.is-checked {
    box-shadow: 0 4px 6px 0 #1919291f;

    // 选中态描边需要盖在右上角状态标签之上，否则标签会遮住 border
    &::after {
      position: absolute;
      inset: 0;
      z-index: 20;
      pointer-events: none;
      content: '';
      border: 1px solid var(--ag-color-primary);
      border-radius: inherit;
    }
  }
}
</style>
