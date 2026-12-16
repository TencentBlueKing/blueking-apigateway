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
    v-model:is-show="renderIsShow"
    :width="1200"
    :title="`${t('资源详情')}【${info.version || ''}】`"
    quick-close
    render-directive="if"
    @hidden="handleHidden"
  >
    <template #default>
      <BkLoading
        :loading="isLoading"
        color="#ffffff"
        :opacity="1"
      >
        <div class="sideslider-content">
          <div class="sideslider-left">
            <BkInput
              v-model="keywords"
              class="mb-12px"
              type="search"
              clearable
            />
            <div class="resource-nav-list">
              <template v-if="filteredResources.length">
                <div
                  v-for="item in filteredResources"
                  :key="item.name"
                  class="resource-nav-item"
                  :class="[
                    currentSource.name === item.name ? 'active' : '',
                  ]"
                  :data-resource-id="item.id"
                  @click="() => changeCurrentSource(item)"
                >
                  <BkOverflowTitle type="tips">
                    <span v-bk-xss-html="renderTitle(item.name)" />
                  </BkOverflowTitle>
                </div>
              </template>
              <BkException
                v-else
                :type="exceptionType"
                scene="part"
                :description="exceptionDesc"
              >
                <div class="search-empty-tips">
                  {{ t('可以尝试 调整关键词 或') }}
                  <span
                    class="color-#3a84ff cursor-pointer"
                    @click="handleClearSearch"
                  >
                    {{ t('清空搜索条件') }}
                  </span>
                </div>
              </BkException>
            </div>
          </div>
          <div
            ref="resource-collapse-wrapper"
            class="sideslider-right"
          >
            <div class="version-collapse-wrapper">
              <BkCollapse
                v-model="openedCollapsePanelNames"
                header-icon="right-shape"
                class="resource-collapse"
              >
                <BkCollapsePanel
                  name="fixed"
                  class="mb-12px"
                >
                  <span class="log-name">{{ t('版本日志') }}</span>
                  <template #content>
                    <div class="pl-32px">
                      <p>{{ info.comment }}</p>
                    </div>
                  </template>
                </BkCollapsePanel>
                <BkCollapsePanel
                  v-for="resource in displayedResources"
                  :key="resource.name"
                  :name="resource.name"
                  :class="`source-${resource.name}`"
                  class="mb-12px"
                >
                  <span
                    :data-name="`resource-${resource.name}`"
                    :data-id="resource.id"
                  >
                    <BkTag :theme="getMethodTheme(resource.method)">
                      {{ resource.method }}
                    </BkTag>
                    <span class="log-name">{{ resource.name }}</span>
                  </span>
                  <template #content>
                    <div>
                      <p class="title mt-15px">
                        {{ t('基本信息') }}
                      </p>
                      <BkContainer
                        class="ag-kv-box"
                        :col="14"
                        :margin="6"
                      >
                        <BkRow v-if="isAIGateway">
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('资源类型') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              <BkTag :theme="resource.kind === 'ai' ? 'info' : 'default'">
                                {{ resource.kind === 'ai' ? t('模型代理 API') : t('普通 API') }}
                              </BkTag>
                            </div>
                          </BkCol>
                        </BkRow>

                        <BkRow>
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('资源名称') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              <BkTag theme="success">
                                {{ resource.name }}
                              </BkTag>
                            </div>
                          </BkCol>
                        </BkRow>

                        <BkRow>
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('资源地址') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              {{ resource.path }}
                            </div>
                          </BkCol>
                        </BkRow>

                        <BkRow>
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('描述') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              {{ resource.description }}
                            </div>
                          </BkCol>
                        </BkRow>

                        <BkRow>
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('标签') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value tags">
                              <template v-if="resource.gateway_label_ids?.length">
                                <BkTag
                                  v-for="tag in getResourceLabels(resource.gateway_label_ids)"
                                  :key="tag.id"
                                >
                                  {{ tag.name }}
                                </BkTag>
                              </template>
                              <template v-else>
                                --
                              </template>
                            </div>
                          </BkCol>
                        </BkRow>

                        <BkRow>
                          <BkCol :span="4">
                            <label class="ag-key">
                              {{ gatewayStore.isResourceAuthV2 ? t('认证类型') : t('认证方式') }}:
                            </label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              {{ getAuthTypeLabel(getAuthConfig(resource), t, gatewayStore.isResourceAuthV2) }}
                            </div>
                          </BkCol>
                        </BkRow>

                        <!-- 只有打开“用户认证”才展示用户认证方式 -->
                        <template v-if="getAuthConfig(resource)?.auth_verified_required">
                          <BkRow>
                            <BkCol :span="4">
                              <label class="ag-key">
                                {{ gatewayStore.isResourceAuthV2 ? t('用户认证方式') : t('个人令牌') }}:
                              </label>
                            </BkCol>
                            <BkCol :span="10">
                              <div class="ag-value">
                                {{ getUserAuthMethodsLabel(getAuthConfig(resource), t, gatewayStore.isResourceAuthV2) }}
                              </div>
                            </BkCol>
                          </BkRow>
                        </template>

                        <BkRow>
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('是否公开') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              {{ resource.is_public ? t('是') : t('否') }}
                            </div>
                          </BkCol>
                        </BkRow>

                        <BkRow v-if="canAllowApplyPermission(resource.is_public, getAuthConfig(resource))">
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('允许申请权限') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              {{ resource.allow_apply_permission ? t('是') : t('否') }}
                            </div>
                          </BkCol>
                        </BkRow>

                        <BkRow v-if="canConfigureResourcePerm(getAuthConfig(resource))">
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('校验应用权限') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              {{ getAuthConfig(resource)?.resource_perm_required ? t('是') : t('否') }}
                            </div>
                          </BkCol>
                        </BkRow>
                      </BkContainer>

                      <p class="title mt-15px">
                        {{ t('请求配置') }}
                      </p>
                      <BkContainer
                        class="ag-kv-box"
                        :col="14"
                        :margin="6"
                      >
                        <BkRow>
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('请求方法') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              <BkTag :theme="getMethodTheme(resource.method)">
                                {{ resource.method }}
                              </BkTag>
                            </div>
                          </BkCol>
                        </BkRow>

                        <BkRow>
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('请求路径') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              {{ resource.path }}
                            </div>
                          </BkCol>
                        </BkRow>

                        <BkRow v-if="resource.kind !== 'ai'">
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('启用 WebSocket') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              {{ resource.enable_websocket ? t('是') : t('否') }}
                            </div>
                          </BkCol>
                        </BkRow>
                      </BkContainer>

                      <template v-if="resource.kind !== 'ai'">
                        <p class="title mt-15px">
                          {{ t('请求参数') }}
                        </p>
                        <div>
                          <BkContainer
                            v-if="!Object.keys(resource.openapi_schema || {}).length
                              || resource.openapi_schema?.none_schema"
                            class="ag-kv-box pb-24px"
                            :col="14"
                            :margin="6"
                          >
                            <BkRow class="mb-0!">
                              <BkCol :span="4">
                                <label class="ag-key invisible">
                                  {{ t('请求方法') }}
                                </label>
                              </BkCol>
                              <BkCol :span="10">
                                <div class="ag-value">
                                  {{ t('该资源无请求参数') }}
                                </div>
                              </BkCol>
                            </BkRow>
                          </BkContainer>
                          <RequestParams
                            v-else
                            :detail="resource"
                            readonly
                          />
                        </div>
                      </template>

                      <template v-if="info.schema_version === '2.0'">
                        <p class="title mt-16px">
                          {{ resource.kind === 'ai' ? t('模型服务配置') : t('后端配置') }}
                        </p>
                        <BkContainer
                          class="ag-kv-box"
                          :col="14"
                          :margin="6"
                        >
                          <BkRow>
                            <BkCol :span="4">
                              <label class="ag-key">
                                {{ resource.kind === 'ai' ? t('模型服务') : t('后端服务') }}:
                              </label>
                            </BkCol>
                            <BkCol :span="10">
                              <div class="ag-value">
                                {{ resource.proxy?.backend?.name }}
                              </div>
                            </BkCol>
                          </BkRow>
                          <template v-if="resource.kind !== 'ai'">
                            <BkRow>
                              <BkCol :span="4">
                                <label class="ag-key">{{ t('请求方法') }}:</label>
                              </BkCol>
                              <BkCol :span="10">
                                <div class="ag-value">
                                  <BkTag :theme="getMethodTheme(getProxyConfig(resource)?.method)">
                                    {{ getProxyConfig(resource)?.method }}
                                  </BkTag>
                                </div>
                              </BkCol>
                            </BkRow>

                            <BkRow>
                              <BkCol :span="4">
                                <label class="ag-key">{{ t('自定义超时时间') }}:</label>
                              </BkCol>
                              <BkCol :span="10">
                                <div class="ag-value">
                                  {{ getProxyConfig(resource)?.timeout }}
                                </div>
                              </BkCol>
                            </BkRow>

                            <BkRow>
                              <BkCol :span="4">
                                <label class="ag-key">{{ t('请求路径') }}:</label>
                              </BkCol>
                              <BkCol :span="10">
                                <div class="ag-value">
                                  {{ getProxyConfig(resource)?.path }}
                                </div>
                              </BkCol>
                            </BkRow>
                          </template>
                        </BkContainer>

                        <template v-if="resource.kind !== 'ai'">
                          <p class="title mt-15px">
                            {{ t('响应参数') }}
                          </p>
                          <div>
                            <ResponseParams
                              v-if="Object.keys(resource.openapi_schema?.responses || {}).length"
                              :detail="resource"
                              readonly
                            />
                            <BkContainer
                              v-else
                              class="ag-kv-box pb-24px"
                              :col="14"
                              :margin="6"
                            >
                              <BkRow class="mb-0!">
                                <BkCol :span="4">
                                  <label class="ag-key invisible">
                                    {{ t('响应参数') }}
                                  </label>
                                </BkCol>
                                <BkCol :span="10">
                                  <div class="ag-value">
                                    {{ t('该资源无响应参数') }}
                                  </div>
                                </BkCol>
                              </BkRow>
                            </BkContainer>
                          </div>
                        </template>
                      </template>

                      <p class="title mt-15px">
                        {{ t('文档') }}
                      </p>
                      <BkContainer
                        class="ag-kv-box"
                        :col="14"
                        :margin="6"
                      >
                        <BkRow>
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('中文文档更新时间') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              {{ resource.doc_updated_time?.zh || '--' }}
                            </div>
                          </BkCol>
                        </BkRow>
                        <BkRow>
                          <BkCol :span="4">
                            <label class="ag-key">{{ t('英文文档更新时间') }}:</label>
                          </BkCol>
                          <BkCol :span="10">
                            <div class="ag-value">
                              {{ resource.doc_updated_time?.en || '--' }}
                            </div>
                          </BkCol>
                        </BkRow>
                      </BkContainer>

                      <template v-if="info.schema_version === '2.0'">
                        <template
                          v-for="plugin in resource.plugins"
                          :key="plugin.id"
                        >
                          <p class="title mt-15px">
                            {{ t('插件') }}: {{ plugin.name }}
                          </p>
                          <ConfigDisplayTable
                            :plugin="plugin"
                            first-col-width="auto"
                          />
                        </template>
                      </template>
                    </div>
                  </template>
                </BkCollapsePanel>
              </BkCollapse>
            </div>
          </div>
        </div>
      </BkLoading>
    </template>
  </BkSideslider>
