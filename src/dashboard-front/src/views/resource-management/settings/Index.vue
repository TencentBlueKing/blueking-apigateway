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
  <div
    v-show="!isProgrammableGateway"
    class="h-full"
  >
    <TopBar
      :gateway-id="gatewayId"
      :current-source="curResource"
      :is-detail="!isCollapsed"
      :show-new-tips="!!tableData.length"
    />
    <div class="resize-layout-wrapper">
      <ResourceSplitLayout
        :is-collapsed="isCollapsed"
        :initial-left-width="420"
        :min-left-width="420"
        :min-right-width="360"
        @collapse-change="handleCollapseChange"
      >
        <template #left>
          <div class="p-24px flex flex-col h-full min-w-0">
            <div
              class="flex justify-between mb-16px min-w-0"
              :class="{'flex-col gap-y-16px': !isCollapsed}"
            >
              <div class="flex-grow-1 flex items-center min-w-0">
                <BkButton
                  v-show="!showBatch && !isAIGateway"
                  class="w-142px mr-8px"
                  theme="primary"
                  @click="handleCreateResource"
                >
                  {{ t('新建') }}
                </BkButton>
                <AgDropdown
                  v-show="!showBatch && isAIGateway"
                  theme="primary"
                  placement="bottom-start"
                  :text="t('新建')"
                >
                  <div class="px-8px py-3px w-250px">
                    <div
                      v-for="item of RESOURCE_TYPE_LIST"
                      :key="item.value"
                      class="hover-bg-#f5f7fa cursor-pointer p-8px"
                      @click.stop="() => handleCreateResource(item)"
                    >
                      <div class="color-#313238 lh-20px font-700">
                        {{ item.label }}
                      </div>
                      <div class="color-#979ba5 lh-20px">
                        {{ item.description }}
                      </div>
                    </div>
                  </div>
                </AgDropdown>
                <BkButton
                  v-show="!showBatch && isCollapsed"
                  theme="primary"
                  outline
                  @click="handleShowBatch"
                >
                  {{ t('批量操作') }}
                </BkButton>
                <div
                  v-show="showBatch"
                  class="batch-status"
                >
                  <BkPopover
                    :content="t('请先勾选资源')"
                    :disabled="selectedRowKeys?.length > 0"
                    :popover-delay="0"
                  >
                    <BkButton
                      class="mr-8px"
                      :disabled="!selectedRowKeys?.length"
                      @click="() => handleBatchOperate('edit')"
                    >
                      {{ t('编辑资源') }}
                    </BkButton>
                  </BkPopover>
                  <BkPopover
                    :content="t('请先勾选资源')"
                    :disabled="selectedRowKeys?.length > 0"
                    :popover-delay="0"
                  >
                    <BkButton
                      :disabled="!selectedRowKeys?.length"
                      @click="() => handleBatchOperate('delete')"
                    >
                      {{ t('删除资源') }}
                    </BkButton>
                  </BkPopover>
                </div>
                <Divider
                  v-show="!showBatch && isCollapsed"
                  direction="vertical"
                  :width="1"
                  class="h-14px color-#C4C6CC"
                  type="solid"
                />
                <div
                  v-show="!showBatch && isCollapsed"
                  class="operate-btn-wrapper"
                >
                  <BkButton
                    class="operate-btn mr-8px"
                    @click="handleShowDiff"
                  >
                    <AgIcon name="chayiduibi-shixin" />
                    {{ t('与历史版本对比') }}
                  </BkButton>

                  <BkBadge
                    v-if="versionConfigs.needNewVersion"
                    dot
                    position="top-right"
                    theme="danger"
                  >
                    <BkButton
                      v-bk-tooltips="{
                        content: t('资源有更新，可生成新版本'),
                      }"
                      class="operate-btn"
                      @click="handleCreateResourceVersion"
                    >
                      <AgIcon name="version" />
                      {{ t('生成版本') }}
                    </BkButton>
                  </BkBadge>
                  <BkButton
                    v-else
                    v-bk-tooltips="{
                      content: t('资源无更新，无需生成版本'),
                    }"
                    disabled
                    class="operate-btn"
                  >
                    <AgIcon name="version" />
                    {{ t('生成版本') }}
                  </BkButton>
                </div>
                <Divider
                  v-show="isCollapsed"
                  direction="vertical"
                  :width="1"
                  class="h-14px color-#C4C6CC"
                  type="solid"
                />
                <BkDropdown
                  v-show="!isCollapsed"
                  ref="moreDropdownRef"
                  trigger="click"
                  placement="bottom-start"
                  class="flex-none"
                  @show="isMoreDropdownOpen = true"
                  @hide="isMoreDropdownOpen = false"
                >
                  <BkButton>
                    {{ t('更多') }}
                    <AgIcon
                      name="down-small"
                      class="more-dropdown-icon"
                      :class="{ 'is-open': isMoreDropdownOpen }"
                    />
                  </BkButton>
                  <template #content>
                    <BkDropdownMenu v-if="isMoreDropdownOpen">
                      <div class="nest-dropdown">
                        <BkDropdownItem @click="handleMoreAction(handleShowBatch)">
                          {{ t('批量操作') }}
                        </BkDropdownItem>
                        <BkDropdownItem @click="handleMoreAction(handleShowDiff)">
                          {{ t('与历史版本对比') }}
                        </BkDropdownItem>
                        <BkDropdownItem
                          v-bk-tooltips="{
                            content: versionConfigs.needNewVersion
                              ? t('资源有更新，可生成新版本')
                              : t('资源无更新，无需生成版本'),
                            placement: 'right',
                          }"
                          :class="{ 'dropdown-item-disabled': !versionConfigs.needNewVersion }"
                          @click="handleMoreCreateVersion"
                        >
                          <span class="inline-flex items-center gap-6px">
                            {{ t('生成版本') }}
                            <span
                              v-if="versionConfigs.needNewVersion"
                              class="w-6px h-6px rounded-full bg-#ea3636 flex-none"
                            />
                          </span>
                        </BkDropdownItem>
                        <AgDropdown
                          :dropdown-list="importDropData"
                          is-text
                          :text="t('导入')"
                          placement="right-start"
                          class="nest-dropdown-sub mr-0!"
                          @on-change="handleMoreImport"
                        />
                        <AgDropdown
                          :dropdown-list="exportDropData"
                          :is-disabled="!tableData.length"
                          is-text
                          :text="t('导出')"
                          placement="right-start"
                          class="nest-dropdown-sub mr-0!"
                          @on-change="handleMoreExport"
                        />
                      </div>
                    </BkDropdownMenu>
                  </template>
                </BkDropdown>
                <section
                  v-show="isCollapsed"
                  class="flex items-center"
                >
                  <AgDropdown
                    v-show="!showBatch"
                    :dropdown-list="importDropData"
                    :text="t('导入')"
                    @on-change="handleImport"
                  />
                  <AgDropdown
                    :dropdown-list="exportDropData"
                    :is-disabled="!tableData.length"
                    :text="t('导出')"
                    @on-change="handleExport"
                  />
                </section>
                <BkButton
                  v-show="showBatch"
                  class="operate-btn"
                  outline
                  theme="primary"
                  @click="handleOutBatch"
                >
                  <AgIcon name="chahao" />
                  {{ t('退出批量编辑') }}
                </BkButton>
              </div>
              <div
                class="flex-grow-1 z-50"
                :class="{'max-w-450px ml-8px': isCollapsed}"
              >
                <BkSearchSelect
                  v-model="searchValue"
                  :data="searchData"
                  :placeholder="t('请输入资源名称或选择条件搜索, 按Enter确认')"
                  value-split-code="+"
                  class="w-full! bg-#fff!"
                  unique-select
                />
              </div>
            </div>
            <ResourcePathConflictTips
              ref="alertTipsRef"
              class="mb-16px"
              :hidden="!isCollapsed"
              :gateway-id="gatewayId"
              :need-new-version="versionConfigs.needNewVersion"
              :version-message="versionConfigs.versionMessage"
              @create-version="handleCreateResourceVersion"
            />
            <div class="flex-1 min-w-0">
              <AgTable
                ref="tableRef"
                v-model:table-data="tableData"
                cache-identifier="ResourceSetting"
                show-settings
                :resizable="isCollapsed"
                :immediate="false"
                :api-method="getTableData"
                :columns="columns"
                :hidden-column="hiddenColumns"
                :unchecked-column="['user_auth_method', 'oauth2_personal_client_enabled']"
                :show-selection="isShowSelection"
                :show-first-full-row="selectedRows.length > 0"
                :filter-value="tableFilterValue"
                :sort="tableSort"
                :row-class-name="getRowClassName"
                @filter-change="handleFilterChange"
                @sort-change="handleSortChange"
                @selection-change="handleSelectionChange"
                @clear-filter="handleClearQueries"
              />
            </div>
          </div>
        </template>
        <template #right>
          <aside
            v-if="!isCollapsed"
            id="resource-setting-aside"
          >
            <BkTab
              v-model:active="active"
              class="resource-tab-panel"
              type="card-tab"
            >
              <BkTabPanel
                v-for="item in panels"
                :key="item.name"
                :label="item.label"
                :name="item.name"
                render-directive="if"
              >
                <BkLoading
                  :loading="isComponentLoading"
                  :opacity="1"
                  class="h-full"
                >
                  <div class="h-full min-w-0">
                    <!-- deleted-success 删除成功需要请求一次列表数据 更新详情 -->
                    <component
                      :is="item.component"
                      v-if="item.name === active && resourceId"
                      :gateway-id="gatewayId"
                      :cur-resource="curResource"
                      :resource-id="resourceId"
                      doc-root-class="doc-tab"
                      class="resource-detail"
                      :class="item.panelClass"
                      @done="isComponentLoading = false"
                      @fetch="handleSuccess"
                      @deleted-success="handleDeleteSuccess"
                      @updated="handleUpdated"
                      @on-jump="(id: number) => handleShowInfo(id)"
                      @on-update-plugin="handleUpdatePlugin"
                    />
                  </div>
                </BkLoading>
              </BkTabPanel>
            </BkTab>
          </aside>
        </template>
      </ResourceSplitLayout>
    </div>
    <!-- 资源删除确认 -->
    <DeleteResourceConfirmDialog
      v-model:is-show="deleteConfirm.isShow"
      :mode="deleteConfirm.mode"
      :resources="deleteConfirm.resources"
      :gateway-id="gatewayId"
      :confirm-loading="deleteLoading"
      @confirm="handleDeleteConfirm"
    />
    <!-- 批量编辑dialog -->
    <BkDialog
      :is-loading="dialogData.loading"
      :is-show="dialogData.isShow"
      :title="dialogData.title"
      quick-close
      theme="primary"
      width="600"
      @closed="handleBatchCancel"
      @confirm="handleBatchConfirm"
    >
      <div>
        <BkForm>
          <BkFormItem :label="t('基本信息')">
            <BkCheckbox
              v-model="batchEditData.isPublic"
              @change="handlePublicChange"
            >
              {{ t('是否公开') }}
            </BkCheckbox>
            <BkCheckbox
              v-model="batchEditData.allowApply"
              :disabled="!batchEditData.isPublic"
            >
              {{ t('允许申请权限') }}
            </BkCheckbox>
          </BkFormItem>
          <BkFormItem :label="t('是否修改标签')">
            <div class="edit-labels-container">
              <BkSwitcher
                v-model="batchEditData.isUpdateLabels"
                theme="primary"
                @change="handleUpdateLabelsChange"
              />
              <SelectCheckBox
                v-if="batchEditData.isUpdateLabels"
                v-model="batchEditData.labelIds"
                bath-edit
                :cur-select-label-ids="[]"
                :labels-data="labelsData"
                class="select-labels"
                @updated="getLabelsData"
                @added="getLabelsData"
              />
            </div>
          </BkFormItem>
        </BkForm>
      </div>
    </BkDialog>

    <!-- 标记为弃用 dialog -->
    <BkDialog
      width="540"
      :is-show="deprecationDialog.isShow"
      :title="t('确认标记为弃用？')"
      quick-close
      theme="primary"
      @closed="deprecationDialog.isShow = false"
    >
      <div>
        <BkAlert
          class="mb-16px"
          theme="warning"
        >
          <template #title>
            <div>{{ t('资源被标记为弃用后，将在 API 文档中标记为“deprecated”，不推荐用户调用') }}</div>
          </template>
        </BkAlert>
        <BkForm
          ref="deprecationFormRef"
          :model="deprecationDialog.formData"
          form-type="vertical"
        >
          <BkFormItem
            class="form-item-name"
            :label="t('弃用说明')"
            property="deprecated_note"
            required
          >
            <BkInput
              v-model="deprecationDialog.formData.deprecated_note"
              :placeholder="t('请输入废弃说明，比如：此 API 即将下线，请使用 xx API 替代。')"
              type="textarea"
              :maxlength="100"
              :rows="3"
              show-word-limit
            />
          </BkFormItem>
          <span class="font-size-12px color-#979ba5 top--20px position-relative">
            {{ t('说明将会展示在 API 文档中，帮助用户理解弃用影响以及如何迁移') }}
          </span>
        </BkForm>
      </div>
      <template #footer>
        <BkButton
          theme="primary"
          class="mr-8px"
          :loading="deprecationDialog.loading"
          @click="handleDeprecationConfirm"
        >
          {{ t('确定') }}
        </BkButton>
        <BkButton @click="deprecationDialog.isShow = false">
          {{ t('取消') }}
        </BkButton>
      </template>
    </BkDialog>

    <!-- 资源配置导出 -->
    <ExportResourceDialog
      v-model:dialog-config="exportDialogConfig"
      v-model:dialog-params="exportParams"
      :selections="selectedRows"
      :is-show-export-content="false"
      @confirm="handleExportDownload"
    />

    <!-- 文档侧边栏 -->
    <ResourceDocSlider
      v-model="docSliderConf.isShowDocSide"
      :resource="curResource"
      :title="docSliderConf.title"
      @fetch="handleSuccess"
      @on-update="handleUpdateTitle"
    />

    <!-- 生成版本 -->
    <CreateResourceVersionSlider
      ref="createResourceVersionRef"
      @done="handleVersionCreated"
    />

    <!-- 版本对比 -->
    <BkSideslider
      v-model:is-show="diffSliderConf.isShow"
      quick-close
      :title="diffSliderConf.title"
      :width="diffSliderConf.width"
    >
      <template #default>
        <div class="p-20px">
          <VersionDiff
            :source-id="diffSourceId"
            :target-id="diffTargetId"
          />
        </div>
      </template>
    </BkSideslider>
  </div>
  <PageNotFound v-if="isProgrammableGateway" />
