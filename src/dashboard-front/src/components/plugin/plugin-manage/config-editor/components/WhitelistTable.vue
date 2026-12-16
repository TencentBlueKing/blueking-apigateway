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
  <div>
    <BkButton
      class="mr-10px"
      @click="handleBatchRemovePolicy"
    >
      {{ t('批量删除') }}
    </BkButton>
    <BkButton
      class="mr-10px"
      @click="handleAddResource"
    >
      {{ t('添加') }}
    </BkButton>
    <!-- 按蓝鲸应用 ID 资源名称搜索 -->
    <BkSearchSelect
      v-model="searchFilters"
      class="float-right w-500px"
      :placeholder="t('搜索')"
      show-popover-tag-change
      clearable
      :data="searchResourceCondition"
      :show-condition="false"
      @change="formatFilterData"
      @clear="clearSearchFilters"
    />

    <BkLoading :loading="isTableLoading">
      <BkTable
        :data="pagingList"
        remote-pagination
        size="small"
        :max-height="600"
        :pagination="pagination"
        class="mt-15px"
        border="outer"
        @header-dragend="dragendColumn"
        @row-click="tableRowClick"
        @page-value-change="handlePageChange"
        @page-limit-change="handlePageLimitChange"
        @select-all="handleSelectAll"
        @selection-change="handleResourceSelect"
      >
        <BkTableColumn
          align="center"
          width="40"
        >
          <template #default="{ row }">
            <div
              v-if="row.dimension !== 'api'"
              class="play-shape"
              :class="[row.isIconView ? 'is-expanded' : 'is-collapsed']"
            />
          </template>
        </BkTableColumn>
        <BkTableColumn
          type="selection"
          width="60"
          align="center"
        />
        <BkTableColumn
          :label="t('蓝鲸应用 ID')"
          prop="bk_app_code"
        />
        <BkTableColumn
          :label="t('类型')"
          prop="dimension"
        >
          <template #default="{ row }">
            <template v-if="row.dimension === 'api'">
              {{ t('全部资源') }}
            </template>
            <template v-if="row.dimension === 'resource'">
              {{ t('具体资源') }}
            </template>
          </template>
        </BkTableColumn>
        <BkTableColumn
          :label="t('资源')"
          prop="resource_ids"
          :show-overflow-tooltip="false"
        >
          <template #default="{ row }">
            <template v-if="row.dimension === 'api'">
              *
            </template>
            <template v-else>
              <template v-if="row.resource_ids && row.resource_ids.length && !row.isIconView">
                <BkPopover placement="top">
                  <div
                    class="parent"
                    :style="{ 'height': row.rowHeight }"
                  >
                    <!-- 设置宽度 -->
                    <div
                      class="column-wrapper"
                      :style="{ width: eleTargetWidth + 'px' }"
                    >
                      <span
                        v-for="(item, index) in formattedData(row.resource_ids)"
                        :key="item.id"
                      >
                        {{ item.name }}<span v-if="!(index === row.resource_ids.length - 1)">,</span>
                      </span>
                    </div>
                  </div>
                  <template #content>
                    <div class="whitespace-normal">
                      <p
                        v-for="item in formattedData(row.resource_ids)"
                        :key="item.id"
                      >
                        {{ item.name }}
                      </p>
                    </div>
                  </template>
                </BkPopover>
              </template>
              <template v-else-if="row.isIconView">
                <div
                  class="parent"
                  :style="{ 'height': row.rowHeight }"
                >
                  <div>
                    <span
                      v-for="item in formattedData(row.resource_ids)"
                      :key="item.id"
                      class="text-view"
                    >
                      {{ item.name }}
                    </span>
                  </div>
                </div>
              </template>
              <template v-else>
                --
              </template>
            </template>
          </template>
        </BkTableColumn>
        <BkTableColumn
          :label="t('操作')"
          :show-overflow-tooltip="false"
          width="120"
        >
          <template #default="{ row }">
            <BkButton
              class="mr-10px"
              text
              theme="primary"
              @click.stop="handleEditResource(row)"
            >
              {{ t('编辑') }}
            </BkButton>
            <BkPopConfirm
              placement="top"
              :content="t('确认删除？')"
              @confirm="handlerDeletePolicy(row)"
            >
              <BkButton
                class="mr-10px"
                text
                theme="primary"
              >
                {{ t('删除') }}
              </BkButton>
            </BkPopConfirm>
          </template>
        </BkTableColumn>
        <template #empty>
          <AgTableEmpty
            :empty-type="tableEmptyConf.emptyType"
            :abnormal="tableEmptyConf.isAbnormal"
            @refresh="getTableData"
            @clear-filter="handleClearFilterKey"
          />
        </template>
      </BkTable>
    </BkLoading>

    <BkSideslider
      v-model:is-show="resourceSliderConf.isShow"
      :title="resourceSliderConf.title"
      :width="800"
      quick-close
      :before-close="handleBeforeClose"
      @hidden="sidesliderHidden"
    >
      <template #default>
        <div class="p30">
          <BkForm
            ref="validateForm1"
            :label-width="30"
            :model="curResource"
            :rules="rules"
          >
            <BkFormItem label="">
              <p class="top-tips">
                {{ t('你将对指定的蓝鲸应用添加免用户认证白名单') }}
              </p>
            </BkFormItem>
            <BkFormItem
              :label="t('蓝鲸应用 ID')"
              required
              :label-width="150"
              property="bkAppCode"
              :rules="rules.bkAppCode"
              error-display-type="normal"
            >
              <BkInput
                v-model="curResource.bkAppCode"
                :placeholder="t('请输入应用 ID')"
                :disabled="resourceSliderConf.type === 'edit'"
              />
            </BkFormItem>
            <BkFormItem label="">
              <p class="top-tips">
                {{ t('请选择要添加的资源') }}
              </p>
            </BkFormItem>
            <BkFormItem
              label=""
              :label-width="56"
            >
              <BkRadioGroup
                v-model="manner"
                class="block"
              >
                <BkRadio label="api">
                  {{ t('全部资源') }}
                  <i
                    v-bk-tooltips.right="t('包括网关下所有资源，包括未来新创建的资源')"
                    class="apigateway-icon icon-ag-info expand-icon"
                  />
                </BkRadio>
                <br>
                <BkRadio
                  label="resource"
                  class="ml-0!"
                >
                  {{ t('具体资源') }}
                  <i
                    v-bk-tooltips.right="t('仅包含当前选择的资源')"
                    class="apigateway-icon icon-ag-info expand-icon"
                  />
                </BkRadio>
              </BkRadioGroup>
            </BkFormItem>
            <BkFormItem
              v-if="manner === 'resource'"
              label=""
            >
              <div class="white-transfer-wrapper">
                <BkTransfer
                  ext-cls="resource-transfer-wrapper"
                  :target-list="resourceTargetList"
                  :source-list="resourceList"
                  display-key="name"
                  setting-key="id"
                  :title="[t('未选资源'), t('已选资源')]"
                  searchable
                  @change="handleResourceChange"
                >
                  <template #source-option="data">
                    <div
                      class="transfer-source-item"
                      :title="data.name"
                    >
                      {{ data.name }}
                    </div>
                  </template>
                  <template #target-option="data">
                    <div
                      class="transfer-source-item"
                      :title="data.name"
                    >
                      {{ data.name }}
                    </div>
                  </template>
                </BkTransfer>
                <p class="tips-text">
                  <AgIcon
                    name="info"
                    class="expand-icon"
                  />
                  {{ t('仅展示需要认证用户的资源') }}
                </p>
              </div>
            </BkFormItem>
            <BkFormItem label="">
              <BkButton
                theme="primary"
                class="mr-10px"
                :disabled="confirmLoading"
                @click="handleBindResource"
              >
                {{ t('确定') }}
              </BkButton>
              <BkButton @click="handleHideResourceSlider">
                {{ t('取消') }}
              </BkButton>
            </BkFormItem>
          </BkForm>
        </div>
      </template>
    </BkSideslider>
  </div>