</template>

<script lang="ts" setup>
import { escapeRegExp } from 'lodash-es';
import { getLabelList } from '@/services/source/gateway/label';
import { getVersionDetail } from '@/services/source/gateway/resource-version';
import type { IDocsOpenAPISchema } from '@/services/types/docs/gateway';
import type {
  IResourceVersionProxyConfig,
  IResourceVersionRetrieveOutput,
} from '@/services/types/gateway/resource-version.ts';
import type { IExtractApiReturn } from '@/services/types/utils.ts';
import { useGateway } from '@/stores/useGateway';
import { getMethodTheme } from '@/enums';
import {
  canAllowApplyPermission,
  canConfigureResourcePerm,
  getAuthTypeLabel,
  getUserAuthMethodsLabel,
  parseResourceAuthConfig,
} from '@/utils/auth-config';
import ConfigDisplayTable from '@/components/plugin/plugin-manage/config-display/Index.vue';
import { RequestParams, ResponseParams } from '@/components/resource-protocol';
import { useInfiniteScroll, useScroll } from '@vueuse/core';
import { Container as BkContainer } from 'bkui-vue';

type IGatewayLabelItem = IExtractApiReturn<typeof getLabelList>[number];
type IVersionResourceRaw = IResourceVersionRetrieveOutput['resources'][number];
interface IVersionResourceItem extends Omit<IVersionResourceRaw, 'proxy' | 'openapi_schema'> {
  proxy?: Omit<IVersionResourceRaw['proxy'], 'config'> & {
    config?: string | IResourceVersionProxyConfig
  }
  openapi_schema?: IDocsOpenAPISchema
}

