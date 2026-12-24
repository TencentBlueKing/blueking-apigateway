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
  <div class="p-24px">
    <McpServerToolbar
      v-model:search-value="searchValues"
      class="mb-16px"
      :placeholder="t('搜索 Skill 名称、描述、标签')"
      :search-data="searchData"
      :is-show-publish-time="false"
      :show-batch-copy="false"
    >
      <template #mcpServerBtn>
        <BkButton
          v-if="canManageSkill"
          class="min-w-88px"
          theme="primary"
          @click="handleUpload"
        >
          {{ t('上传 Skill') }}
        </BkButton>
      </template>
      <template #mcpServerTab>
        <div class="flex mcp-server-tab">
          <div
            v-for="tab of SKILL_STATUS_TAB_LIST"
            :key="tab.id"
            v-bk-tooltips="{
              content: archiveTip,
              disabled: tab.id !== 'archived',
              placement: 'bottom',
            }"
            class="flex items-center mcp-server-tab-item"
            :class="{ 'is-active': tab.id === activeStatusTab }"
            @click.stop="handleStatusTabChange(tab.id)"
          >
            <span
              v-if="tab.id !== 'all'"
              class="ag-dot mr-6px shrink-0 box-border border border-solid"
              :class="tab.id === 'archived' ? 'border-#c4c6cc bg-#f5f7fa' : 'border-#2caf5e bg-#daf6e5'"
            />
            <div>{{ tab.name }}</div>
          </div>
        </div>
      </template>
    </McpServerToolbar>
    <div>
      <AgTable
        ref="tableRef"
        v-model:table-data="tableData"
        cache-identifier="GatewaySkillList"
        show-settings
        table-row-key="skill_id"
        :api-method="getTableData"
        :columns="columns"
        :max-limit-config="{ allocatedHeight: 260, mode: 'tdesign' }"
      >
        <template #empty>
          <div class="pb-8px">
            <AgTableEmpty
              :empty-type="hasSearch ? 'search-empty' : 'empty'"
              :title="hasSearch ? t('没有找到匹配的 Skill') : t('暂无 Skill')"
              @clear-filter="handleClearFilter"
            >
              <template #action>
                <BkButton
                  v-if="!hasSearch && canManageSkill"
                  theme="primary"
                  text
                  class="mt-8px"
                  @click="handleUpload"
                >
                  {{ t('立即上传') }}
                </BkButton>
              </template>
            </AgTableEmpty>
          </div>
        </template>
      </AgTable>
    </div>
    <!-- 上传Skil -->
    <UploadSlider
      ref="uploadRef"
      :gateway-id="gatewayId"
      @done="handleDone"
    />
  </div>
</template>

<script setup lang="tsx">
import { Message } from 'bkui-vue';
import type { ISearchItem, ISearchValue } from 'bkui-vue/lib/search-select/utils';
import { locale } from '@/locales';
import type { IGatewaySkillListItem, ISkillTag, SkillStatus } from '@/services/types/skill';
import type { IGatewaySkillListQuery } from '@/services/types/gateway/skill';
import { useGatewayRole } from '@/hooks/use-gateway-role';
import { popInfoBox } from '@/utils/pop-info-box';
import {
  deleteSkill,
  downloadSkill,
  getSkillList,
  getSkillTags,
  setSkillStatus,
} from '@/services/source/gateway/skill';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { getRequestErrorMessage } from '@/utils/error';
import { getSkillDisplayName } from '@/types/skill';
import { SKILL_STATUS_TAB_LIST } from '@/constants';
import AgOverflowTags from '@/components/base/ag-overflow-tags/Index.vue';
import AgTable, {
  type IAgTableInstance,
  type ITableColumn,
  type TableRow,
} from '@/components/base/ag-table';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';
import McpServerToolbar from '@/components/mcp/mcp-server-toolbar/Index.vue';
import UploadSlider from '@/views/mcp-server/skill/components/UploadSlider.vue';

type SkillStatusFilter = (typeof SKILL_STATUS_TAB_LIST)[number]['id'];

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const featureFlagStore = useFeatureFlag();
const { currentRole } = useGatewayRole();