</template>

<script setup lang="tsx">
import type { Component } from 'vue';
import dayjs from 'dayjs';
import {
  cloneDeep,
  differenceBy,
} from 'lodash-es';
import { SearchSelect as BkSearchSelect, Divider, Message } from 'bkui-vue';
import type {
  IDialog,
  IDropList,
  IExportDialog,
  IExportParams,
} from '@/types/common';
import { HTTP_METHODS, RESOURCE_TYPE_LIST } from '@/constants';
import { METHOD_THEMES } from '@/enums';
import { getAuthKind, getAuthTypeLabel, getUserAuthMethodLabels, isAuthConfigEmpty } from '@/utils/auth-config';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { useResourceSetting } from './use-resource-setting';
import { getRequestErrorMessage } from '@/utils/error';
import { popInfoBox } from '@/utils/pop-info-box';
import type { ICountAndResults } from '@/services/types/utils.ts';
import type { IGatewayLabelOutput } from '@/services/types/gateway/label.ts';
import type {
  IGatewaysResourcesListQuery,
  IResourceListPageOutput,
} from '@/services/types/gateway/resource.ts';
import { exportDocs } from '@/services/source/gateway/resource-doc';
import { getLabelList } from '@/services/source/gateway/label';
import {
  batchDeleteResources,
  batchEditResources,
  deleteResources,
  exportResources,
  getResourceList,
  updateResourceDeprecation,
} from '@/services/source/gateway/resource';
import { checkNeedNewVersion, getVersionList } from '@/services/source/gateway/resource-version';
import ResourceDetail from '@/views/resource-management/settings/components/ResourceDetail.vue';
import DeleteResourceConfirmDialog from '@/views/resource-management/settings/components/DeleteResourceConfirmDialog.vue';
import SelectCheckBox from '@/views/resource-management/settings/components/SelectCheckBox.vue';
import ResourceDocViewer from '@/views/resource-management/settings/components/ResourceDocViewer.vue';
import ResourceSplitLayout from '@/views/resource-management/settings/components/ResourceSplitLayout.vue';
import TopBar from '@/views/resource-management/components/TopBar.vue';
import ExportResourceDialog from '@/views/resource-management/components/ExportResourceDialog.vue';
import ResourceDocSlider from '@/views/resource-management/components/ResourceDocSlider.vue';
import ResourcePathConflictTips from '@/views/resource-management/components/ResourcePathConflictTips.vue';
import PageNotFound from '@/views/404.vue';
import AgDropdown from '@/components/base/ag-dropdown/Index.vue';
import PluginManage from '@/components/plugin/plugin-manage/Index.vue';
import AgTable, {
  type IAgTableInstance,
  type ITableColumn,
  type ITableSelection,
  type TableRow,
} from '@/components/base/ag-table';
import CreateResourceVersionSlider from '@/components/release/create-resource-version-slider/Index.vue';
import VersionDiff from '@/components/release/version-diff/Index.vue';
import AgOverflowTags from '@/components/base/ag-overflow-tags/Index.vue';
import { useResourceFilters } from './use-resource-filters';

