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
  <aside class="config-aside">
    <div
      v-if="showTitle"
      class="config-title"
    >
      {{ t('安装 Skill') }}
    </div>
    <div class="borderless-tabs">
      <div
        v-for="item of installTabs"
        :key="item.id"
        class="borderless-tabs-item"
        :class="{ active: activeTab === item.id }"
        @click="activeTab = item.id"
      >
        {{ item.label }}
      </div>
    </div>
    <div
      class="px-16px pt-16px config-body"
      :class="{ 'is-flush': flushBody }"
    >
      <BkAlert
        v-if="viewingVersion"
        :title="t('正在查看历史版本 v{version}', { version: viewingVersion })"
        theme="warning"
        class="guide-version-notice"
      >
        {{ t('安装提示词与安装命令仍指向线上版本 v{version}，下载 ZIP 包下载的是当前查看的版本。', { version: skill.version }) }}
      </BkAlert>
      <template v-if="canInstall">
        <template v-if="activeTab === 'universal'">
          <div class="guide-step">
            <p>
              {{ t('将提示词发送给智能体安装该 Skill') }}
            </p>
            <div class="code-block">
              {{ installPrompt }}
            </div>
          </div>
          <div class="install-actions">
            <BkButton
              theme="primary"
              class="flex-1 min-w-0"
              @click="copy(installPrompt)"
            >
              <AgIcon
                name="copy"
                size="14"
                class="mr-4px"
              />
              {{ t('复制提示词') }}
            </BkButton>
            <BkButton
              class="flex-1 min-w-0"
              :title="downloadText"
              @click="emit('download-zip')"
            >
              <AgIcon
                name="download"
                size="14"
                class="mr-4px"
              />
              {{ t('下载 ZIP 包') }}
            </BkButton>
          </div>
        </template>
        <!-- bk-cli 只保留一条命令：默认安装到线上版本，版本与目录都由 CLI 决定 -->
        <div
          v-else
          class="guide-step"
        >
          <p>{{ t('执行以下命令，安装当前线上版本（v{version}）', { version: skill.version }) }}</p>
          <div class="code-block">
            {{ cliInstallCommand }}
            <AgIcon
              name="copy"
              size="14"
              class="copy"
              @click="copy(cliInstallCommand)"
            />
          </div>
        </div>
      </template>
      <div
        v-else
        class="unavailable"
      >
        {{ unavailableText }}
      </div>
    </div>
  </aside>
</template>

<script lang="ts" setup>
import { copy } from '@/utils/copy';
import type { IMarketSkillView } from '@/types/skill';

interface IProps {
  skill: IMarketSkillView
  // 弹窗内已由弹窗标题展示「安装 {name}」，不再重复渲染栏目标题
  showTitle?: boolean
  // 弹窗内左右内边距由弹窗容器控制，避免与本组件内边距叠加成双重留白
  flushBody?: boolean
  // 详情页正在查看的历史版本号，为空表示查看线上版本
  viewingVersion?: string
}

interface IEmits {
  'download-zip': []
}

const {
  skill,
  showTitle = true,
  flushBody = false,
  viewingVersion = '',
} = defineProps<IProps>();
const emit = defineEmits<IEmits>();

const { t } = useI18n();

type InstallTab = 'universal' | 'cli';

const activeTab = ref<InstallTab>('universal');

const installTabs = computed(() => [
  {
    id: 'universal' as const,
    label: t('通用安装'),
  },
  {
    id: 'cli' as const,
    label: 'bk-cli',
  },
]);

// 下载包名为 {skill_id}-{version}.zip，解压目录名为 name；
// 查看历史版本时下载的也是该版本，包名与内容保持一致
const zipFileName = computed(() => `${skill.skillId}-${viewingVersion || skill.version}.zip`);
// 包名可能很长，按钮宽度跟随侧栏，文案超长时省略并保留 title 提示
const downloadText = computed(() => t('下载 {name}', { name: zipFileName.value }));

// 已归档（或不是使用中）时 public_download_url 为 null，提示词与下载命令都不可展示
const canInstall = computed(() => Boolean(skill.publicDownloadUrl));
const unavailableText = computed(() => (activeTab.value === 'universal'
  ? t('Skill 已归档，安装提示词不可用')
  : t('Skill 已归档，安装命令不可用')));

// 通用安装：把免登录下载地址交给智能体，由它解压安装到 Skills 目录
const installPrompt = computed(() => t('请根据 {url} 安装 Skill「{name}」：{skillId}', {
  url: skill.publicDownloadUrl || '',
  name: skill.title,
  skillId: skill.skillId,
}));

const cliInstallCommand = computed(() => `bk-cli skills install skillhub:${skill.skillId}`);

watch(() => skill.skillId, () => {
  activeTab.value = 'universal';
});
</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

.config-aside {
  display: flex;
  flex-direction: column;
  min-width: 0;
  height: 100%;
  background: var(--ag-bg-surface);

  .config-title {
    padding: 16px 24px 9px;
    font-size: var(--ag-font-size-md);
    font-weight: 700;
    line-height: 22px;
    color: var(--ag-text-primary);
  }

  .borderless-tabs {
    display: flex;
    gap: 32px;
    padding: 0 24px;
    border-bottom: 1px solid var(--ag-border-color-light);

    &-item {
      position: relative;
      padding: 7px 0;
      font-size: var(--ag-font-size-base);
      line-height: 22px;
      color: var(--ag-text-secondary);
      cursor: pointer;

      &.active {
        color: var(--ag-color-primary);

        &::after {
          position: absolute;
          right: 0;
          bottom: -1px;
          left: 0;
          height: 2px;
          content: '';
          background: var(--ag-color-primary);
        }
      }
    }
  }

  .config-body {
    flex: 1;
    min-height: 0;
    overflow: auto;

    @include custom-scrollbar;

    // 弹窗自带左右内边距，这里只保留上下间距
    &.is-flush {
      padding-right: 0;
      padding-left: 0;
    }
  }

  // 查看历史版本时说明安装动作的版本口径，避免误以为提示词会安装历史版本
  .guide-version-notice {
    margin-bottom: 16px;
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
  }

  // 通用安装与 bk-cli 都只有一段说明 + 一段命令，不再有步骤序号
  .guide-step {
    margin-bottom: 16px;

    p {
      font-size: var(--ag-font-size-base);
      line-height: 22px;
      color: var(--ag-text-secondary);
    }
  }

  .install-actions {
    display: flex;
    gap: 8px;
  }

  .code-block {
    position: relative;
    padding: 12px 40px 12px 16px;
    margin-top: 12px;
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
    color: var(--ag-text-muted);
    word-break: break-all;
    white-space: pre-wrap;
    background: var(--ag-bg-page);
    border-radius: var(--ag-radius-sm);

    .copy {
      position: absolute;
      top: 8px;
      right: 8px;
      display: grid;
      place-items: center;
      width: 24px;
      height: 24px;
      color: var(--ag-color-primary);
      cursor: pointer;
      background: none;
      border: 0;
      border-radius: var(--ag-radius-sm);
    }
  }

  .unavailable {
    padding: 24px 0;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-muted);
    text-align: center;
  }
}

</style>