</template>

<script lang="ts" setup>
import { json2Yaml, yaml2Json } from '../yaml';
import { throttle } from 'lodash-es';
import {
  SearchSelect as BkSearchSelect,
  Table as BkTable,
  Transfer as BkTransfer,
  type Form,
  InfoBox,
  Message,
} from 'bkui-vue';
import type { ISearchItem, ISearchValue } from 'bkui-vue/lib/search-select/utils';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';
import { useRouteParams } from '@vueuse/router';
import { getVerifiedUserRequiredResources } from '@/services/source/gateway/resource';
import type { IResourceWithVerifiedUserRequiredOutput } from '@/services/types/gateway/resource';

type WhitelistDimension = 'api' | 'resource';

interface IWhitelistPolicyItem {
  bk_app_code: string
  dimension: WhitelistDimension
  resource_ids: number[]
}

interface IWhitelistPolicyRow extends IWhitelistPolicyItem {
  rowHeight: string
  isIconView: boolean
}

interface IWhitelistSearchParams {
  bk_app_code: string
  resource_id: string | number
}

interface IFormRule {
  required?: boolean
  regex?: RegExp
  validator?: (value: string) => boolean
  message: string
  trigger: string
}

interface IProps {
  yamlStr?: string
  type?: string
}

const {
  yamlStr = '',
  type = 'create',
} = defineProps<IProps>();