interface IApigwDropList extends IDropList { tooltips?: string }

interface ILabelItem extends IGatewayLabelOutput {
  isEdited?: boolean
}

interface IResourceRow extends IResourceListPageOutput {
  isAfter24h?: boolean
  tagOrder?: number
  labelText?: string[]
  isEditLabel?: boolean
}

interface IProps { gatewayId?: number }

const { gatewayId = 0 } = defineProps<IProps>();

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const gatewayStore = useGateway();
const resourceSettingStore = useResourceSetting();
const featureFlagStore = useFeatureFlag();

const tableData = ref<IResourceRow[]>([]);
const tableRef = useTemplateRef<IAgTableInstance<IResourceRow>>('tableRef');
const {
  authTypeFilterList,
  searchData,
  searchValue,
  tableFilterValue,
  tableSort,
  apiQuery,
  handleFilterChange,
  handleSortChange,
  handleClearQueries,
  markInitialFetchDispatched,
  startInitialFetch,
} = useResourceFilters({
  gatewayId: () => gatewayId,
  isResourceAuthV2: () => gatewayStore.isResourceAuthV2,
  isGatewayReady: () => gatewayStore.currentGateway?.id === gatewayId,
  route,
  router,
  t,
  onQueryChange: (query) => {
    tableRef.value?.fetchData(query, { resetPage: true });
  },
});
const selectedRowKeys = ref<number[]>([]);
const selectedRows = ref<IResourceRow[]>([]);
const deleteLoading = ref(false);
// 导入下拉
const importDropData = ref<IApigwDropList[]>([
  {
    value: 'config',
    label: t('资源配置'),
  },
  {
    value: 'doc',
    label: t('资源文档'),
  },
]);

// 导出下拉
const exportDropData = ref<IApigwDropList[]>([
  {
    value: 'all',
    label: t('全部资源'),
  },
  {
    value: 'filtered',
    label: t('(进入批量操作) 选择资源'),
    disabled: false,
    tooltips: '',
  },
  // { value: 'selected', label: t('已选资源'), disabled: false, tooltips: t('请先勾选资源') },
]);

const createResourceVersionRef = useTemplateRef('createResourceVersionRef');
const selectCheckBoxParentRef = ref<HTMLElement | null>(null);
// 导出参数
const exportParams: IExportParams = reactive({
  export_type: '',
  file_type: 'yaml',
});

// 是否展示详情
const isCollapsed = ref(true);

// 当前点击资源ID
const resourceId = ref(0);

