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
    <div class="config-title">
      {{ t('获取 Skill') }}
    </div>
    <div class="unborder-tab">
      <div
        v-for="item of getTabs"
        :key="item.id"
        class="unborder-tab-item"
        :class="{ active: getTab === item.id }"
        @click="getTab = item.id"
      >
        {{ item.label }}
      </div>
    </div>
    <div class="config-body">
      <template v-if="getTab === 'zip'">
        <div
          class="guide-step"
          data-n="1"
        >
          <h4>{{ t('下载 Skill 包') }}</h4>
          <p>{{ t('始终是当前版本 v{version}', { version: skill.version }) }}</p>
        </div>
        <div class="pkg-tree">
          {{ skill.name }}/<br>└── SKILL.md
        </div>
        <BkButton
          class="download-btn"
          theme="primary"
          @click="emit('download-zip')"
        >
          <span
            class="truncate download-text"
            :title="downloadText"
          >
            {{ downloadText }}
          </span>
        </BkButton>
        <div
          class="guide-step"
          data-n="2"
        >
          <h4>{{ t('放入 Agent 的 Skills 目录') }}</h4>
          <p>{{ t('解压后整个目录放到 Agent 支持的 Skills 目录') }}</p>
          <div class="code-block">
            {{ unzipCommand }}
            <AgIcon
              name="copy"
              size="14"
              class="copy"
              @click="copy(unzipCommand)"
            />
          </div>
        </div>
        <div
          class="guide-step"
          data-n="3"
        >
          <h4>{{ t('准备身份和权限') }}</h4>
          <p>{{ t('为自己的蓝鲸应用申请 Skill 依赖接口的权限，Agent 按 SKILL.md 调用。') }}</p>
        </div>
      </template>
      <template v-else-if="getTab === 'npx'">
        <template v-if="canShowGetCommand">
          <div
            class="guide-step"
            data-n="1"
          >
            <h4>{{ t('安装最新版本') }}</h4>
            <p>{{ t('用免登录下载地址安装，默认装到当前 Agent 的 Skills 目录') }}</p>
            <div class="code-block">
              {{ npxInstallCommand }}
              <AgIcon
                name="copy"
                size="14"
                class="copy"
                @click="copy(npxInstallCommand)"
              />
            </div>
          </div>
          <div
            class="guide-step"
            data-n="2"
          >
            <h4>{{ t('安装到用户目录') }}</h4>
            <p>{{ t('装到用户目录并指定 Agent') }}</p>
            <div class="code-block">
              {{ npxGlobalCommand }}
              <AgIcon
                name="copy"
                size="14"
                class="copy"
                @click="copy(npxGlobalCommand)"
              />
            </div>
          </div>
          <div
            class="guide-step"
            data-n="3"
          >
            <h4>{{ t('同名 Skill 换名') }}</h4>
            <p>{{ t('已有别的网关的同名 Skill 时用 --rename 避免冲突') }}</p>
            <div class="code-block">
              {{ npxRenameCommand }}
              <AgIcon
                name="copy"
                size="14"
                class="copy"
                @click="copy(npxRenameCommand)"
              />
            </div>
          </div>
          <div
            class="guide-step"
            data-n="4"
          >
            <h4>{{ t('准备身份和权限') }}</h4>
            <p>{{ t('为自己的蓝鲸应用申请 Skill 依赖接口的权限，Agent 按 SKILL.md 调用。') }}</p>
          </div>
        </template>
        <div
          v-else
          class="unavailable"
        >
          {{ t('Skill 已归档，获取命令不可用') }}
        </div>
      </template>
      <template v-else>
        <template v-if="canShowGetCommand">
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
          <div
            class="guide-step"
            data-n="3"
          >
            <h4>{{ t('准备身份和权限') }}</h4>
            <p>{{ t('为自己的蓝鲸应用申请 Skill 依赖接口的权限，Agent 按 SKILL.md 调用。') }}</p>
          </div>
        </template>
        <div
          v-else
          class="unavailable"
        >
          {{ t('Skill 已归档，获取命令不可用') }}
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
}

interface IEmits {
  'download-zip': []
}

const { skill } = defineProps<IProps>();
const emit = defineEmits<IEmits>();

const { t } = useI18n();

type GetTab = 'zip' | 'npx' | 'cli';

const getTab = ref<GetTab>('zip');