const canManageSkill = computed(() => currentRole.value === 'administrator');

const tableRef = useTemplateRef<IAgTableInstance<IGatewaySkillListItem>>('tableRef');
const uploadRef = useTemplateRef<InstanceType<typeof UploadSlider>>('uploadRef');
const searchValues = ref<ISearchValue[]>([]);
const tableData = ref([]);
const tagOptions = ref<ISkillTag[]>([]);
const activeStatusTab = ref<SkillStatusFilter>('all');

const gatewayId = computed(() => Number(route.params.id));
type SkillSearchField = Pick<IGatewaySkillListQuery, 'keyword' | 'tag'>;
type SkillSearchParser = (value: string) => SkillSearchField;

// 搜索项 id 到查询参数的映射，新增筛选项时只需在此登记
const SEARCH_PARSERS: Record<string, SkillSearchParser> = {
  keyword: value => ({ keyword: value }),
  tag: value => ({ tag: value }),
};

const archiveTip = computed(() => t('已归档的 Skill 不会在市场中展示，但是仍可正常使用。'));

const searchParams = computed<IGatewaySkillListQuery>(() => searchValues.value.reduce<IGatewaySkillListQuery>(
  (params, option) => {
    const value = String(option.values?.[0]?.id ?? option.values?.[0]?.name ?? '');
    const parse = value ? SEARCH_PARSERS[String(option.id)] : undefined;
    if (!parse) {
      return params;
    }
    return {
      ...params,
      ...parse(value),
    };
  },
  {},
));
// 状态分段筛选与关键词、标签组合生效，选中「全部」时不传 status
const queryParams = computed<IGatewaySkillListQuery>(() => ({
  ...searchParams.value,
  ...(activeStatusTab.value === 'all' ? {} : { status: activeStatusTab.value }),
}));
const hasSearch = computed(() => Object.values(queryParams.value).some(Boolean));
const searchData = computed<ISearchItem[]>(() => [
  {
    name: t('模糊搜索'),
    id: 'keyword',
    placeholder: t('搜索 Skill 名称、描述、标签'),
    children: [],
  },
  {
    name: t('标签'),
    id: 'tag',
    placeholder: t('请选择标签'),
    multiple: false,
    children: tagOptions.value.map(tag => ({
      name: tag.name,
      id: tag.name,
    })),
  },
]);

const renderSkillStatus = (status: SkillStatus) => {
  const archived = status === 'archived';
  return (
    <div class="flex items-center">
      {/* 状态点：8px 环形进度点，边框与浅色底区分使用中 / 已归档 */}
      <span
        class={[
          'ag-dot mr-8px shrink-0 box-border border border-solid',
          archived ? 'border-#c4c6cc bg-#f5f7fa' : 'border-#2caf5e bg-#daf6e5',
        ]}
      />
      <span
        class={archived ? 'underline decoration-dashed underline-offset-4' : ''}
        v-bk-tooltips={{
          content: archiveTip.value,
          disabled: !archived,
        }}
      >
        {archived ? t('已归档') : t('使用中')}
      </span>
    </div>
  );
};

// 多租户下展示成员显示名，未开启展示名渲染时回退到用户名
const renderUserColumn = (value?: string) => (
  featureFlagStore.isEnableDisplayName && Boolean(value)
    ? <span><bk-user-display-name user-id={value} /></span>
    : <span>{value || '--'}</span>
);

const handleCellLeave = (row: TableRow<IGatewaySkillListItem>) => {
  tableRef.value?.handleCellLeave({ row });
};

// 两行截断的说明文本无法复用 AgTable 的单行 truncate 检测，按实际渲染高度判断是否溢出
const handleClampedCellEnter = (event: MouseEvent, row: TableRow<IGatewaySkillListItem>) => {
  const element = event.currentTarget as HTMLElement | null;
  if (!element) {
    return;
  }
  const isOverflow = element.scrollHeight > element.clientHeight;
  if (row.isOverflow !== isOverflow) {
    row.isOverflow = isOverflow;
  }
};