// 当前点击的资源
const curResource = ref<Partial<IResourceRow>>({});

const active = ref('resourceInfo');

const isComponentLoading = ref(false);

// 标签数据
const labelsData = ref<ILabelItem[]>([]);

// 当前点击行的选中的标签
const curLabelIds = ref<number[]>([]);

// 当前点击行的选中的标签备份
const curLabelIdsbackUp = ref<number[]>([]);

// 文档侧边栏数据
const docSliderConf = reactive({
  isShow: false,
  title: t('文档详情'),
  isLoading: false,
  isEdited: false,
  languages: 'zh',
  isShowDocSide: false,
});

// 资源删除确认（单删 / 批量删）
interface IDeleteResourceItem {
  id: number
  name: string
  path?: string
}

const deleteConfirm = reactive<{
  isShow: boolean
  mode: 'single' | 'batch'
  resources: IDeleteResourceItem[]
}>({
  isShow: false,
  mode: 'single',
  resources: [],
});

// 批量编辑dialog
const dialogData = reactive<IDialog>({
  isShow: false,
  title: '',
  loading: false,
});

// 导出dialog
const exportDialogConfig = reactive<IExportDialog>({
  isShow: false,
  title: t('请选择导出的格式'),
  loading: false,
  exportFileDocType: 'resource',
});

// 是否需要alert信息栏
const versionConfigs = reactive({
  needNewVersion: false,
  versionMessage: '',
});

const batchEditData = ref({
  isPublic: true,
  allowApply: true,
  isUpdateLabels: false,
  labelIds: [],
});

// 版本对比抽屉
const diffSliderConf = reactive({
  isShow: false,
  width: 1040,
  title: t('版本资源对比'),
});
const diffSourceId = ref();
const diffTargetId = ref();
const showBatch = ref(false);
const isMoreDropdownOpen = shallowRef(false);
const moreDropdownRef = useTemplateRef<{ popoverRef?: { hide?: () => void } }>('moreDropdownRef');

interface IResourceDetailPanel {
  name: string
  label: string
  component: Component
  panelClass?: string
}

// tab 选项卡
const panels: IResourceDetailPanel[] = [
  {
    name: 'resourceDetail',
    label: t('资源配置'),
    component: ResourceDetail,
  },
  {
    name: 'pluginManage',
    label: t('插件管理'),
    component: PluginManage,
    panelClass: 'plugin-manage-panel',
  },
  {
    name: 'resourcesDoc',
    label: t('资源文档'),
    component: ResourceDocViewer,
  },
];

const isShowSelection = computed(() => showBatch.value);
const isProgrammableGateway = computed(() => gatewayStore.isProgrammableGateway);
const isAIGateway = computed(() => gatewayStore.isAIGateway);
const hiddenColumns = computed(() => {
  const hideCols = [];
  if (!gatewayStore.isAIGateway) hideCols.push('kind');
  if (gatewayStore.isResourceAuthV2) {
    hideCols.push('oauth2_personal_client_enabled');
  }
  else {
    hideCols.push('auth_config', 'user_auth_method');
    if (!featureFlagStore.flags.ENABLE_MCP_SERVER_OAUTH2_PERSONAL_CLIENT) hideCols.push('oauth2_personal_client_enabled');
  }

  return hideCols;
});
const customMethodsList = computed(() =>
  HTTP_METHODS.map(item => ({
    label: item.name,
    value: item.id,
  })));