interface IProps {
  id: number | undefined
  isShow: boolean
}

const { id, isShow } = defineProps<IProps>();

const emits = defineEmits<{ hidden: [void] }>();

const BkRow = BkContainer.Row;
const BkCol = BkContainer.Col;

const { t } = useI18n();
const route = useRoute();
const gatewayStore = useGateway();

const openedCollapsePanelNames = ref<string[]>(['fixed']);
const info = ref<Partial<Omit<IResourceVersionRetrieveOutput, 'resources'>>>({});
const currentSource = ref<Partial<IVersionResourceItem>>({});
const displayedResources = shallowRef<IVersionResourceItem[]>([]);
const rawResources = shallowRef<IVersionResourceItem[]>([]);

// 网关标签
const labels = ref<IGatewayLabelItem[]>([]);

// 按资源绑定的标签 ID 筛选对应标签对象
const getResourceLabels = (labelIds?: number[]) => {
  if (!labelIds?.length) {
    return [];
  }
  return labels.value.filter(label => labelIds.includes(label.id));
};

const exceptionType = ref('empty');
const exceptionDesc = ref(t('暂无数据'));
const keywords = ref('');
const renderIsShow = ref(false);
const isLoading = ref(false);

const resourceCollapseWrapper = useTemplateRef('resource-collapse-wrapper');

