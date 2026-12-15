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
  <BkLoading :loading="loading">
    <div class="min-h-full">
      <Teleport
        v-if="headerActionsRef"
        :to="headerActionsRef"
      >
        <div class="flex gap-8px items-center">
          <BkButton
            v-if="isPublished"
            size="small"
            :disabled="!skill"
            @click="handleUpdate"
          >
            {{ t('更新') }}
          </BkButton>
          <BkButton
            v-else
            size="small"
            :disabled="!skill"
            @click="handleRestore"
          >
            {{ t('恢复') }}
          </BkButton>
          <BkButton
            size="small"
            :disabled="!skill"
            @click="handleDownload"
          >
            {{ t('下载') }}
          </BkButton>
          <BkButton
            v-if="isPublished"
            size="small"
            @click="handleArchive"
          >
            {{ t('归档') }}
          </BkButton>
        </div>
      </Teleport>
      <MarketDetail
        :skill="detailData"
        :versions="versions"
        :versions-loading="versionsLoading"
        :can-rollback="isPublished"
        :show-kind="false"
        :initial-tab="initialTab"
        :selected-version="selectedVersion"
        :files-loading="filesLoading"
        @rollback="handleRollback"
        @version-change="handleVersionChange"
        @back-to-current="handleBackToCurrent"
        @download-version="handleDownloadVersion"
        @download-zip="handleDownloadVersion"
      />
      <UploadSlider
        ref="uploadRef"
        :gateway-id="gatewayId"
        @done="fetchSkillDetail"
      />
    </div>
  </BkLoading>
</template>

<script setup lang="ts">
import { Message } from 'bkui-vue';
import { popInfoBox } from '@/utils/pop-info-box';
import { useGateway } from '@/stores/useGateway';
import { locale } from '@/locales';
import type { IGatewaySkillDetail, ISkillFile, ISkillVersion } from '@/services/types/skill';
import {
  downloadSkill,
  getSkillDetail,
  getSkillFiles,
  getSkillVersions,
  setCurrentVersion,
  setSkillStatus,
} from '@/services/source/gateway/skill';
import { getRequestErrorMessage } from '@/utils/error';
import { type IMarketSkillView, getSkillDisplayName, skillView } from '@/types/skill';
import UploadSlider from '@/views/mcp-server/skill/components/UploadSlider.vue';
import { headerActionsRef } from '@/layout/components/content-header/keys';
import MarketDetail from '@/views/agent/components/MarketDetail.vue';

const { t } = useI18n();
const route = useRoute();
const gatewayStore = useGateway();

const gatewayId = computed(() => gatewayStore.apigwId);
// 路由参数是完整的 skill_id（g_{网关名}_{name}）
const skillId = computed(() => String(route.params.skillId || ''));
const initialTab = computed(() => (route.query.tab === 'versions' ? 'versions' : 'files'));

const loading = ref(false);
const versionsLoading = ref(false);
const skill = ref<IGatewaySkillDetail>();
const versions = ref<ISkillVersion[]>([]);
const files = ref<ISkillFile[]>([]);
const selectedVersion = ref('');
const filesLoading = ref(false);

const uploadRef = useTemplateRef<InstanceType<typeof UploadSlider>>('uploadRef');

const isPublished = computed(() => skill.value?.status !== 'archived');

const detailData = computed<IMarketSkillView | undefined>(() => (
  skill.value
    ? {
      ...skillView(skill.value, locale.value),
      files: files.value,
    }
    : undefined
));

// 文件取数序号：连续切换版本时，迟到的旧响应（成功或失败）都不允许回写当前内容
let filesRequestSeq = 0;

const loadFiles = async () => {
  if (!skillId.value) {
    return;
  }
  const requestId = ++filesRequestSeq;
  // 先清空旧版本文件并进入加载态，避免把上一个版本的内容当成当前版本展示
  files.value = [];
  filesLoading.value = true;
  try {
    const result = await getSkillFiles(gatewayId.value, skillId.value, selectedVersion.value || undefined);
    if (requestId !== filesRequestSeq) return;
    files.value = result.files || [];
  }
  catch {
    if (requestId !== filesRequestSeq) return;
    files.value = [];
  }
  finally {
    // 仅最新请求可以结束加载态，迟到的旧响应不得取消新请求的 loading
    if (requestId === filesRequestSeq) {
      filesLoading.value = false;
    }
  }
};