const getTabs = computed(() => [
  {
    id: 'cli' as const,
    label: 'bk-cli',
  },
  {
    id: 'npx' as const,
    label: 'npx',
  },
  {
    id: 'zip' as const,
    label: t('下载 zip'),
  },
]);

// 下载包名为 {skill_id}-{version}.zip，解压目录名为 name
const zipFileName = computed(() => `${skill.skillId}-${skill.version}.zip`);
const unzipCommand = computed(() => `unzip ${zipFileName.value} -d ~/.agents/skills/`);
// 包名可能很长，按钮宽度跟随侧栏，文案超长时省略并保留 title 提示
const downloadText = computed(() => t('下载 {name}', { name: zipFileName.value }));

// 已归档（或不是使用中）时 public_download_url 为 null，npx、bk-cli 都不展示命令
const canShowGetCommand = computed(() => Boolean(skill.publicDownloadUrl));

const npxInstallCommand = computed(() => `npx skills add ${skill.publicDownloadUrl}`);
const npxGlobalCommand = computed(() => `npx skills add ${skill.publicDownloadUrl} -g -a claude-code`);
const npxRenameCommand = computed(() => {
  const name = skill.gateway?.name ? `${skill.gateway.name}-${skill.name}` : skill.name;
  return `npx skills add ${skill.publicDownloadUrl} --rename ${name}`;
});

const cliInstallCommand = computed(() => `bk-cli apigateway install_skill --skill_id ${skill.skillId}`);
const cliVersionCommand = computed(() => (
  `bk-cli apigateway install_skill --skill_id ${skill.skillId} --version ${skill.version} --dir ~/.claude/skills`
));

watch(() => skill.skillId, () => {
  getTab.value = 'zip';
});
</script>

<style lang="scss" scoped>
@use '@/styles/skill-detail' as *;

.config-aside {
  display: flex;
  height: 100%;
  min-width: 0;
  flex-direction: column;
  background: $color-bg-white;

  .config-title {
    padding: 16px 24px;
    font-size: 14px;
    font-weight: 700;
    line-height: 22px;
    color: $color-text-primary;
  }

  .unborder-tab {
    display: flex;
    gap: 32px;
    padding: 0 24px;
    border-bottom: 1px solid $color-border-lighter;

    &-item {
      position: relative;
      padding: 7px 0;
      font-size: 14px;
      line-height: 22px;
      color: $color-text-regular;
      cursor: pointer;

      &.active {
        color: $color-primary;

        &::after {
          position: absolute;
          right: 0;
          bottom: -1px;
          left: 0;
          height: 2px;
          background: $color-primary;
          content: '';
        }
      }
    }
  }

  .config-body {
    flex: 1;
    min-height: 0;
    padding: 16px;
    overflow: auto;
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
      font-size: 12px;
      line-height: 20px;
      color: $color-primary;
      text-align: center;
      background: $color-primary-light;
      border-radius: 50%;
      content: attr(data-n);
    }

    h4 {
      font-size: 14px;
      font-weight: 700;
      line-height: 22px;
      color: $color-text-regular;
    }

    p {
      margin-top: 4px;
      font-size: 12px;
      line-height: 20px;
      color: $color-text-placeholder;
    }
  }

  .code-block {
    position: relative;
    padding: 12px 40px 12px 16px;
    margin-top: 4px;
    font-family: $font-mono;
    font-size: 12px;
    line-height: 20px;
    color: $color-text-primary;
    word-break: break-all;
    white-space: pre-wrap;
    background: $color-bg-block;
    border: 1px solid $color-border-lighter;
    border-radius: 2px;

    .copy {
      position: absolute;
      top: 8px;
      right: 8px;
      display: grid;
      place-items: center;
      width: 24px;
      height: 24px;
      color: $color-primary;
      cursor: pointer;
      background: none;
      border: 0;
      border-radius: 2px;
    }
  }

  .pkg-tree {
    padding: 12px 14px;
    font-family: $font-mono;
    font-size: 12px;
    line-height: 22px;
    color: $color-text-regular;
    background: $color-bg-block;
    border-radius: 2px;
  }

  .download-btn {
    width: 100%;
    max-width: 100%;
    margin: 12px 0 16px;

    :deep(.bk-button-text) {
      min-width: 0;
    }

    .download-text {
      min-width: 0;
      line-height: 32px;
    }
  }

  .unavailable {
    padding: 24px 0;
    font-size: 12px;
    color: $color-text-placeholder;
    text-align: center;
  }
}

</style>
