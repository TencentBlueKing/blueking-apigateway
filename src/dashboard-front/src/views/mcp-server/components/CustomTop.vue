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
    class="resource-top-bar"
    :style="stage.getNotUpdatedStages?.length ? 'top: 42px' : 'top: -1px'"
  >
    <div class="top-title-wrapper">
      <div class="title w-90%">
        <AgIcon
          size="32"
          class="icon"
          name="return-small"
          @click="handleBack"
        />
        <div class="flex items-center w-full">
          <BkOverflowTitle
            type="tips"
            class="truncate color-#313238 text-16px max-w-1/2"
          >
            {{ server?.title }}
          </BkOverflowTitle>
          <BkOverflowTitle
            type="tips"
            class="truncate color-#979ba5 text-14px ml-8px"
          >
            ({{ server?.name }})
          </BkOverflowTitle>
        </div>
      </div>
      <div
        class="history"
        @click="() => handleClick(server?.id)"
      >
        <span>{{ t('权限审批') }}</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useGateway } from '@/stores/useGateway';
import { useStage } from '@/stores/useStage';
import { getServer } from '@/services/source/gateway/mcp-server/server';

type MCPServerType = Awaited<ReturnType<typeof getServer>>;

interface IProps { server: MCPServerType }

const { server } = defineProps<IProps>();

const { t } = useI18n();
const router = useRouter();
const gatewayStore = useGateway();
const stage = useStage();

const handleClick = (id: number) => {
  router.push({
    name: 'MCPServerPermission',
    params: { id: gatewayStore.currentGateway!.id! },
    query: { serverId: id },
  });
};

const handleBack = () => {
  router.push({
    name: 'MCPServer',
    params: { id: gatewayStore.currentGateway!.id! },
  });
};

</script>

<style lang="scss" scoped>
.resource-top-bar {
  position: absolute;
  z-index: 2;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  height: 52px;
  padding: 0 24px;
  background: var(--ag-bg-surface);

  .top-title-wrapper {
    display: flex;
    align-items: center;
    justify-content: space-between;
    width: 100%;

    .title {
      display: flex;
      align-items: center;
      font-size: var(--ag-font-size-md);
      color: var(--ag-text-primary);

      .icon {
        font-size: 32px;
        color: var(--ag-color-primary);
        cursor: pointer;
      }
    }

    .history {
      color: var(--ag-color-primary);
      cursor: pointer;

      span {
        font-size: var(--ag-font-size-base);
      }
    }
  }
}
</style>