const labelsList = computed(() => {
  if (!labelsData.value.length) {
    return [];
  }

  return labelsData.value?.map(item => ({
    label: item.name,
    value: item.id,
  }));
});
const columns = computed<ITableColumn<IResourceRow>[]>(() => [
  {
    colKey: 'name',
    title: t('资源名称'),
    // 分栏窄态显式指定 150px，避免 TDesign 在横向溢出时回退到 100px 默认列宽
    width: isCollapsed.value ? undefined : 150,
    minWidth: 150,
    fixed: 'left',
    cell: (_h, { row }) => (
      <div
        class="color-#3a84ff cursor-pointer flex items-center gap-x-6px w-full"
        onClick={() => handleShowInfo(row.id)}
      >
        {row.has_updated
          ? (
            <div
              v-bk-tooltips={{
                content: t('资源已更新'),
                delay: 300,
              }}
              class="w-8px h-8px border border-solid border-#ff9c01 rounded-full bg-#fff3e1 flex-shrink-0"
            />
          )
          : null}
        <div
          v-bk-tooltips={{
            placement: 'top',
            content: row.name ?? '',
            disabled: !row.isOverflow,
            extCls: 'max-w-480px',
          }}
          class="lh-20px truncate"
          onMouseenter={(e: MouseEvent) =>
            tableRef.value?.handleCellEnter({
              e,
              row,
            })}
          onMouseleave={() =>
            tableRef.value?.handleCellLeave({ row })}
        >
          { row.name || '--' }
        </div>
        {!gatewayStore.isResourceAuthV2 && isAuthConfigEmpty(row.auth_config)
          ? (
            <ag-icon
              v-bk-tooltips={{
                content: t('该资源未配置认证方式，存在安全风险。')
                  + t('请点击"编辑"按钮为资源配置适当的认证方式。')
                  + t('如当前配置符合预期，可忽略该提示。'),
              }}
              name="exclamation-circle-fill"
              class="min-w-14px flex-shrink-0 color-#f59500"
            />
          )
          : null}
        {row.is_deprecated
          ? (
            <bk-tag
              theme="danger"
              v-bk-tooltips={{
                content: row.deprecated_note || t('该资源已弃用'),
                disabled: !row.deprecated_note,
                extCls: 'max-w-480px',
              }}
            >
              deprecated
            </bk-tag>
          )
          : null}
      </div>
    ),
  },
  {
    colKey: 'kind',
    title: t('资源类型'),
    ellipsis: true,
    minWidth: 150,
    filter: {
      type: 'single',
      showConfirmAndReset: true,
      popupProps: { overlayInnerClassName: 'custom-radio-filter-wrapper' },
      list: RESOURCE_TYPE_LIST,
    },
    cell: (_h, { row }) => {
      const resourceTypeData = RESOURCE_TYPE_LIST.find(item => item.value === row.kind);
      return (
        <bk-tag theme={resourceTypeData?.theme ?? 'default'}>
          {resourceTypeData?.label ?? t('普通 API')}
        </bk-tag>
      );
    },
  },
  {
    colKey: 'backend.name',
    title: isAIGateway.value ? t('后端/模型服务') : t('后端服务'),
    width: 120,
    ellipsis: true,
  },
  {
    colKey: 'method',
    title: t('前端请求方法'),
    width: 130,
    ellipsis: true,
    cell: (_h, { row }) => (
      <bk-tag theme={METHOD_THEMES[row.method as keyof typeof METHOD_THEMES]}>
        {row.method}
      </bk-tag>
    ),
    filter: {
      type: 'multiple',
      showConfirmAndReset: true,
      resetValue: [],
      list: customMethodsList.value,
    },
  },
  {
    colKey: 'path',
    title: t('前端请求路径'),
    minWidth: 170,
    ellipsis: true,
  },
  {
    colKey: 'auth_config',
    title: t('认证方式'),
    width: 120,
    ellipsis: true,
    filter: {
      type: 'multiple',
      showConfirmAndReset: true,
      resetValue: [],
      list: authTypeFilterList.value,
    },
    cell: (_h, { row }) => {
      const label = getAuthTypeLabel(row.auth_config, t, gatewayStore.isResourceAuthV2);
      if (label === '--') return label;
      if (isAuthConfigEmpty(row.auth_config)) {
        return (
          <bk-tag
            v-bk-tooltips={{
              content: t('网关不校验调用方身份，请确认接口无需提供任何票据可以直接调用。'),
            }}
            theme="warning"
          >
            {label}
          </bk-tag>
        );
      }
      const theme = getAuthKind(row.auth_config) === 'user' ? 'success' : 'info';
      return (
        <bk-tag theme={theme}>
          {label}
        </bk-tag>
      );
    },
  },
  {
    colKey: 'user_auth_method',
    title: t('用户认证方式'),
    minWidth: 240,
    ellipsis: false,
    className: 'auth-config-col',
    cell: (_h, { row }) => {
      const methods = getUserAuthMethodLabels(row.auth_config, t);
      if (!methods.length) {
        return '--';
      }
      return (
        <div class="auth-config-tags">
          {methods.map(method => (
            <bk-tag
              key={method}
              size="small"
            >
              {method}
            </bk-tag>
          ))}
        </div>
      );
    },
  },
  {
    title: t('个人令牌'),
    colKey: 'oauth2_personal_client_enabled',
    ellipsis: true,
    width: 100,
    cell: (_h, { row }) => {
      const enabled = Boolean(
        row?.auth_config?.auth_verified_required && row?.auth_config?.oauth2_personal_client_enabled,
      );
      return (
        <bk-tag
          class={
            [
              'border-transparent',
              { 'bg-#e1ecff color-#1768ef hover:bg-#e1ecff': enabled },
            ]
          }
        >
          {enabled ? t('已开启') : t('未开启')}
        </bk-tag>
      );
    },
  },
  {
    colKey: 'plugin_count',
    title: t('插件数'),
    width: 70,
    cell: (_h, { row }) => (
      <bk-button
        text
        theme="primary"
        onClick={() => handleShowInfo(row.id, 'pluginManage')}
      >
        <span class="mr-4px">{row.plugin_count}</span>
        <ag-icon name="cog" />
      </bk-button>
    ),
  },
  {
    colKey: 'docs',
    title: t('文档'),
    width: 70,
    ellipsis: true,
    cell: (_h, { row }) => (
      <div>
        {row.docs?.length
          ? (
            <bk-button text theme="primary" onClick={() => handleShowDoc(row)}>
              <ag-icon name="document" />
              { t('详情') }
            </bk-button>
          )
          : (
            <section class="group">
              <ag-icon
                v-bk-tooltips={t('添加文档')}
                name="plus"
                size="14"
                class="hidden group-hover:inline p-4px color-#979ba5 cursor-pointer bg-#eaebf0 hover:color-#3a84ff hover:bg-#e1ecff"
                onClick={() => handleShowDoc(row)}
              />
              <span class="inline group-hover:hidden">--</span>
            </section>
          )}
      </div>
    ),
  },
  {
    colKey: 'label_ids',
    title: t('标签'),
    width: 150,
    filter: {
      type: 'multiple',
      showConfirmAndReset: true,
      resetValue: [],
      list: labelsList.value,
    },
    cell: (_h, { row }) => (
      <div>
        {!row.isEditLabel
          ? (
            <div
              class="flex items-center gap-4px group"
              onClick={() => handleEditLabel(row)}
            >
              {
                row.labels?.length
                  ? (
                    <div class="min-w-0 flex-1">
                      <AgOverflowTags
                        data={row.labels.map(label => label.name)}
                      />
                    </div>
                  )
                  : <span>--</span>
              }
              <ag-icon
                name="edit-small"
                class="hidden group-hover:inline hover:cursor-pointer hover:color-#3a84ff"
                size="22"
                onClick={() => handleEditLabel(row)}
              />
            </div>
          )
          : (
            <section ref="selectCheckBoxParentRef">
              <SelectCheckBox
                cur-select-label-ids={curLabelIds.value}
                labels-data={labelsData.value}
                resource-id={resourceId.value}
                width={selectCheckBoxParentRef.value?.offsetWidth}
                force-focus
                onClose={newLabelData => handleCloseSelect(row, newLabelData)}
                onUpdated={() => handleUpdateLabelSuccess()}
                onAdded={() => getLabelsData()}
              />
            </section>
          )}
      </div>
    ),
  },
  {
    colKey: 'updated_time',
    title: t('更新时间'),
    width: 160,
    ellipsis: true,
    sorter: true,
  },
  {
    colKey: 'act',
    title: t('操作'),
    width: 90,
    fixed: 'right',
    cell: (_h, { row }) => (
      <div class="flex">
        <bk-button
          text
          theme="primary"
          onClick={() => handleEditResource(row.id, row.kind, 'edit')}
        >
          { t('编辑') }
        </bk-button>
        <div
          class="ml-12px"
          onClick={(e: MouseEvent) => e.preventDefault()}
        >
          <bk-dropdown
            trigger="click"
            popoverOptions={{
              clickContentAutoHide: true,
              hideIgnoreReference: true,
            }}
          >
            {{
              default: () => (
                <ag-icon
                  class="flex items-center justify-center w-20px h-20px cursor-pointer rounded-2px  hover:bg-#EAEBF0"
                  name="more-fill"
                  size="16"
                />
              ),
              content: () => (
                <bk-dropdown-menu>
                  <div>
                    <bk-dropdown-item onClick={() => handleEditResource(row.id, row.kind, 'clone')}>
                      <bk-button
                        size="small"
                        text
                      >
                        { t('克隆') }
                      </bk-button>
                    </bk-dropdown-item>
                    <bk-dropdown-item onClick={() => handleDeprecation(row)}>
                      <bk-button
                        size="small"
                        text
                      >
                        { row.is_deprecated ? t('取消弃用标记') : t('标记为弃用') }
                      </bk-button>
                    </bk-dropdown-item>
                    <bk-dropdown-item onClick={() => handleConfirmDelete(row)}>
                      <bk-button
                        size="small"
                        text
                      >
                        { t('删除') }
                      </bk-button>
                    </bk-dropdown-item>
                  </div>
                </bk-dropdown-menu>
              ),
            }}
          </bk-dropdown>
        </div>
      </div>
    ),
  },
]);