const BkTableColumn = BkTable.Column;

const { t } = useI18n();

const gatewayId = useRouteParams('id', 0, { transform: Number });
const validateForm1 = useTemplateRef<InstanceType<typeof Form>>('validateForm1');
const keyword = ref('');
const dataList = ref<IWhitelistPolicyRow[]>([]);
const pagingList = ref<IWhitelistPolicyRow[]>([]);
const searchList = ref<IWhitelistPolicyRow[]>([]);
const pagination = reactive({
  current: 1,
  count: 0,
  limit: 10,
});
const whiteListPolicyList = ref<IWhitelistPolicyRow[]>([]);
const resourceSliderConf = reactive({
  isShow: false,
  type: 'add',
  title: t('添加白名单'),
});
const resourceTargetList = ref<number[]>([]);
const resourceList = ref<IResourceWithVerifiedUserRequiredOutput[]>([]);
const resourceIds = ref<number[]>([]);
const manner = ref<WhitelistDimension>('api');
const curResource = reactive({ bkAppCode: '' });
const isTableLoading = ref(false);
const confirmLoading = ref(false);
const searchResourceCondition = reactive<ISearchItem[]>([
  {
    name: t('蓝鲸应用 ID'),
    id: 'bk_app_code',
    children: [],
  },
  {
    name: t('资源名称'),
    id: 'resource_id',
    children: [],
  },
]);
const searchFilters = ref<ISearchValue[]>([]);
const searchParams = ref<IWhitelistSearchParams>({
  bk_app_code: '',
  resource_id: '',
});
const eleTargetWidth = ref<string | number>('150');
const rules = reactive<{ bkAppCode: IFormRule[] }>({
  bkAppCode: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'blur',
    },
    {
      regex: /^[a-z0-9][a-z0-9_-]{0,31}$/,
      message: t('由小写字母、数字、连字符(-)组成，首字符必须是字母，长度小于 32 个字符'),
      trigger: 'blur',
    },
  ],
});
const tableEmptyConf = ref<{
  emptyType: 'error' | 'empty' | 'search-empty' | 'searchEmpty' | undefined
  isAbnormal: boolean
}>({
  emptyType: undefined,
  isAbnormal: false,
});
const sourceEl = ref<NodeListOf<Element> | null>(null);

const formattedData = computed(() => {
  return (ids: number[]): IResourceWithVerifiedUserRequiredOutput[] => {
    return resourceList.value.filter(item => ids.includes(item.id));
  };
});

watch(
  () => keyword.value,
  (value) => {
    if (value === '') {
      getTableData();
    }
  },
);

watch(
  () => searchFilters.value,
  () => {
    nextTick(() => {
      searchParams.value.bk_app_code = '';
      searchParams.value.resource_id = '';
      searchFilters.value.forEach((item) => {
        const firstValue = item.values?.[0]?.id;
        if (item.id === 'bk_app_code') {
          searchParams.value.bk_app_code = firstValue !== undefined ? String(firstValue) : '';
        }
        else if (item.id === 'resource_id') {
          searchParams.value.resource_id = firstValue ?? '';
        }
      });
    });
  },
);

watch(
  () => searchParams.value.bk_app_code,
  () => {
    pagination.current = 1;
    pagination.count = 0;
    getSearchDataList();
  },
);

watch(
  () => searchParams.value.resource_id,
  () => {
    pagination.current = 1;
    pagination.count = 0;
    getSearchDataList();
  },
);

const handleBeforeClose = async () => true;

const removeResourceScroll = () => {
  sourceEl.value?.forEach((el) => {
    el.removeEventListener('scroll', hideToolTips);
  });
};