// 资源分批加载配置
let resourceTrunkConfig = {
  // 每次渲染 50 条
  chunkSize: 50,
  index: 0,
};

useScroll(resourceCollapseWrapper, {
  onStop: () => {
    const panelEls = Array.from(document.querySelectorAll('.version-collapse-wrapper [data-name^="resource-"]'));
    let topPanel = panelEls.find((el) => {
      const top = el.getBoundingClientRect().top;
      return top > 52 && top < window.innerHeight;
    });
    if (!topPanel) {
      topPanel = panelEls.reverse().find(el => el.getBoundingClientRect().top < 0);
    }
    if (topPanel) {
      const id = (topPanel as HTMLElement).dataset.id;
      const topResource = displayedResources.value.find(item => item.id === Number(id));
      if (topResource) {
        currentSource.value = topResource;
        const listItem = document.querySelector(`.resource-nav-item[data-resource-id="${id}"]`);
        if (listItem) {
          listItem.scrollIntoView({
            behavior: 'smooth',
            block: 'nearest',
          });
        }
      }
    }
  },
});

useInfiniteScroll(
  resourceCollapseWrapper,
  () => {
    renderResourceChunk();
  },
  {
    distance: 52,
    canLoadMore: () => rawResources.value.length > displayedResources.value.length,
  },
);

// 网关id
const apigwId = computed(() => +route.params.id);

const isAIGateway = computed(() => gatewayStore?.currentGateway?.kind === 2);

// 筛选后资源列表
const filteredResources = computed(() => {
  if (keywords.value === '') {
    exceptionType.value = 'empty';
    exceptionDesc.value = t('暂无数据');
  }
  else {
    exceptionType.value = 'search-empty';
    exceptionDesc.value = t('搜索结果为空');
  }
  return rawResources.value.filter(item => item.name?.includes(keywords.value));
});

watch(
  () => isShow,
  () => {
    renderIsShow.value = isShow;
    if (isShow) {
      getInfo();
    }
    // 关闭时重置翻页状态
    else {
      resourceTrunkConfig = {
        chunkSize: 50,
        index: 0,
      };
    }
  },
);

const renderResourceChunk = () => {
  const total = rawResources.value.length;
  if (resourceTrunkConfig.index >= total) {
    return;
  }

  // 截取一小段
  const chunk = rawResources.value.slice(
    resourceTrunkConfig.index,
    resourceTrunkConfig.index + resourceTrunkConfig.chunkSize,
  );
  chunk.forEach((item) => {
    if (item?.proxy?.config) {
      if (typeof item?.proxy?.config === 'string') {
        item.proxy.config = JSON.parse(item?.proxy?.config) as IResourceVersionProxyConfig;
      }
    }
  });

  // 更新数据 (注意：shallowRef 需要赋值给 .value 才能触发更新)
  // 这里使用解构赋值来触发 shallowRef 的更新机制
  displayedResources.value = [...displayedResources.value, ...chunk];

  resourceTrunkConfig.index += resourceTrunkConfig.chunkSize;
};

// 获取详情数据
const getInfo = async () => {
  if (!id || !apigwId.value) return;

  isLoading.value = true;
  const { resources, ...rest } = await getVersionDetail(apigwId.value, id);
  const parsedResources = (resources || []) as unknown as IVersionResourceItem[];
  info.value = rest;
  rawResources.value = parsedResources;
  currentSource.value = parsedResources[0] || {};

  openedCollapsePanelNames.value = ['fixed'].concat(rawResources.value.map(item => item.name));
  isLoading.value = false;
  const chunk = rawResources.value.slice(
    resourceTrunkConfig.index,
    resourceTrunkConfig.index + resourceTrunkConfig.chunkSize,
  );
  chunk.forEach((item) => {
    if (item?.proxy?.config) {
      if (typeof item?.proxy?.config === 'string') {
        item.proxy.config = JSON.parse(item?.proxy?.config) as IResourceVersionProxyConfig;
      }
    }
  });

  displayedResources.value = chunk;
  resourceTrunkConfig.index += resourceTrunkConfig.chunkSize;
};