const alertTipsRef = useTemplateRef('alertTipsRef');

watch(
  isCollapsed,
  () => {
    if (isCollapsed.value) {
      tableRef.value!.resetPaginationTheme();
    }
    else {
      tableRef.value!.setPaginationTheme({
        theme: 'simple',
        showPageSize: false,
      });
      showBatch.value = false;
    }
    resourceSettingStore.setPageStatus({ isCollapsed: isCollapsed.value });
  },
);

// 监听table数据 如果未点击某行 则设置第一行的id为资源id
watch(
  tableData,
  (v) => {
    if (v.length && resourceId.value === 0) {
      resourceId.value = v[0].id;
      curResource.value = tableData.value.find(resource => resource.id === resourceId.value) ?? {};
    }
    // 设置显示的tag值
    const now = dayjs();
    tableData.value.forEach((item) => {
      const createdAt = item.created_time ? dayjs(item.created_time) : null;
      item.isAfter24h = Boolean(createdAt?.isValid() && now.diff(createdAt, 'hour', true) >= 24);
      item.tagOrder = 1;
      item.labelText = item.labels?.map((label) => {
        return label.name;
      });
      item.isEditLabel = false;
    });

    exportDropData.value.forEach((e: IDropList) => {
      if (['filtered'].includes(e.value)) {
        e.disabled = false;
      }
    });
  },
  { immediate: true },
);

// 仅在切换导出内容类型（资源配置 / 资源文档）时重置默认格式，避免 loading 切换导致失败重试丢失已选格式
watch(
  () => exportDialogConfig.exportFileDocType,
  (exportFileDocType) => {
    exportParams.file_type = exportFileDocType === 'docs' ? 'zip' : 'yaml';
  },
);

// 选中的值
watch(
  selectedRowKeys,
  () => {
    exportDropData.value.forEach((e: IDropList) => {
      // 已选资源
      if (e.value === 'selected') {
        e.disabled = !selectedRowKeys.value.length;
      }
    });
  },
  {
    immediate: true,
    deep: true,
  },
);

const init = () => {
  handleShowVersion();
  getLabelsData();
};

// isPublic为true allowApply才可选
const handlePublicChange = () => {
  batchEditData.value.allowApply = batchEditData.value.isPublic;
};

// 新建资源
const handleCreateResource = (payload?: Record<string, string>) => {
  if (isAIGateway.value) {
    if (payload?.value === 'ai') {
      router.push({
        name: 'ResourceCreate',
        query: {
          kind: 'ai',
        },
      });
      return;
    }
    router.push({
      name: 'ResourceCreate',
      query: {
        kind: 'standard',
      },
    });
  }
  else {
    router.push({
      name: 'ResourceCreate',
    });
  }
};

// 编辑资源
const handleEditResource = (id: number, kind: string, type: string) => {
  const name = type === 'edit' ? 'ResourceEdit' : 'ResourceClone';
  resourceSettingStore.setPageStatus({ isCollapsed: isCollapsed.value });
  router.push({
    name,
    params: {
      resourceId: id,
    },
    query: {
      kind,
    },
  });
};

// 单删
const handleConfirmDelete = (row: IResourceRow) => {
  Object.assign(deleteConfirm, {
    isShow: true,
    mode: 'single',
    resources: [{
      id: row.id,
      name: row.name,
      path: row.path,
    }],
  });
};

// 删除确认
const handleDeleteConfirm = async () => {
  const { mode, resources } = deleteConfirm;
  try {
    deleteLoading.value = true;
    if (mode === 'single') {
      await deleteResources(gatewayId, resources[0].id);
      handleSuccess();
    }
    else {
      await batchDeleteResources(gatewayId, { ids: resources.map(item => item.id) });
      handleClearSelection();
      tableRef.value!.fetchData(apiQuery.value);
    }
    deleteConfirm.isShow = false;
    Message({
      message: t('删除成功'),
      theme: 'success',
      width: 'auto',
    });
  }
  finally {
    deleteLoading.value = false;
  }
};

// 标记为弃用 / 取消弃用标记
const deprecationFormRef = useTemplateRef<InstanceType<typeof import('bkui-vue')['Form']>>('deprecationFormRef');
const deprecationDialog = reactive({
  isShow: false,
  loading: false,
  resource: null as IResourceRow | null,
  formData: { deprecated_note: '' },
});

const handleDeprecation = (row: IResourceRow) => {
  if (row.is_deprecated) {
    popInfoBox({
      isShow: true,
      title: t('确认取消弃用标记？'),
      subTitle: t('去除后，API 文档中的“deprecated”标记将被移除'),
      cancelText: t('取消'),
      onConfirm: async () => {
        await updateResourceDeprecation(gatewayId, row.id, {
          is_deprecated: false,
          deprecated_note: '',
        });
        row.is_deprecated = false;
        row.deprecated_note = '';
        Message({
          message: t('更新成功'),
          theme: 'success',
          width: 'auto',
        });
        handleSuccess();
      },
    });
  }
  else {
    deprecationDialog.resource = row;
    deprecationDialog.formData.deprecated_note = '';
    deprecationDialog.isShow = true;
    setTimeout(() => {
      deprecationFormRef.value?.clearValidate();
    }, 0);
  }
};

const handleDeprecationConfirm = async () => {
  const row = deprecationDialog.resource;
  if (!row) return;
  try {
    await deprecationFormRef.value?.validate();
    deprecationDialog.loading = true;
    await updateResourceDeprecation(gatewayId, row.id, {
      is_deprecated: true,
      deprecated_note: deprecationDialog.formData.deprecated_note,
    });
    row.is_deprecated = true;
    row.deprecated_note = deprecationDialog.formData.deprecated_note;
    Message({
      message: t('更新成功'),
      theme: 'success',
      width: 'auto',
    });
    handleSuccess();
    deprecationDialog.isShow = false;
  }
  finally {
    deprecationDialog.loading = false;
  }
};

// 分栏展开时按当前查看的资源 ID 派生选中行类名，避免刷新/翻页后选中态丢失
const getRowClassName = computed(() => {
  const activeResourceId = isCollapsed.value ? 0 : resourceId.value;
  return ({ row }: { row: TableRow<IResourceRow> }) => (
    activeResourceId && row.id === activeResourceId ? 'resource-row-selected' : ''
  );
});

// 展示右边内容
const handleShowInfo = (id: number, curActive = 'resourceInfo') => {
  resourceId.value = id;
  handleOutBatch();
  const target = tableData.value?.find(item => item.id === id);
  if (target) {
    curResource.value = target;
  }

  isCollapsed.value = false;
  tableRef.value!.setPaginationTheme({
    theme: 'simple',
    showPageSize: false,
  });
  active.value = curActive;
};