const hideToolTips = throttle(() => {
  const tipsEl = document.querySelectorAll('.tippy-popper');
  if (tipsEl.length) {
    tipsEl[0]?.parentNode?.removeChild(tipsEl[tipsEl.length - 1]);
  }
}, 60);

const handleResourceScroll = async () => {
  nextTick(() => {
    sourceEl.value = document.querySelectorAll('.white-transfer-wrapper ul.content');
    sourceEl.value.forEach((el) => {
      el.addEventListener('scroll', hideToolTips);
    });
  });
};

const updateTableEmptyConfig = () => {
  tableEmptyConf.value.isAbnormal = false;
  if (searchFilters.value?.length || !pagingList.value.length) {
    tableEmptyConf.value.emptyType = 'searchEmpty';
    return;
  }
  if (searchFilters.value?.length) {
    tableEmptyConf.value.emptyType = 'empty';
    return;
  }
  tableEmptyConf.value.emptyType = undefined;
};

const handleClearFilterKey = () => {
  searchFilters.value = [];
  getTableData();
  updateTableEmptyConfig();
};

const getResourcesViewWidth = () => {
  nextTick(() => {
    setTimeout(() => {
      let content: Element | null = document.querySelector('.parent');
      while (content && content.tagName !== 'BODY') {
        content = content.parentElement;
        if (content?.className === 'cell') {
          eleTargetWidth.value = content.clientWidth - 20;
          break;
        }
      }
    }, 0);
  });
};

const dragendColumn = (newWidth?: number) => {
  if (typeof newWidth === 'number') {
    eleTargetWidth.value = newWidth - 20;
  }
};

const tableRowClick = (_e: MouseEvent, row: IWhitelistPolicyRow) => {
  handlerIcon(row);
};

const clearSearchFilters = () => {
  getTableData();
};

const filterSearchList = (key: 'all' | 'bk_app_code' | 'resource_id') => {
  isTableLoading.value = true;
  if (key === 'all') {
    pagingList.value = dataList.value.filter(item =>
      item.bk_app_code === searchParams.value.bk_app_code
      && item.resource_ids.includes(Number(searchParams.value.resource_id)));
  }
  else if (key === 'bk_app_code') {
    pagingList.value = dataList.value.filter(item =>
      item.bk_app_code === searchParams.value.bk_app_code);
  }
  else {
    pagingList.value = dataList.value.filter(item =>
      item.resource_ids.includes(Number(searchParams.value.resource_id)));
  }
  searchList.value = pagingList.value;
  pagination.count = pagingList.value.length || 0;
  setTimeout(() => {
    isTableLoading.value = false;
  }, 300);
};

const getSearchDataList = () => {
  if (!searchParams.value.bk_app_code && !searchParams.value.resource_id) {
    getTableData();
    return;
  }
  if (searchParams.value.bk_app_code && searchParams.value.resource_id) {
    filterSearchList('all');
  }
  else {
    if (searchParams.value.bk_app_code) {
      filterSearchList('bk_app_code');
    }
    if (searchParams.value.resource_id) {
      filterSearchList('resource_id');
    }
  }
  updateTableEmptyConfig();
};

const formatFilterData = () => {
  const map: Record<string, ISearchValue> = {};
  searchFilters.value.forEach((filter) => {
    map[filter.id] = filter;
  });
  searchFilters.value = Object.values(map);
};

const handlerIcon = (data: IWhitelistPolicyRow) => {
  if (data.rowHeight === 'auto' || !data.isIconView) {
    pagingList.value.forEach((item) => {
      item.rowHeight = 'auto';
    });
    data.rowHeight = `${data?.resource_ids?.length * 30}px`;
  }
  else {
    pagingList.value.forEach((item) => {
      item.rowHeight = 'auto';
    });
  }
  if (!data.isIconView) {
    pagingList.value.forEach((item) => {
      item.isIconView = false;
    });
    data.isIconView = true;
  }
  else {
    pagingList.value.forEach((item) => {
      item.isIconView = false;
    });
  }
};

const clearSidesliderForm = () => {
  resourceIds.value = [];
  curResource.bkAppCode = '';
  manner.value = 'api';
};

const handleHideResourceSlider = () => {
  resourceSliderConf.isShow = false;
  clearSidesliderForm();
};

