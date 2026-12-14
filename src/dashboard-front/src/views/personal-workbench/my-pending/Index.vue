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
  <TopBar />
  <ApplyTable
    ref="tableCom"
    apply-status="pending"
    :active-tab="personalWorkbenchTab"
    :remote-method="tabItem[personalWorkbenchTab]"
  />
</template>

<script lang="ts" setup>
import { storeToRefs } from 'pinia';
import type { ICountAndResults } from '@/services/types/utils.ts';
import type { IPersonalWorkbenchListQuery, IPersonalWorkbenchListResponse } from '@/services/types/me/workbench.ts';
import type { ITabKey } from '@/types/personal-workbench.ts';
import { getGatewayPendingList, getMcpPendingList } from '@/services/source/me/workbench';
import { usePersonalWorkbench } from '@/stores/usePersonalWorkbench';
import { usePersonalWorkbenchListRefresh } from '../common/use-list-refresh';
import TopBar from '@/views/personal-workbench/components/TopBar.vue';
import ApplyTable from '@/views/personal-workbench/components/ApplyTable.vue';

const tabItem: Record<ITabKey, (
  params: IPersonalWorkbenchListQuery,
) => Promise<ICountAndResults<IPersonalWorkbenchListResponse>>> = {
  gateway: getGatewayPendingList,
  mcp: getMcpPendingList,
};

const tableCom = useTemplateRef<InstanceType<typeof ApplyTable>>('tableCom');

const { personalWorkbenchTab } = storeToRefs(usePersonalWorkbench());

usePersonalWorkbenchListRefresh(tableCom);
</script>