const handleUpdatePlugin = () => {
  tableRef.value!.fetchData(apiQuery.value);
  handleShowVersion();
  isComponentLoading.value = false;
};

// 进入批量操作
const handleShowBatch = () => {
  showBatch.value = true;
  isCollapsed.value = true;
  exportDropData.value = [
    {
      value: 'all',
      label: t('全部资源'),
    },
    {
      value: 'selected',
      label: t('已选资源'),
      disabled: !selectedRowKeys.value.length,
      tooltips: t('请先勾选资源'),
    },
  ];
};

// 退出批量操作
const handleOutBatch = () => {
  showBatch.value = false;
  handleClearSelection();
  handleShowVersion();
  exportDropData.value = [
    {
      value: 'all',
      label: t('全部资源'),
    },
    {
      value: 'filtered',
      label: t('(进入批量操作) 选择资源'),
      disabled: false,
      tooltips: '',
    },
  ];
};

// 版本对比
const handleShowDiff = async () => {
  try {
    const response = await getVersionList(gatewayId, {
      offset: 0,
      limit: 10,
    });
    if (!response.results.length) {
      diffSourceId.value = 'current';
    }
    else {
      diffSourceId.value = response.results[0]?.id || '';
    }
    diffSliderConf.width = window.innerWidth <= 1280 ? 1040 : 1280;
    diffSliderConf.isShow = true;
  }
  catch {
    Message({
      message: t('操作失败，请稍后再试！'),
      theme: 'error',
      width: 'auto',
    });
  }
};

// 处理批量编辑或删除
const handleBatchOperate = (type: string) => {
  // 批量删除
  if (type === 'delete') {
    Object.assign(deleteConfirm, {
      isShow: true,
      mode: 'batch',
      resources: selectedRows.value.map(row => ({
        id: row.id,
        name: row.name,
        path: row.path,
      })),
    });
    return;
  }
  // 批量编辑
  dialogData.isShow = true;
  dialogData.title = t('批量编辑资源（共{count}个）', { count: selectedRowKeys.value.length });
};

// 处理导出弹窗显示
const handleExport = async ({ value }: { value: string }) => {
  switch (value) {
    case 'selected':
      exportParams.resource_ids = [...selectedRowKeys.value];
      exportParams.resource_filter_condition = undefined;
      break;
    case 'filtered':
      exportParams.resource_filter_condition = apiQuery.value;
      exportParams.resource_ids = undefined;
      break;
    case 'all':
      exportParams.resource_filter_condition = undefined;
      exportParams.resource_ids = undefined;
      break;
  }
  if (['filtered'].includes(value)) {
    handleShowBatch();
    return;
  }
  exportParams.export_type = value;
  exportDialogConfig.exportFileDocType = 'resource';
  exportDialogConfig.isShow = true;
};

// 导出下载
const handleExportDownload = async () => {
  const params = exportParams;
  exportDialogConfig.loading = true;
  try {
    if (exportDialogConfig.exportFileDocType === 'resource') {
      await exportResources(gatewayId, params);
    }
    else {
      await exportDocs(gatewayId, params);
    }
    Message({
      message: t('导出成功'),
      theme: 'success',
      width: 'auto',
    });
    exportDialogConfig.isShow = false;
  }
  catch (e) {
    Message({
      message: await getRequestErrorMessage(e, t('导出失败')),
      theme: 'error',
      width: 'auto',
    });
  }
  finally {
    exportDialogConfig.loading = false;
  }
};

// 批量编辑确认
const handleBatchConfirm = async () => {
  const ids = [...selectedRowKeys.value];
  const params = {
    ids,
    is_public: batchEditData.value.isPublic,
    allow_apply_permission: batchEditData.value.allowApply,
    is_update_labels: batchEditData.value.isUpdateLabels,
    label_ids: batchEditData.value.labelIds,
  };
  await batchEditResources(gatewayId, params);
  dialogData.isShow = false;
  batchEditData.value.isUpdateLabels = false;
  batchEditData.value.labelIds = [];
  Message({
    message: t('编辑成功'),
    theme: 'success',
    width: 'auto',
  });
  handleClearSelection();
  tableRef.value!.fetchData(apiQuery.value);
};

const handleBatchCancel = () => {
  dialogData.isShow = false;
  batchEditData.value.isUpdateLabels = false;
};

// 处理导入跳转
const handleImport = (v: IDropList) => {
  const routerName = v.value === 'doc' ? 'ResourceImportDoc' : 'ResourceImport';
  router.push({ name: routerName });
};

// 展示文档
const handleShowDoc = (data: IResourceRow, languages = 'zh') => {
  curResource.value = data;
  resourceId.value = data.id; // 资源id
  docSliderConf.title = `${t('文档详情')}【${data.name}】`;
  docSliderConf.languages = languages;
  docSliderConf.isShowDocSide = true;
};

// 改变侧栏边title
const handleUpdateTitle = (type: string, isUpdate?: boolean) => {
  if (type === 'cancel') {
    docSliderConf.title = `${t('文档详情')}【${curResource.value.name}】`;
  }
  else {
    docSliderConf.title = `${isUpdate ? t('更新') : t('创建')}【${curResource.value.name}】`;
  }
};

// 处理保存成功 删除成功 重新请求列表
const handleSuccess = () => {
  tableRef.value!.fetchData(apiQuery.value);
  handleShowVersion();
  refreshPathConflicts();
};

// 获取资源是否需要发版本更新
const handleShowVersion = async () => {
  try {
    const res = await checkNeedNewVersion(gatewayId);
    versionConfigs.needNewVersion = res.need_new_version;
    versionConfigs.versionMessage = res.need_new_version ? res.msg : '';
  }
  catch (error: unknown) {
    versionConfigs.needNewVersion = false;
    versionConfigs.versionMessage = (error as { msg?: string })?.msg ?? '';
  }
};

// 重新检测编辑区资源的路由冲突
const refreshPathConflicts = () => {
  alertTipsRef.value?.refresh();
};

// 处理标签点击
const handleEditLabel = (data: IResourceRow) => {
  resourceId.value = data.id;
  tableData.value.forEach((item) => {
    item.isEditLabel = false;
  });
  curLabelIds.value = data.labels.map(item => item.id);
  curLabelIdsbackUp.value = cloneDeep(curLabelIds.value);
  data.isEditLabel = true;
};

// 生成版本功能
const handleCreateResourceVersion = async () => {
  const response = await getVersionList(gatewayId, {
    offset: 0,
    limit: 10,
  });
  if (!response.results.length) {
    diffSourceId.value = 'current';
  }
  else {
    diffSourceId.value = response.results[0]?.id || '';
  }
  createResourceVersionRef.value?.showReleaseSideslider();
};