const handleBindResource = () => {
  confirmLoading.value = true;
  validateForm1.value?.validate().then(() => {
    if (resourceSliderConf.type === 'add') {
      handlerAddPolicy();
    }
    else {
      handlerUpdatePolicy();
    }
  }, () => {
    confirmLoading.value = false;
  });
};

// 接口数组转换
const yamlConvertJson = (rawYaml: string) => {
  const parsed = yaml2Json(rawYaml).data;
  const list = parsed && typeof parsed === 'object' && 'exempted_apps' in parsed && Array.isArray(parsed.exempted_apps)
    ? (parsed.exempted_apps as IWhitelistPolicyItem[])
    : [];
  if (list.length) {
    dataList.value = list.map(item => ({
      bk_app_code: item.bk_app_code,
      dimension: item.dimension,
      resource_ids: item.resource_ids ?? [],
      rowHeight: 'auto',
      isIconView: false,
    }));
    // 排序
    dataList.value.sort((a, b) => (`${a.bk_app_code}`).localeCompare(b.bk_app_code));
  }
  getTableData();
};

const jsonConvertYaml = () => {
  const mapList = dataList.value.map(item => ({
    bk_app_code: item.bk_app_code,
    dimension: item.dimension,
    resource_ids: item.resource_ids,
  }));
  const jsonStr = JSON.stringify({ exempted_apps: mapList });

  return json2Yaml(jsonStr);
};

const sendPolicyData = () => {
  return jsonConvertYaml();
};

const deleteInBatchesPolicy = () => {
  dataList.value = dataList.value?.filter(x =>
    !whiteListPolicyList.value.some(item => x.bk_app_code === item.bk_app_code));
  whiteListPolicyList.value = [];
  getTableData();
};

const handlerDeletePolicy = (data: IWhitelistPolicyRow) => {
  for (let i = 0; i < dataList.value.length; i++) {
    if (dataList.value[i].bk_app_code === data.bk_app_code) {
      dataList.value.splice(i, 1);
      break;
    }
  }
  getSearchDataList();
  getTableData();
  Message({
    theme: 'success',
    message: t('删除成功'),
  });
};

const handlerUpdatePolicy = () => {
  const dimension = manner.value;
  const ids = dimension === 'api' ? [] : resourceIds.value;
  dataList.value.forEach((item) => {
    if (item.bk_app_code === curResource.bkAppCode) {
      item.dimension = dimension;
      item.resource_ids = ids;
    }
  });
  handleHideResourceSlider();
  getTableData();
  Message({
    theme: 'success',
    message: t('编辑成功'),
  });
  confirmLoading.value = false;
};

const handlerAddPolicy = () => {
  const dimension = manner.value;
  const ids = dimension === 'api' ? [] : resourceIds.value;
  dataList.value.push({
    bk_app_code: curResource.bkAppCode,
    dimension,
    resource_ids: ids,
    rowHeight: 'auto',
    isIconView: false,
  });
  handleHideResourceSlider();
  getTableData();
  Message({
    theme: 'success',
    message: t('新增成功'),
  });
  confirmLoading.value = false;
};

const handleResourceChange = (
  _sourceList: IResourceWithVerifiedUserRequiredOutput[],
  _targetList: IResourceWithVerifiedUserRequiredOutput[],
  targetValueList: (string | number)[],
) => {
  resourceIds.value = targetValueList.map(Number);
};

const handleResourceSelect = ({ row, checked }: {
  row: IWhitelistPolicyRow
  checked: boolean
}) => {
  if (checked) { // 选中单行
    whiteListPolicyList.value?.push(row);
  }
  else { // 取消选中
    whiteListPolicyList.value = whiteListPolicyList.value?.filter(item =>
      item?.bk_app_code !== row.bk_app_code);
  }
};

const handleSelectAll = ({ checked, data }: {
  checked: boolean
  data: IWhitelistPolicyRow[]
}) => {
  if (checked) {
    whiteListPolicyList.value = data;
  }
  else {
    whiteListPolicyList.value = [];
  }
};

const sidesliderHidden = () => {
  clearSidesliderForm();
  removeResourceScroll();
};

const handleBatchRemovePolicy = () => {
  if (!whiteListPolicyList.value?.length) {
    Message({
      theme: 'error',
      message: t('请选择要删除的白名单'),
    });
    return false;
  }

  InfoBox({
    title: t('确认要批量删除白名单？'),
    onConfirm() {
      deleteInBatchesPolicy();
    },
  });
};