const columns = computed<ITableColumn<IGatewaySkillListItem>[]>(() => [
  {
    title: t('ID / 名称'),
    colKey: 'skill_id',
    width: 240,
    ellipsis: false,
    cell: (_h, { row }) => {
      const displayName = getSkillDisplayName(row, locale.value);
      return (
        <div class="flex flex-col min-w-0">
          <span
            class="color-#3a84ff cursor-pointer truncate"
            v-bk-tooltips={{
              content: row.skill_id,
              placement: 'top',
              disabled: !row.isOverflow,
              extCls: 'max-w-480px break-all',
            }}
            onClick={() => handleView(row.skill_id)}
            onMouseenter={(e: MouseEvent) => {
              tableRef.value?.handleCellEnter({
                e,
                row,
              });
            }}
            onMouseleave={() => handleCellLeave(row)}
          >
            {row.skill_id}
          </span>
          <span
            class="truncate"
            v-bk-tooltips={{
              content: displayName,
              placement: 'top',
              disabled: !row.isOverflow,
              extCls: 'max-w-480px break-all',
            }}
            onMouseenter={(e: MouseEvent) => {
              tableRef.value?.handleCellEnter({
                e,
                row,
              });
            }}
            onMouseleave={() => handleCellLeave(row)}
          >
            {displayName}
          </span>
        </div>
      );
    },
  },
  {
    title: t('状态'),
    colKey: 'status',
    width: 100,
    ellipsis: false,
    cell: (_h, { row }) => renderSkillStatus(row.status),
  },
  {
    title: t('说明'),
    colKey: 'description',
    ellipsis: false,
    cell: (_h, { row }) => (
      <div class="w-full">
        <div
          class="line-clamp-2 break-words"
          v-bk-tooltips={{
            content: row.description,
            placement: 'top',
            disabled: !row.isOverflow,
            extCls: 'max-w-480px break-all',
          }}
          onMouseenter={(e: MouseEvent) => handleClampedCellEnter(e, row)}
          onMouseleave={() => handleCellLeave(row)}
        >
          {row.description || '--'}
        </div>
      </div>
    ),
  },
  {
    title: t('标签'),
    colKey: 'tags',
    width: 140,
    cell: (_h, { row }) => (
      row.tags?.length
        ? (
          <div class="w-full">
            <AgOverflowTags data={row.tags} />
          </div>
        )
        : <span>--</span>
    ),
  },
  {
    title: t('版本'),
    colKey: 'version',
    width: 100,
  },
  {
    title: t('更新人'),
    colKey: 'updated_by',
    width: 120,
    cell: (_h, { row }) => renderUserColumn(row.updated_by),
  },
  {
    title: t('更新时间'),
    colKey: 'updated_time',
    width: 200,
  },
  {
    title: t('操作'),
    colKey: 'operate',
    fixed: 'right',
    width: locale.value?.toLowerCase()?.indexOf('en') > -1 ? 280 : 220,
    cell: (_h, { row }) => {
      const archived = row.status === 'archived';
      return (
        <div class="flex items-center">
          {archived
            ? (
              <bk-button
                text
                theme="primary"
                onClick={() => handleRestore(row)}
              >
                {t('恢复')}
              </bk-button>
            )
            : (
              <bk-button
                text
                theme="primary"
                onClick={() => handleUpdate(row)}
              >
                {t('更新')}
              </bk-button>
            )}
          <bk-button
            class="ml-12px"
            text
            theme="primary"
            onClick={() => handleDownload(row)}
          >
            {t('下载')}
          </bk-button>
          <bk-button
            class="ml-12px"
            text
            theme="primary"
            onClick={() => handleView(row.skill_id, 'versions')}
          >
            {t('历史版本')}
          </bk-button>
          <div
            class="ml-12px"
            onClick={(event: MouseEvent) => event.preventDefault()}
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
                    class="flex items-center justify-center w-20px h-20px cursor-pointer"
                    name="more-fill"
                    size="16"
                  />
                ),
                content: () => (
                  <bk-dropdown-menu>
                    {!archived && (
                      <bk-dropdown-item onClick={() => handleArchive(row)}>
                        <bk-button text>
                          {t('归档')}
                        </bk-button>
                      </bk-dropdown-item>
                    )}
                    <bk-dropdown-item
                      class={{ 'cursor-not-allowed!': !archived }}
                      v-bk-tooltips={{
                        content: t('请先归档再删除'),
                        disabled: archived,
                      }}
                      onClick={(event: MouseEvent) => {
                        event.stopPropagation();
                        handleDelete(row);
                      }}
                    >
                      <bk-button
                        text
                        disabled={!archived}
                      >
                        {t('删除')}
                      </bk-button>
                    </bk-dropdown-item>
                  </bk-dropdown-menu>
                ),
              }}
            </bk-dropdown>
          </div>
        </div>
      );
    },
  },
]);