const getProxyConfig = (resource: IVersionResourceItem): IResourceVersionProxyConfig | undefined => {
  const config = resource.proxy?.config;
  return typeof config === 'object' && config !== null ? config : undefined;
};

const getAuthConfig = (resource: IVersionResourceItem) =>
  parseResourceAuthConfig(resource.contexts?.resource_auth?.config);

const getLabels = async () => {
  labels.value = await getLabelList(apigwId.value);
};
getLabels();

// 切换资源
const changeCurrentSource = (source: IVersionResourceItem) => {
  currentSource.value = source;

  const renderedResource = displayedResources.value.find(item => item.id === source.id);
  if (!renderedResource) {
    const targetResource = rawResources.value.find(item => item.id === source.id);
    if (targetResource) {
      displayedResources.value.push(targetResource);
    }
  }

  nextTick(() => {
    const el = document.querySelector(`.source-${source.name}`);
    el?.scrollIntoView({
      behavior: 'smooth', // 平滑滚动
      block: 'start', // 元素顶部与视口顶部对齐
    });
  });
};

const handleClearSearch = () => {
  keywords.value = '';
};

const renderTitle = (name: string) => {
  let showName = name;
  if (keywords.value) {
    const reg = new RegExp(`(${escapeRegExp(keywords.value)})`, 'ig');
    showName = showName.replace(reg, '<i class="keyword ag-strong primary">$1</i>');
  }

  return showName;
};

const handleHidden = () => {
  emits('hidden');
};

onMounted(() => {
  getInfo();
});

</script>

<style lang="scss" scoped>
.sideslider-content {
  display: flex;
  align-items: flex-start;
  width: 100%;

  .sideslider-left {
    box-sizing: border-box;
    width: 320px;
    height: calc(100vh - var(--ag-header-height));
    padding: 20px 16px 0;
    background-color: var(--ag-bg-page);

    .resource-nav-list {
      height: calc(100% - 94px);
      overflow-y: auto;

      .search-empty-tips {
        margin-top: 8px;
        font-size: var(--ag-font-size-xs);
        color: var(--ag-text-muted);
      }
    }

    .resource-nav-item {
      box-sizing: border-box;
      padding: 8px 12px;
      margin-bottom: 8px;
      font-size: var(--ag-font-size-xs);
      color: var(--ag-text-regular);
      cursor: pointer;
      background: var(--ag-bg-surface);
      border: 1px solid var(--ag-bg-surface);
      border-radius: var(--ag-radius-sm);

      &:hover {
        border: 1px solid var(--ag-color-primary);
      }

      &.active {
        font-weight: 700;
        color: var(--ag-color-primary);
        border: 1px solid var(--ag-color-primary);
      }
    }
  }

  .sideslider-right {
    box-sizing: border-box;
    flex: 1;
    height: calc(100vh - var(--ag-header-height));
    padding: 24px 24px 0;
    overflow-y: auto;

    .log-name {
      font-size: var(--ag-font-size-xs);
      font-weight: 700;
      color: var(--ag-text-regular);
    }

    .title {
      padding-bottom: 10px;
      margin-bottom: 17px;
      font-size: 13px;
      font-weight: bold;
      color: var(--ag-text-regular);
      border-bottom: 1px solid var(--ag-border-color);
    }

    .ag-kv-box {
      .bk-grid-row {
        margin-bottom: 12px;
      }

      .ag-key {
        display: block;
        padding-right: 0;
        font-size: var(--ag-font-size-base);
        color: var(--ag-text-regular);
        text-align: right;
      }

      .ag-value {
        font-size: var(--ag-font-size-base);
        color: var(--ag-text-primary);

        &.tags {
          display: flex;
          flex-wrap: wrap;
          gap: 4px;
        }
      }
    }
  }
}
</style>

<style lang="scss" scoped>
.version-collapse-wrapper .resource-collapse {
  :deep(.bk-collapse-header) {
    height: 36px;
    font-size: var(--ag-font-size-xs);
    font-weight: 700;
    line-height: 36px;
    color: var(--ag-text-regular);
    background-color: var(--ag-bg-hover);

    .bk-collapse-icon {
      top: 8px !important;
    }
  }

  :deep(.bk-collapse-content) {
    padding: 12px 0 24px;
  }
}
</style>