const fetchSkillDetail = async () => {
  if (!skillId.value) {
    return;
  }
  loading.value = true;
  versionsLoading.value = true;
  try {
    const [detailResult, versionResult] = await Promise.allSettled([
      getSkillDetail(gatewayId.value, skillId.value),
      getSkillVersions(gatewayId.value, skillId.value),
    ]);
    skill.value = detailResult.status === 'fulfilled' ? detailResult.value : undefined;
    versions.value = versionResult.status === 'fulfilled' ? (versionResult.value ?? []) : [];
    selectedVersion.value = '';
    // 详情失败（403 无权限 / 404 不存在）时不再请求文件内容，避免二次报错并给出明确提示
    if (detailResult.status === 'rejected') {
      files.value = [];
      const reason = detailResult.reason as {
        error?: { message?: string }
        message?: string
      };
      const message = reason?.error?.message || reason?.message;
      if (message) {
        Message({
          theme: 'error',
          message,
        });
      }
      return;
    }
    await loadFiles();
  }
  finally {
    loading.value = false;
    versionsLoading.value = false;
  }
};

const handleVersionChange = async (version: string) => {
  selectedVersion.value = version;
  await loadFiles();
};

// 回到线上版本：清空版本筛选后重新拉取，避免继续展示历史版本内容
const handleBackToCurrent = async () => {
  if (!selectedVersion.value) {
    return;
  }
  selectedVersion.value = '';
  await loadFiles();
};

const handleRollback = (target: ISkillVersion) => {
  if (!skill.value) {
    return;
  }
  const current = skill.value.current_version?.version || '';
  popInfoBox({
    isShow: true,
    type: 'warning',
    class: 'skill-version-rollback-infobox',
    title: t('确定将线上版本从 v{from} 切换到 v{to}？', {
      from: current,
      to: target.version,
    }),
    subTitle: t('切换后，Agent 获取到的是 v{to} 的内容。其他版本仍保留在版本历史中，可以随时再切换', { to: target.version }),
    confirmText: t('确定'),
    confirmButtonTheme: 'primary',
    cancelText: t('取消'),
    onConfirm: async () => {
      await setCurrentVersion(gatewayId.value, skillId.value, { version: target.version });
      Message({
        theme: 'success',
        message: t('线上版本已切换到 v{version}', { version: target.version }),
      });
      await fetchSkillDetail();
    },
  });
};

const handleDownloadVersion = async (version?: string) => {
  try {
    // 下载不会改变详情与版本列表数据，无需重新拉取，避免整页 loading 遮罩闪烁
    await downloadSkill(gatewayId.value, skillId.value, version);
  }
  catch (error) {
    Message({
      theme: 'error',
      message: await getRequestErrorMessage(error, t('系统错误')),
    });
  }
};

const handleUpdate = () => {
  if (!skill.value) {
    return;
  }
  uploadRef.value?.show(skill.value);
};

const handleDownload = async () => {
  if (!skill.value) {
    return;
  }
  await handleDownloadVersion();
};

const handleArchive = () => {
  if (!skill.value) {
    return;
  }
  const name = getSkillDisplayName(skill.value, locale.value) || skill.value.name;
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确定归档【{name}】？', { name }),
    subTitle: t('归档后，Agent 在 Skill 市场里找不到这个 Skill，记录保留在列表里，需要时可以恢复或删除。'),
    confirmText: t('归档'),
    confirmButtonTheme: 'danger',
    cancelText: t('取消'),
    onConfirm: async () => {
      await setSkillStatus(gatewayId.value, skillId.value, { status: 'archived' });
      Message({
        theme: 'success',
        message: t('归档成功'),
      });
      await fetchSkillDetail();
    },
  });
};

const handleRestore = () => {
  if (!skill.value) {
    return;
  }
  const name = getSkillDisplayName(skill.value, locale.value) || skill.value.name;
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确定恢复【{name}】？', { name }),
    subTitle: t('恢复后 Skill 重新出现在 Skill 市场，Agent 可以再次获取。'),
    confirmText: t('恢复'),
    confirmButtonTheme: 'primary',
    cancelText: t('取消'),
    onConfirm: async () => {
      await setSkillStatus(gatewayId.value, skillId.value, { status: 'published' });
      Message({
        theme: 'success',
        message: t('恢复成功'),
      });
      await fetchSkillDetail();
    },
  });
};

watch([gatewayId, skillId], fetchSkillDetail, { immediate: true });
</script>