const getList = () => tableRef.value?.fetchData({ ...queryParams.value }, { resetPage: true });

const getTableData = (params: IGatewaySkillListQuery = {}) =>
  getSkillList(gatewayId.value, {
    ...params,
    ...queryParams.value,
  });

const getTagOptions = async () => {
  try {
    tagOptions.value = await getSkillTags(gatewayId.value) || [];
  }
  catch {
    tagOptions.value = [];
  }
};

const handleUpload = () => {
  uploadRef.value?.show();
};

const handleStatusTabChange = (status: SkillStatusFilter) => {
  if (activeStatusTab.value === status) {
    return;
  }
  activeStatusTab.value = status;
};

const handleClearFilter = () => {
  activeStatusTab.value = 'all';
  searchValues.value = [];
};

const handleUpdate = (skill: IGatewaySkillListItem) => {
  uploadRef.value?.show(skill);
};

const handleDone = () => {
  refresh();
};

const handleDownload = async (skill: IGatewaySkillListItem) => {
  try {
    await downloadSkill(gatewayId.value, skill.skill_id);
    refresh();
  }
  catch (error) {
    Message({
      theme: 'error',
      message: await getRequestErrorMessage(error, t('系统错误')),
    });
  }
};

const handleArchive = (skill: IGatewaySkillListItem) => {
  const name = getSkillDisplayName(skill, locale.value) || skill.name;
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确定归档【{name}】？', { name }),
    subTitle: t('归档后，Agent 在 Skill 市场里找不到这个 Skill，记录保留在列表里，需要时可以恢复或删除。'),
    confirmText: t('归档'),
    confirmButtonTheme: 'danger',
    cancelText: t('取消'),
    onConfirm: async () => {
      await setSkillStatus(gatewayId.value, skill.skill_id, { status: 'archived' });
      Message({
        theme: 'success',
        message: t('归档成功'),
      });
      refresh();
    },
  });
};

const handleRestore = (skill: IGatewaySkillListItem) => {
  const name = getSkillDisplayName(skill, locale.value) || skill.name;
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确定恢复【{name}】？', { name }),
    subTitle: t('恢复后 Skill 重新出现在 Skill 市场，Agent 可以再次获取。'),
    confirmText: t('恢复'),
    confirmButtonTheme: 'primary',
    cancelText: t('取消'),
    onConfirm: async () => {
      await setSkillStatus(gatewayId.value, skill.skill_id, { status: 'published' });
      Message({
        theme: 'success',
        message: t('恢复成功'),
      });
      refresh();
    },
  });
};

const handleDelete = (skill: IGatewaySkillListItem) => {
  if (skill.status !== 'archived') {
    return;
  }
  const name = getSkillDisplayName(skill, locale.value) || skill.name;
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确定删除【{name}】？', { name }),
    subTitle: t('删除操作无法撤回，请谨慎操作'),
    confirmText: t('删除'),
    confirmButtonTheme: 'danger',
    cancelText: t('取消'),
    onConfirm: async () => {
      await deleteSkill(gatewayId.value, skill.skill_id);
      Message({
        theme: 'success',
        message: t('删除成功'),
      });
      refresh();
    },
  });
};

const handleView = (skillId: string, tab?: string) => {
  router.push({
    name: 'McpSkillDetail',
    params: {
      id: String(gatewayId.value),
      skillId,
    },
    query: tab ? { tab } : {},
  });
};

const refresh = () => {
  getList();
  getTagOptions();
};

watch([searchValues, activeStatusTab], () => {
  getList();
}, { deep: true });

onMounted(() => {
  getTagOptions();
});
</script>
