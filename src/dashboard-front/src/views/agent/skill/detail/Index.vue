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
    <MarketDetail
      :skill="detailData"
      :versions="versions"
      :versions-loading="versionsLoading"
      :initial-tab="initialTab"
      :selected-version="selectedVersion"
      :files-loading="filesLoading"
      @version-change="handleVersionChange"
      @back-to-current="handleBackToCurrent"
      @download-version="handleDownloadVersion"
      @download-zip="handleDownloadVersion"
    />
  </BkLoading>
</template>

<script setup lang="ts">
import { Message } from 'bkui-vue';
import type { IMarketSkillDetail, ISkillFile, ISkillVersion } from '@/services/types/skill';
import { downloadSkill, getSkillDetail, getSkillFiles, getSkillVersions } from '@/services/source/skill';
import { locale } from '@/locales';
import { getRequestErrorMessage } from '@/utils/error';
import { type IMarketSkillView, skillView } from '@/types/skill';
import MarketDetail from '@/views/agent/components/MarketDetail.vue';

const route = useRoute();
const router = useRouter();

const { t } = useI18n();

const skillId = computed(() => String(route.params.skillId || ''));
const initialTab = computed(() => (route.query.tab === 'versions' ? 'versions' : 'files'));

const loading = ref(false);
const versionsLoading = ref(false);
const skill = ref<IMarketSkillDetail>();
const versions = ref<ISkillVersion[]>([]);
const files = ref<ISkillFile[]>([]);
const selectedVersion = ref('');
const filesLoading = ref(false);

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
    const result = await getSkillFiles(skillId.value, selectedVersion.value || undefined);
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

const fetchDetail = async () => {
  if (!skillId.value) {
    return;
  }
  loading.value = true;
  versionsLoading.value = true;
  try {
    const [detailResult, versionResult] = await Promise.allSettled([
      getSkillDetail(skillId.value),
      getSkillVersions(skillId.value),
    ]);
    if (detailResult.status === 'rejected') {
      const reason = detailResult.reason as {
        error?: {
          code?: number | string
          message?: string
        }
        code?: number | string
        message?: string
      };
      // 已归档、所属网关停用、其他租户或不存在都按 404 / NOT_FOUND 处理
      if (['404', 'NOT_FOUND'].includes(String(reason?.error?.code ?? reason?.code))) {
        await router.replace({ name: 'NotFound' });
        return;
      }
      // 其他租户网关的 Skill 返回 403，给出后端提示而不是空白页
      const message = reason?.error?.message || reason?.message;
      if (message) {
        Message({
          theme: 'error',
          message,
        });
      }
    }
    skill.value = detailResult.status === 'fulfilled' ? detailResult.value : undefined;
    versions.value = versionResult.status === 'fulfilled' ? (versionResult.value ?? []) : [];
    selectedVersion.value = '';
    if (!skill.value) {
      files.value = [];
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

// 历史版本下载同样走免登录下载接口，成功后端自行完成下载
const handleDownloadVersion = async (version?: string) => {
  try {
    await downloadSkill(skillId.value, version);
  }
  catch (error) {
    Message({
      theme: 'error',
      message: await getRequestErrorMessage(error, t('系统错误')),
    });
  }
};

watch(skillId, fetchDetail, { immediate: true });
</script>
