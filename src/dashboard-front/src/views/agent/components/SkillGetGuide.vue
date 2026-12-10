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
      <template v-if="activeTab === 'universal'">
        <template v-if="canInstall">
          <div class="guide-step is-plain">
            <p>{{ t('复制提示词，发送给智能体即可安装「{name}」。', { name: skill.title }) }}</p>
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
        <div
          v-else
          class="unavailable"
        >
          {{ t('Skill 已归档，安装提示词不可用') }}
        </div>
      </template>
      <template v-else>
        <template v-if="canInstall">
          <div
            class="guide-step"
            data-n="1"
          >
            <h4>{{ t('安装 Skill') }}</h4>
            <p>{{ t('默认装到当前线上版本') }}</p>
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
          <div
            class="guide-step"
            data-n="2"
          >
            <h4>{{ t('安装指定版本') }}</h4>
            <p>{{ t('指定版本和安装目录') }}</p>
            <div class="code-block">
              {{ cliVersionCommand }}
              <AgIcon
                name="copy"
                size="14"
                class="copy"
                @click="copy(cliVersionCommand)"
              />
            </div>
          </div>
        </template>
        <div
          v-else
          class="unavailable"
        >
          {{ t('Skill 已归档，安装命令不可用') }}
        </div>
      </template>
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
}

interface IEmits {
  'download-zip': []
}

const {
  skill,
  showTitle = true,
  flushBody = false,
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

// 下载包名为 {skill_id}-{version}.zip，解压目录名为 name
const zipFileName = computed(() => `${skill.skillId}-${skill.version}.zip`);
// 包名可能很长，按钮宽度跟随侧栏，文案超长时省略并保留 title 提示
const downloadText = computed(() => t('下载 {name}', { name: zipFileName.value }));

// 已归档（或不是使用中）时 public_download_url 为 null，提示词与下载地址都不可展示
const canInstall = computed(() => Boolean(skill.publicDownloadUrl));

// 通用安装：把免登录下载地址交给智能体，由它解压安装到 Skills 目录
const installPrompt = computed(() => t('请根据 {url} 安装 Skill「{name}」：{skillId}/', {
  url: skill.publicDownloadUrl || '',
  name: skill.title,
  skillId: skill.skillId,
}));

const cliInstallCommand = computed(() => `bk-cli apigateway install_skill --skill_id ${skill.skillId}`);
const cliVersionCommand = computed(() => (
  `bk-cli apigateway install_skill --skill_id ${skill.skillId} --version ${skill.version} --dir ~/.claude/skills`
));

watch(() => skill.skillId, () => {
  activeTab.value = 'universal';
});
</script>

<style lang="scss" scoped>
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

    // 弹窗自带左右内边距，这里只保留上下间距
    &.is-flush {
      padding-right: 0;
      padding-left: 0;
    }
  }

  .guide-step {
    position: relative;
    padding-left: 28px;
    margin-bottom: 16px;

    &::before {
      position: absolute;
      top: 0;
      left: 0;
      width: 20px;
      height: 20px;
      font-size: var(--ag-font-size-xs);
      line-height: 20px;
      color: var(--ag-color-primary);
      text-align: center;
      content: attr(data-n);
      background: var(--ag-color-primary-light);
      border-radius: var(--ag-radius-full);
    }

    h4 {
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      line-height: 22px;
      color: var(--ag-text-secondary);
    }

    p {
      font-size: var(--ag-font-size-xs);
      line-height: 20px;
      color: var(--ag-text-muted);
    }
  }

  // 通用安装没有先后依赖，不展示步骤序号

  .guide-step.is-plain {
    padding-left: 0;

    &::before {
      content: none;
    }

    .code-block {
      padding-right: 16px;
      margin-top: 16px;
    }
  }

  .install-actions {
    display: flex;
    gap: 8px;
  }

  .code-block {
    position: relative;
    padding: 12px 40px 12px 16px;
    margin-top: 4px;
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
    color: var(--ag-text-primary);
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