const handlePageLimitChange = (limit: number) => {
  pagination.limit = limit;
  pagination.current = 1;
  getTableData();
};

const handlePageChange = (newPage: number) => {
  pagination.current = newPage;
  getTableData();
};

const getTableData = () => {
  isTableLoading.value = true;
  let pageSize = Math.ceil(dataList.value.length / pagination.limit);
  let tableDataList = dataList.value;
  // 筛选条件数据
  if (searchParams.value.bk_app_code || searchParams.value.resource_id) {
    tableDataList = searchList.value;
    pageSize = Math.ceil(searchList.value.length / pagination.limit);
  }
  if (pageSize < pagination.current) {
    pagination.current = pageSize;
  }
  if (pagination.current < 1) {
    pagination.current = 1;
  }
  const startCurrent = pagination.current - 1;
  pagingList.value = tableDataList?.slice(
    startCurrent < 0 ? 0 : startCurrent * pagination.limit,
    pagination.current * pagination.limit,
  );
  pagination.count = tableDataList?.length || 0;
  // 添加子项
  searchResourceCondition[0].children = tableDataList?.map(item => ({
    id: item.bk_app_code,
    name: item.bk_app_code,
  }));
  setTimeout(() => {
    isTableLoading.value = false;
  }, 300);
};

const handleAddResource = () => {
  resourceSliderConf.isShow = true;
  resourceSliderConf.type = 'add';
  resourceSliderConf.title = t('添加白名单');
  resourceTargetList.value = [];
  if (rules.bkAppCode.length === 2) {
    rules.bkAppCode.push({
      validator: (value: string) => {
        const filterArr = dataList.value.filter(item => item.bk_app_code === value);
        return !filterArr.length;
      },
      message: t('该蓝鲸应用 ID 白名单已存在'),
      trigger: 'blur',
    });
  }
  handleResourceScroll();
};

const handleEditResource = (data: IWhitelistPolicyRow) => {
  resourceSliderConf.isShow = true;
  resourceSliderConf.type = 'edit';
  resourceSliderConf.title = t('编辑白名单');
  curResource.bkAppCode = data.bk_app_code;
  manner.value = data.dimension;
  resourceTargetList.value = data.resource_ids;
  if (rules.bkAppCode.length > 2) {
    rules.bkAppCode.pop();
  }
  handleResourceScroll();
};

const getResourcesData = async () => {
  const query = {
    offset: 0,
    limit: 10000,
  };
  resourceList.value = await getVerifiedUserRequiredResources(gatewayId.value, query);
  searchResourceCondition[1].children = resourceList.value.map(item => ({
    id: String(item.id),
    name: item.name,
  }));
};

const init = () => {
  nextTick(() => {
    getTableData();
  });
  getResourcesData();
};

onMounted(() => {
  dragendColumn();
  getResourcesViewWidth();
});

init();
if (type === 'edit') {
  yamlConvertJson(yamlStr || '');
}

defineExpose({ sendPolicyData });

</script>

<style lang="scss" scoped>
.top-tips {
  font-size: var(--ag-font-size-base);
  font-weight: bold;
  line-height: 1;
  color: var(--ag-text-regular);
}

.expand-icon {
  font-size: var(--ag-font-size-md);
}

.white-transfer-wrapper {
  padding: 20px;
  padding-bottom: 10px;
  background-color: rgb(244 247 250);
  border: 1px solid #dde4eb;

  .expand-icon {
    color: var(--ag-text-regular);
  }

  .tips-text {
    margin-top: 8px;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-regular);
  }
}

.play-shape {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  height: 20px;
  font-size: var(--ag-font-size-base);
  color: var(--ag-text-disabled);
  cursor: pointer;

  &::before {
    position: absolute;
    padding: 10px;
    content: '';
  }
}

.is-expanded {
  transform: rotate(90deg);
  transition: all var(--ag-transition-slow);
}

.is-collapsed {
  transform: rotate(0deg);
  transition: all var(--ag-transition-base);
}

.parent {
  position: relative;
}

.column-wrapper {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.text-view {
  float: left;
  display: block;
  width: 100%;
}

:deep(.bk-table-footer-wrapper) {
  overflow: auto;
}

:deep(.bk-table-header-wrapper) {
  overflow: auto;
}

.transfer-source-item {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
