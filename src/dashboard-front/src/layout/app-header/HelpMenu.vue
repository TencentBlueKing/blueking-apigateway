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
  <BkPopover
    placement="bottom"
    theme="light"
    :arrow="false"
    :padding="0"
    :always="false"
    :disabled="disabled"
    disable-outside-click
  >
    <div
      class="info-icon"
      :class="{ 'is-disabled': disabled }"
      :aria-disabled="disabled || undefined"
    >
      <AgIcon
        name="help-document-fill"
        size="18"
      />
    </div>
    <template #content>
      <BkLink
        class="info-item"
        :href="envStore.env.DOC_LINKS.GUIDE"
        target="_blank"
        @click.prevent="openExternalLink(envStore.env.DOC_LINKS.GUIDE)"
      >
        {{ t('产品文档') }}
      </BkLink>
      <span
        text
        class="info-item"
        @click="showVersionLog()"
      >
        {{ t('版本日志') }}
      </span>
      <BkLink
        v-if="envStore.env.HELPER.href && envStore.env.HELPER.name"
        class="info-item"
        :href="envStore.env.HELPER.href"
        target="_blank"
        @click.prevent="openExternalLink(envStore.env.HELPER.href)"
      >
        {{ envStore.env.HELPER.name || 'Helper' }}
      </BkLink>
      <BkLink
        class="info-item"
        href="https://bk.tencent.com/s-mart/community/"
        target="_blank"
        @click.prevent="openExternalLink('https://bk.tencent.com/s-mart/community/')"
      >
        {{ t('问题反馈') }}
      </BkLink>
      <BkLink
        class="info-item"
        href="https://github.com/TencentBlueKing/blueking-apigateway"
        target="_blank"
        @click.prevent="openExternalLink('https://github.com/TencentBlueKing/blueking-apigateway')"
      >
        {{ t('开源社区') }}
      </BkLink>
    </template>
    <component
      :is="ReleaseNote"
      v-if="ReleaseNote"
      v-model:show="showSyncReleaseNote"
      :list="syncReleaseList"
    />
  </BkPopover>
</template>

<script setup lang="ts">
import type { Component } from 'vue';
import semverCompare from 'semver/functions/compare';

import { Message } from 'bkui-vue';
import { getVersionLog } from '@/services/source/platform/version-log';
import type { IExtractApiReturn } from '@/services/types/utils';
import { useEnv } from '@/stores/useEnv';
import { openExternalLink } from '@/utils/safe-open';

type VersionLogItem = IExtractApiReturn<typeof getVersionLog>[number];

interface IReleaseNoteItem extends VersionLogItem {
  title: string
  detail: string
}

interface IProps {
  disabled?: boolean
}

const { disabled = false } = defineProps<IProps>();

const { t } = useI18n();
const envStore = useEnv();

// 版本日志组件约 26 KB（gzip），首次打开时再加载，不放进首屏
const ReleaseNote = shallowRef<Component | null>(null);
const showSyncReleaseNote = ref(false);
const syncReleaseList = ref<IReleaseNoteItem[]>([]);
let hasRequestedVersionLog = false;
let isUnmounted = false;

// Vite 可能跳过加载失败的样式请求。保留本页的加载结果，刷新后再尝试。
let releaseNoteLoad: Promise<boolean> | undefined;

const loadReleaseNote = async () => {
  try {
    const [module] = await Promise.all([
      import('@blueking/release-note'),
      import('@blueking/release-note/vue3/vue3.css'),
    ]);
    ReleaseNote.value = module.default;
    // 先以关闭状态挂载，让组件监听到 show 从 false 变为 true。
    await nextTick();
    return true;
  }
  catch (error) {
    console.error('版本日志组件加载失败', error);
    return false;
  }
};

const showVersionLog = async (notifyOnFailure = true) => {
  if (disabled) {
    return false;
  }
  releaseNoteLoad ??= loadReleaseNote();
  if (!await releaseNoteLoad) {
    if (notifyOnFailure) {
      Message({
        theme: 'error',
        message: t('静态文件加载失败，请刷新页面重试'),
      });
    }
    return false;
  }
  showSyncReleaseNote.value = true;
  return true;
};

const fetchVersionLog = async () => {
  try {
    const list = await getVersionLog();
    if (isUnmounted || !list?.length) {
      return;
    }
    syncReleaseList.value = list.map(item => ({
      title: item.version,
      detail: item.content,
      ...item,
    }));

    const latestVersion = list[0].version;
    const localLatestVersion = localStorage.getItem('latest-version');
    const hasNewVersion = !localLatestVersion
      || semverCompare(localLatestVersion.replace(/^V/, ''), latestVersion.replace(/^V/, '')) === -1;
    if (hasNewVersion && await showVersionLog(false)) {
      await nextTick();
      localStorage.setItem('latest-version', latestVersion);
    }
  }
  catch (error) {
    console.error('获取版本日志失败：', error);
  }
};

// 初始化未就绪（禁用态）期间不拉取版本日志，避免额外报错或自动弹窗遮挡初始化错误页
watch(
  () => disabled,
  (isDisabled) => {
    if (!isDisabled && !hasRequestedVersionLog) {
      hasRequestedVersionLog = true;
      void fetchVersionLog();
    }
  },
  { immediate: true },
);

onBeforeUnmount(() => {
  isUnmounted = true;
});

</script>

<style lang="scss" scoped>
.info-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  cursor: pointer;
  border-radius: var(--ag-radius-full);
}

.info-icon:hover {
  color: var(--ag-text-inverse);
  background-color: #303d55;
}

.info-icon.is-disabled {
  cursor: not-allowed;
  opacity: 45%;

  &:hover {
    color: inherit;
    background-color: transparent;
  }
}

.info-item {
  display: block;
  padding: 8px 15px;
  margin-top: 5px;
  font-size: var(--ag-font-size-xs);
  color: var(--ag-text-regular);
  cursor: pointer;
  user-select: none;

  &:hover {
    color: var(--ag-text-muted);
  }
}

.info-item:hover {
  background: #f3f6f9;
}

.info-item:nth-of-type(1) {
  margin-top: 0;
}
</style>