// 获取标签数据
const getLabelsData = async () => {
  const res = await getLabelList(gatewayId);
  labelsData.value = res.map(e => ({
    ...e,
    isEdited: false,
  }));
};

// 未做变更关闭select下拉
const handleCloseSelect = (row: IResourceRow, newLabelData: ILabelItem[] = []) => {
  row.isEditLabel = false;
  // 接收新的标签数据，检查标签的 name 是否有变化，有则重新获取列表数据
  // 用于修复标签更改名称后，SelectCheckBox 组件的 updated 不能触发，列表中的标签名没有相应更新的 bug
  if (newLabelData.length > 0) {
    const diff = differenceBy(row.labels, newLabelData, 'name');
    if (diff.length > 0) {
      tableRef.value!.fetchData(apiQuery.value);
      init();
    }
  }
};

// 更新成功
const handleUpdateLabelSuccess = () => {
  tableRef.value!.fetchData(apiQuery.value);
  init();
};

const handleUpdated = () => {
  tableRef.value!.fetchData(apiQuery.value);
};

// 删除成功
const handleDeleteSuccess = () => {
  tableRef.value!.fetchData(apiQuery.value);
  refreshPathConflicts();
  isCollapsed.value = true;
};

const handleUpdateLabelsChange = (v: boolean) => {
  if (!v) {
    batchEditData.value.labelIds = [];
  }
};

const recoverPageStatus = () => {
  isCollapsed.value = resourceSettingStore.getPageStatus.isCollapsed;
};

const handleVersionCreated = () => {
  tableRef.value!.fetchData(apiQuery.value, { resetPage: true });
  handleShowVersion();
  refreshPathConflicts();
};

onBeforeRouteLeave((to) => {
  if (to.name === 'ResourceEdit') {
    const { current, pageSize } = tableRef.value!.getPagination();
    resourceSettingStore.setPagination({
      current,
      pageSize,
    });
  }
  else {
    resourceSettingStore.setPagination(null);
  }
});

const getTableData = async (
  params: IGatewaysResourcesListQuery,
): Promise<ICountAndResults<IResourceRow>> => getResourceList(gatewayId, params);

const handleClearSelection = () => {
  selectedRows.value = [];
  selectedRowKeys.value = [];
  tableRef.value?.handleResetSelection();
};

const handleSelectionChange = ({ selections, selectionsRowKeys }: ITableSelection<TableRow<IResourceRow>>) => {
  selectedRows.value = selections;
  selectedRowKeys.value = selectionsRowKeys as number[];
};

const closeMoreDropdown = () => {
  moreDropdownRef.value?.popoverRef?.hide?.();
  isMoreDropdownOpen.value = false;
};

const handleMoreAction = (action: () => unknown) => {
  closeMoreDropdown();
  action();
};

const handleMoreCreateVersion = () => {
  if (!versionConfigs.needNewVersion) {
    return;
  }
  handleMoreAction(handleCreateResourceVersion);
};

const handleMoreImport = (v: IDropList) => {
  closeMoreDropdown();
  handleImport(v);
};

const handleMoreExport = (v: IDropList) => {
  closeMoreDropdown();
  handleExport(v);
};

const handleCollapseChange = (collapsed: boolean) => {
  isCollapsed.value = collapsed;
};

onMounted(() => {
  init();
  if (route.meta.pageStatus) {
    recoverPageStatus();
  }

  // 从资源编辑页返回且无筛选 query 时恢复原翻页位置，否则按当前筛选条件执行一次首屏查询
  if (!Object.keys(route.query).length && resourceSettingStore.previousPagination) {
    const { current, pageSize } = resourceSettingStore.previousPagination;
    resourceSettingStore.setPagination(null);
    markInitialFetchDispatched();
    tableRef.value?.setPagination({
      current,
      pageSize,
    });
  }
  else {
    startInitialFetch();
  }
});

</script>

<style lang="scss" scoped>
:deep(.bk-popover) {
  .bk-pop2-content {
    .bk-table-head-filter {
      .content-footer {
        display: none;
      }
    }
  }
}

.resize-layout-wrapper {
  height: 100%;

  :deep(.primary-table-wrapper .t-table__body) {
    tr.resource-row-selected,
    tr.resource-row-selected:hover {
      background-color: var(--ag-color-primary-light) !important;

      > td {
        background-color: var(--ag-color-primary-light) !important;
      }
    }
  }
}

:deep(.auth-config-col) {
  overflow: visible !important;
  vertical-align: middle;
  white-space: normal !important;

  .t-table__ellipsis,
  .t-text-ellipsis {
    display: block;
    overflow: visible;
    text-overflow: unset;
    white-space: normal;
  }
}

:deep(.auth-config-tags) {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  max-width: 100%;
  padding: 2px 0;
}

.more-dropdown-icon {
  font-size: var(--ag-font-size-xl) !important;
  transition: transform .5s !important;

  &.is-open {
    transform: rotate(180deg) !important;
  }
}

.nest-dropdown {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  min-width: 120px;

  .dropdown-item-disabled {
    color: var(--ag-text-disabled);
    cursor: not-allowed;
  }
}

.nest-dropdown-sub {
  width: 100%;

  :deep(.dropdown-text) {
    justify-content: space-between;
    width: 100%;
    padding: 0 12px;
    font-size: var(--ag-font-size-xs);
    line-height: 32px;
    color: var(--ag-text-regular);

    &:hover {
      background-color: var(--ag-bg-hover);
    }
  }
}

.resource-tab-panel {
  display: flex;
  flex-direction: column;
  min-width: 0;
  height: 100%;

  :deep(.bk-tab-header) {
    flex-shrink: 0;
    overflow-x: auto;
  }

  :deep(.bk-tab-header-item) {
    flex-shrink: 0;
    padding: 0 24px !important;
  }

  :deep(.bk-tab-content) {
    flex: 1;
    min-width: 0;
    min-height: 0;
    padding: 0;
    background: var(--ag-bg-surface);
  }

  :deep(.bk-tab-panel) {
    min-width: 0;
    height: 100%;
  }
}

.edit-labels-container {
  .select-labels {
    display: inline-block;
    width: 240px;
    margin-top: 0 !important;
    margin-left: 16px;
  }
}

.operate-btn-wrapper,
.batch-status {
  display: flex;
}

.operate-btn {
  .apigateway-icon {
    margin-right: 8px;

    &.icon-ag-chahao {
      font-size: var(--ag-font-size-base);
    }
  }
}

#resource-setting-aside {
  min-width: 0;
  height: 100%;
  overflow: hidden;
}

.resource-detail {
  height: 100%;

  // 与同级资源详情页签及页签标题保持 24px 水平对齐
  &.plugin-manage-panel {
    padding: 16px 24px;
  }
}

.form-item-name {
  :deep(.bk-form-error) {
    position: relative;
  }
}
</style>
