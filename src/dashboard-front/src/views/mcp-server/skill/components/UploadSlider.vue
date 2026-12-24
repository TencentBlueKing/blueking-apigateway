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
  <AgSideslider
    v-model="isShow"
    :width="960"
    render-directive="if"
    :init-data="initData"
    @compare="handleCompare"
    @closed="handleClosed"
  >
    <template #header>
      <div class="skill-drawer-header">
        <span class="skill-drawer-header-title">
          {{ isEditing ? t('更新 Skill') : t('上传 Skill') }}
        </span>
        <template v-if="isEditing">
          <Divider
            direction="vertical"
            type="solid"
            class="m0! shrink-0"
          />
          <span
            v-bk-tooltips="{
              content: editingSkillName,
              placement: 'top',
              disabled: !isNameOverflow,
              extCls: 'max-w-480px',
            }"
            class="truncate skill-drawer-header-name"
            @mouseenter="handleNameMouseenter"
            @mouseleave="handleNameMouseleave"
          >
            {{ editingSkillName }}
          </span>
          <BkTag class="skill-drawer-header-version">
            {{ t('线上版本') }}：v{{ currentVersion || '--' }}
          </BkTag>
        </template>
      </div>
    </template>

    <template #default>
      <div class="px-24px pt-24px pb-10px">
        <div class="skill-field-label">
          {{ t('Skill 文件') }}
          <span
            v-if="!isEditing"
            class="skill-field-label-required"
          >*</span>
        </div>
        <BkUpload
          :key="uploadKey"
          class="skill-upload"
          theme="draggable"
          accept=".zip"
          :multiple="false"
          :size="UPLOAD_MAX_SIZE_MB"
          :before-upload="handleBeforeUpload"
          :custom-request="handleFileUpload"
          @error="handleUploadError"
        >
          <template #default>
            <div class="skill-upload-dropzone">
              <AgIcon
                name="upload-cloud"
                size="40"
              />
              <div class="skill-upload-dropzone-text">
                {{ t('将文件拖拽到此处或') }}
                <span class="skill-upload-dropzone-link">{{ t('点击上传') }}</span>
              </div>
            </div>
          </template>
        </BkUpload>
        <div class="skill-form-help">
          {{ t('仅支持 2M 以内的 .zip 文件，Skill 信息将从压缩包内自动解析。') }}
          <BkLink
            :href="skillGuideUrl"
            target="_blank"
            theme="primary"
            class="text-12px"
            @click.prevent="openExternalLink(skillGuideUrl)"
          >
            <AgIcon
              name="jump"
              size="16"
              color="#3a84ff"
              class="ml-8px mr-3px"
            />
            {{ t('查看 Skill 生成指引') }}
          </BkLink>
        </div>

        <div
          v-if="fileName"
          class="skill-file-card"
          @mouseenter="isCardHovered = true"
          @mouseleave="isCardHovered = false"
        >
          <ArchiveFill class="color-#3a84ff text-32px shrink-0" />
          <div class="skill-file-card-main">
            <span
              class="truncate skill-file-card-name"
              :title="fileName"
            >
              {{ fileName }}
            </span>
            <span class="skill-file-card-size">{{ formatFileSize(fileSize) }}</span>
          </div>
          <Del
            v-if="isCardHovered"
            class="skill-file-card-delete"
            @click="handleRemoveFile"
          />
          <div
            v-else
            class="skill-file-card-status"
          >
            <template v-if="statusTags.length">
              <BkTag
                v-for="tag of statusTags"
                :key="tag.theme"
                :theme="tag.theme"
              >
                {{ tag.text }}
              </BkTag>
            </template>
            <span
              v-else
              class="skill-file-card-state"
              :class="{
                'is-loading': fileStatus.state === 'loading',
                'is-error': fileStatus.state === 'error',
              }"
            >
              {{ fileStatus.text }}
            </span>
          </div>
        </div>

        <BkAlert
          v-if="hasPrecheckFailure && !parseErrorDismissed"
          class="skill-notice-alert"
          theme="danger"
          closable
          @close="parseErrorDismissed = true"
        >
          <div class="skill-notice-alert-title">
            {{ precheckFailureTitle }}
          </div>
          <div class="skill-notice-alert-hint">
            {{ t('失败原因：') }}
          </div>
          <ul class="skill-notice-alert-list">
            <li
              v-for="(reason, index) of precheckFailureReasons"
              :key="index"
            >
              {{ reason }}
            </li>
          </ul>
        </BkAlert>

        <BkAlert
          v-if="submitIssues.length"
          class="skill-notice-alert"
          theme="danger"
        >
          <div class="skill-notice-alert-title">
            {{ t('上传失败') }}
          </div>
          <ul class="skill-notice-alert-list">
            <li
              v-for="(issue, index) in submitIssues"
              :key="index"
            >
              {{ formatIssue(issue) }}
            </li>
          </ul>
        </BkAlert>

        <BkAlert
          v-if="warningIssues.length && !warningDismissed"
          class="skill-notice-alert"
          theme="warning"
          closable
          @close="warningDismissed = true"
        >
          <div class="skill-notice-alert-title">
            {{ t('{count} 项注意事项', { count: warningCount }) }}
          </div>
          <ul class="skill-notice-alert-list">
            <li
              v-for="(issue, index) in warningIssues"
              :key="index"
            >
              {{ formatIssue(issue) }}
            </li>
          </ul>
        </BkAlert>

        <template v-if="showParsedInfo">
          <div class="skill-section-title">
            <span>{{ t('解析信息') }}</span>
            <I18nT
              v-if="isEditing && changeCount"
              keypath="{count} 项信息变更"
              tag="span"
              scope="global"
              class="skill-change-count"
            >
              <template #count>
                <span class="skill-change-count-num">{{ changeCount }}</span>
              </template>
            </I18nT>
          </div>
          <table
            class="skill-info-table"
            :class="{ 'is-compare': isEditing }"
          >
            <thead v-if="isEditing">
              <tr>
                <th>{{ t('分类') }}</th>
                <th>{{ t('变更前') }}</th>
                <th>{{ t('变更后') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in infoRows"
                :key="row.key"
              >
                <td class="skill-info-label">
                  {{ row.label }}
                </td>
                <td
                  v-for="(cell, index) in row.cells"
                  :key="index"
                  class="skill-info-cell"
                  :class="{
                    'is-after': isEditing && index === 1 && row.key !== 'id',
                    'is-muted': isMutedCell(index, cell),
                  }"
                >
                  <span
                    v-if="cell.tags.length"
                    class="skill-tag-list"
                  >
                    <BkTag
                      v-for="tag in cell.tags"
                      :key="tag"
                    >
                      {{ tag }}
                    </BkTag>
                  </span>
                  <span
                    v-else
                    v-bk-tooltips="{
                      content: cell.text || '--',
                      placement: 'top-start',
                      disabled: row.key !== 'description' || !descriptionOverflow[index],
                      extCls: 'max-w-[560px] break-all'
                    }"
                    class="skill-info-text"
                    :class="{ 'is-description': row.key === 'description' }"
                    @mouseenter="handleDescriptionMouseEnter($event, row.key, index)"
                    @mouseleave="handleDescriptionMouseLeave(row.key, index)"
                  >
                    {{ cell.text || '--' }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </template>
      </div>
    </template>

    <template #footer>
      <div class="skill-drawer-footer">
        <BkButton
          v-bk-tooltips="{ content: submitDisabledReason, disabled: canSubmit }"
          theme="primary"
          :loading="submitting"
          :disabled="!canSubmit"
          @click="handleConfirm"
        >
          {{ isEditing ? t('更新') : t('上传') }}
        </BkButton>
        <BkButton @click="isShow = false">
          {{ t('取消') }}
        </BkButton>
      </div>
    </template>
  </AgSideslider>
</template>

<script setup lang="ts">
import { I18nT } from 'vue-i18n';
import { Upload as BkUpload, Divider, Message } from 'bkui-vue';
import { ArchiveFill, Del } from 'bkui-vue/lib/icon';
import type { UploadRequestOptions } from 'bkui-vue/lib/upload/upload.type';
import type {
  ISkillCheckOutput,
  ISkillValidationMessage,
  ISkillVersionPayload,
} from '@/services/types/gateway/skill';
import type {
  IErrorBody,
  IGatewaySkillDetail,
  IGatewaySkillListItem,
  ISkillVersion as ISkillVersionItem,
} from '@/services/types/skill';
import {
  checkSkill,
  publishSkillVersion,
  uploadSkill,
} from '@/services/source/gateway/skill';
import { popInfoBox } from '@/utils/pop-info-box';
import { openExternalLink } from '@/utils/safe-open';
import {
  type IDrawerSnapshot,
  type ISkillInfoCell,
  type ISkillInfoOriginal,
  type ISkillInfoRow,
  type IStatusTag,
  buildSkillInfoRows,
  formatSkillIssue as formatIssue,
} from '@/utils/skill';
import { useGateway } from '@/stores/useGateway';
import AgSideslider from '@/components/base/ag-sideslider/Index.vue';

interface IProps {
  gatewayId: number
}

interface IEmits {
  // 新建、发布新版本成功时带上 skill_id，调用方据此跳转详情
  done: [skillId?: string]
}

const { gatewayId } = defineProps<IProps>();
const emit = defineEmits<IEmits>();

const gatewayStore = useGateway();
const router = useRouter();
const { t } = useI18n();

const UPLOAD_MAX_SIZE_MB = 2;
const BUILTIN_SKILL_GUIDE_ID = 'p_bk-apigateway-skill-creator';
// 指引指向当前站点的内置 Skill 详情；相对 href 由 openExternalLink 按当前域名解析
const skillGuideUrl = computed(() => router.resolve({
  name: 'SkillMarketDetails',
  params: { skillId: BUILTIN_SKILL_GUIDE_ID },
}).href);

const isShow = ref(false);
const isEditing = ref(false);
const editingSkillId = ref('');
const editingSkillName = ref('');
const isNameOverflow = ref(false);
const isCardHovered = ref(false);
const currentVersion = ref('');
const submitting = ref(false);
const checking = ref(false);
const fileName = ref('');
const fileSize = ref(0);
const fileError = ref('');
const parseErrorDismissed = ref(false);
const warningDismissed = ref(false);
const uploadKey = ref(0);
const selectedFile = ref<File | null>(null);
const checkResult = ref<ISkillCheckOutput | null>(null);
// 提交时后端返回的 errors（如包校验不通过），与预检错误分开展示
const submitIssues = ref<ISkillValidationMessage[]>([]);
const originalInfo = ref<ISkillInfoOriginal | null>(null);
const initData = ref<IDrawerSnapshot>({ fileName: '' });
// 请求令牌：关闭侧滑、删除或重新选择文件时递增，用过期的预检响应直接丢弃
const requestSeq = ref(0);

// 描述最多展示 5 行，仅在有截断时悬浮展示完整内容
const descriptionOverflow = ref<Record<number, boolean>>({});

const handleDescriptionMouseEnter = (event: MouseEvent, rowKey: string, cellIndex: number) => {
  if (rowKey !== 'description') return;
  const target = event.currentTarget as HTMLElement;
  descriptionOverflow.value[cellIndex] = target.scrollHeight > target.clientHeight;
};

const handleDescriptionMouseLeave = (rowKey: string, cellIndex: number) => {
  if (rowKey !== 'description') return;
  descriptionOverflow.value[cellIndex] = false;
};

const invalidatePendingRequests = () => {
  requestSeq.value += 1;
  return requestSeq.value;
};

const gatewayName = computed(() => gatewayStore.currentGateway?.name || gatewayStore.apigwName || String(gatewayId));
const idPrefix = computed(() => `g_${gatewayName.value}_`);
const parsedInfo = computed(() => checkResult.value?.package || null);
const checkErrors = computed(() => checkResult.value?.errors || []);
const warningIssues = computed(() => checkResult.value?.warnings || []);
const errorCount = computed(() => checkErrors.value.length);
const warningCount = computed(() => warningIssues.value.length);
const isParseFailed = computed(() => !!fileError.value
  || (!!selectedFile.value && !checking.value && !parsedInfo.value));
// 预检有 errors 时（即使包已解析出内容）也需要按失败展示详细错误
const hasPrecheckFailure = computed(() => isParseFailed.value || errorCount.value > 0);
// 只有预检通过才展示解析信息，失败时只展示错误详情
const showParsedInfo = computed(() => !!parsedInfo.value && !hasPrecheckFailure.value);

// 文件卡片汇总标签：先放待修正（danger）再放注意事项（warning），与下方提示顺序一致；
// 既无 errors 也无 warnings 且解析出内容时展示校验通过（success）
const statusTags = computed<IStatusTag[]>(() => {
  const tags: IStatusTag[] = [];
  if (errorCount.value) {
    tags.push({
      theme: 'danger',
      text: t('{count} 项待修正', { count: errorCount.value }),
    });
  }
  if (warningCount.value) {
    tags.push({
      theme: 'warning',
      text: t('{count} 项注意事项', { count: warningCount.value }),
    });
  }
  if (!tags.length && !checking.value && !isParseFailed.value && parsedInfo.value) {
    tags.push({
      theme: 'success',
      text: t('校验通过'),
    });
  }
  return tags;
});

const precheckFailureTitle = computed(() => {
  if (errorCount.value) {
    return t('{count} 项待修正', { count: errorCount.value });
  }
  if (fileError.value) {
    return t('文件校验失败');
  }
  return t('当前包解析失败，请修改后重新上传');
});

const fileStatus = computed(() => {
  if (checking.value) {
    return {
      state: 'loading',
      text: t('预检中...'),
    };
  }
  if (isParseFailed.value) {
    return {
      state: 'error',
      text: t('解析失败'),
    };
  }
  return {
    state: '',
    text: '',
  };
});

const precheckFailureReasons = computed(() => {
  const reasons = [
    ...(fileError.value ? [fileError.value] : []),
    ...checkErrors.value.map(formatIssue),
  ];
  return reasons.length
    ? reasons
    : [
      t('不支持该压缩格式，请使用 zip'),
      t('分包压缩不全，请上传全部 part'),
      t('文件可能损坏'),
    ];
});

const infoRows = computed<ISkillInfoRow[]>(() => {
  const pkg = parsedInfo.value;
  if (!pkg) {
    return [];
  }
  return buildSkillInfoRows({
    pkg,
    original: originalInfo.value,
    idPrefix: idPrefix.value,
    isEditing: isEditing.value,
    t,
  });
});

// 包内字段与线上不同即计为一项变更；版本号由前端比对，后端 basic_info_diffs 不含版本
const changeCount = computed(() => infoRows.value.filter(row => row.cells[1]?.changed).length);

// 变更前一列与变更后未变化的单元格弱化，实际变更保持高亮
const isMutedCell = (index: number, cell: ISkillInfoCell) => isEditing.value
  && (index === 0 || !cell.changed);

// 提交按钮禁用时给出具体原因，避免用户不知道为什么点不了
const submitDisabledReason = computed(() => {
  if (checking.value) {
    return t('预检中...');
  }
  if (errorCount.value) {
    return t('{count} 项待修正，请修改后重新上传', { count: errorCount.value });
  }
  if (fileError.value) {
    return fileError.value;
  }
  if (isParseFailed.value) {
    return t('当前包解析失败，请修改后重新上传');
  }
  if (checkResult.value?.existing_skill?.status === 'archived') {
    return t('该 ID 的 Skill 已归档，请先恢复后再上传新版本。');
  }
  if (!selectedFile.value || !parsedInfo.value) {
    return t('请先上传 Skill 文件');
  }
  return '';
});
const canSubmit = computed(() => !submitDisabledReason.value);

const formatFileSize = (size: number) => {
  if (size < 1024) {
    return `${size} B`;
  }
  if (size < 1024 * 1024) {
    return `${(size / 1024).toFixed(1)} KB`;
  }
  return `${(size / 1024 / 1024).toFixed(2)} M`;
};

const getErrorBody = (error: unknown): IErrorBody => {
  const response = error as {
    error?: IErrorBody
    code?: string | number
    message?: string
    data?: unknown
  };
  return response?.error || response || {};
};

const getErrorMessage = (error: unknown) => getErrorBody(error)?.message || '';

// 仅名称真实溢出时显示 tooltip，避免完整可见时重复提示
const handleNameMouseenter = (event: MouseEvent) => {
  const target = event.currentTarget as HTMLElement;
  isNameOverflow.value = target.scrollWidth > target.clientWidth;
};

const handleNameMouseleave = () => {
  isNameOverflow.value = false;
};

// 清空当前文件与预检状态，保留更新态正在编辑的目标 Skill；调用方按需追加差异处理
const clearFileState = (message: string) => {
  invalidatePendingRequests();
  isCardHovered.value = false;
  selectedFile.value = null;
  fileName.value = '';
  fileSize.value = 0;
  fileError.value = message;
  parseErrorDismissed.value = false;
  warningDismissed.value = false;
  checkResult.value = null;
  submitIssues.value = [];
  checking.value = false;
};

const resetForm = () => {
  clearFileState('');
  uploadKey.value += 1;
  isNameOverflow.value = false;
  isEditing.value = false;
  editingSkillId.value = '';
  editingSkillName.value = '';
  currentVersion.value = '';
  originalInfo.value = null;
  submitting.value = false;
  initData.value = { fileName: '' };
};

// 删除当前文件：作废在途预检并清空解析结果，保留更新态正在编辑的目标 Skill
const handleRemoveFile = () => {
  clearFileState('');
  uploadKey.value += 1;
};

// 快照需与响应式状态隔离，否则后续上传会同步修改比对基线
const getSnapshot = (): IDrawerSnapshot => ({ fileName: fileName.value });

// 列表页通过 ref 调用：不传 = 新建上传，传入 Skill = 更新（必须重新上传 Skill 包）
const show = (skill?: IGatewaySkillListItem | IGatewaySkillDetail) => {
  resetForm();
  if (skill) {
    const version = 'version' in skill ? skill.version : skill.current_version?.version || '';
    isEditing.value = true;
    editingSkillId.value = skill.skill_id;
    editingSkillName.value = skill.skill_id;
    currentVersion.value = version;
    originalInfo.value = {
      skill_id: skill.skill_id,
      name: skill.name,
      display_name: skill.display_name || '',
      display_name_en: skill.display_name_en || '',
      description: skill.description || '',
      tags: [...(skill.tags || [])],
      version,
    };
  }
  initData.value = getSnapshot();
  isShow.value = true;
};

// AgSideslider 在关闭前通过 compare 回调取当前文件，再与 initData 快照比对
const handleCompare = (callback: (data: IDrawerSnapshot) => void) => {
  callback(getSnapshot());
};

const handleClosed = () => {
  resetForm();
};

const resetFileError = (message: string) => {
  clearFileState(message);
};

const handleBeforeUpload = (file: File) => {
  if (!file.name.toLowerCase().endsWith('.zip')) {
    resetFileError(t('仅支持 .zip 文件'));
    return false;
  }
  // :size 已会在进入 before-upload 前拦截超限文件，这里保留兜底校验
  if (file.size > UPLOAD_MAX_SIZE_MB * 1024 * 1024) {
    resetFileError(t('文件大小不能超过 {size} M', { size: UPLOAD_MAX_SIZE_MB }));
    return false;
  }
  fileError.value = '';
  parseErrorDismissed.value = false;
  warningDismissed.value = false;
  return true;
};

// BkUpload 会在进入 before-upload 前按 size 拦截超限文件并仅派发 error 事件，需要转成页面内提示；
// 其他错误不清理已选文件与预检结果，仅提示，避免覆盖当前状态
const handleUploadError = (_file: File, _fileList: unknown, error?: Error) => {
  if (error?.message === 'invalid file size') {
    resetFileError(t('文件大小不能超过 {size} M', { size: UPLOAD_MAX_SIZE_MB }));
    return;
  }
  Message({
    theme: 'error',
    message: t('上传失败'),
  });
};

// 自定义上传只做服务端预检，不在这里保存文件之外的任何内容
const handleFileUpload = async ({ file }: UploadRequestOptions) => {
  const uploadedFile = file as File;
  // 每次选择文件都作废上一次预检，避免先发后到的响应覆盖当前表单
  const seq = invalidatePendingRequests();
  const checkedSkillId = isEditing.value ? editingSkillId.value : '';
  const isLatestRequest = () => seq === requestSeq.value
    && checkedSkillId === (isEditing.value ? editingSkillId.value : '');
  selectedFile.value = uploadedFile;
  fileName.value = uploadedFile.name;
  fileSize.value = uploadedFile.size;
  checking.value = true;
  checkResult.value = null;
  submitIssues.value = [];
  parseErrorDismissed.value = false;
  warningDismissed.value = false;
  try {
    const result = await checkSkill(gatewayId, {
      file: uploadedFile,
      ...(isEditing.value ? { skill_id: editingSkillId.value } : {}),
    });
    if (!isLatestRequest()) {
      return {
        code: 0,
        data: null,
      };
    }
    checkResult.value = result;
    if (isEditing.value && result?.existing_skill?.current_version) {
      currentVersion.value = result.existing_skill.current_version;
    }
  }
  catch (error) {
    if (isLatestRequest()) {
      fileError.value = getErrorMessage(error) || t('预检失败，请检查上传包');
    }
  }
  finally {
    // 只有最新请求负责复位 loading，过期请求不能改动当前状态
    if (isLatestRequest()) {
      checking.value = false;
    }
  }
  return {
    code: 0,
    data: null,
  };
};

// 版本号已存在时后端返回 409，error.data 为那一版的发布信息
const confirmOverwrite = (versionItem: ISkillVersionItem, retry: () => void) => {
  const subTitle = versionItem.published_by && versionItem.published_time
    ? t('覆盖后，{time} 由 {user} 发布的内容会被这次上传的文件替换，并成为线上版本，覆盖后无法恢复', {
      time: versionItem.published_time,
      user: versionItem.published_by,
    })
    : t('覆盖后，这个版本原有的内容会被这次上传的文件替换，并成为线上版本，覆盖后无法恢复');
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('版本 {version} 已存在，是否覆盖？', { version: versionItem.version }),
    subTitle,
    confirmText: t('确认覆盖'),
    cancelText: t('取消'),
    confirmButtonTheme: 'danger',
    onConfirm: retry,
  });
};

const handleConfirm = async () => {
  if (!canSubmit.value) {
    return;
  }
  const pkg = parsedInfo.value!;
  submitIssues.value = [];
  const payload: ISkillVersionPayload = {
    display_name: pkg.display_name.trim(),
    display_name_en: pkg.display_name_en?.trim() || null,
    description: pkg.description,
    tags: pkg.tags.map(tag => tag.trim()).filter(Boolean),
    version: pkg.version.trim(),
    file: selectedFile.value!,
  };
  await submitVersion(payload);
};

const submitVersion = async (payload: ISkillVersionPayload, overwrite = false) => {
  submitting.value = true;
  submitIssues.value = [];
  try {
    const body: ISkillVersionPayload = overwrite
      ? {
        ...payload,
        overwrite: true,
      }
      : payload;
    const result = isEditing.value
      ? await publishSkillVersion(gatewayId, editingSkillId.value, body)
      : await uploadSkill(gatewayId, body);
    Message({
      theme: 'success',
      message: t('上传成功'),
    });
    isShow.value = false;
    emit('done', result?.skill_id);
  }
  catch (error) {
    const errorBody = getErrorBody(error);
    if (String(errorBody.code) === 'CONFLICT') {
      const versionItem = errorBody.data as ISkillVersionItem | null;
      if (versionItem) {
        confirmOverwrite(versionItem, () => submitVersion(payload, true));
        return;
      }
    }
    const issueData = errorBody.data as { errors?: ISkillValidationMessage[] } | null;
    const errorMessage = errorBody.message || t('系统错误');
    const issues = issueData?.errors || [];
    // 上传失败没有逐条 errors 时，也把错误信息留在弹窗里，避免只弹一次提示
    submitIssues.value = issues.length
      ? issues
      : [{
        file: null,
        field: null,
        message: errorMessage,
      }];
    Message({
      theme: 'error',
      message: errorMessage,
    });
  }
  finally {
    submitting.value = false;
  }
};

defineExpose({ show });
</script>

<style lang="scss" scoped>
$skill-zip-warning-color: #f59500;

:global(.bk-sideslider-title:has(> .skill-drawer-header)) {
  min-width: 0;
  overflow: hidden;
}

.skill-drawer-header {
  display: flex;
  flex: 1;
  gap: 8px;
  align-items: center;
  min-width: 0;
  padding-right: 16px;
  font-size: var(--ag-font-size-md);

  &-title {
    flex-shrink: 0;
    color: var(--ag-text-primary);
  }

  // 左右两侧内容固定，名称占据剩余宽度并在超长时省略
  &-name {
    flex: 0 1 auto;
    min-width: 0;
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
    color: var(--ag-text-muted);
  }

  &-version {
    flex-shrink: 0;
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
    color: var(--ag-text-secondary);
    white-space: nowrap;
  }
}

.skill-field-label {
  margin-bottom: 8px;
  font-size: var(--ag-font-size-base);
  color: var(--ag-text-primary);

  &-required {
    margin-left: 2px;
    color: var(--ag-color-danger);
  }
}

.skill-upload {
  // 上传成功的文件由下方自定义卡片展示，隐藏组件默认列表
  :deep(.bk-upload-list),
  :deep(.bk-upload__list) {
    display: none !important;
  }

  :deep(.bk-upload-trigger--draggable) {
    width: 100%;
    height: 80px;
    border: 1px dashed var(--ag-border-color-strong);
    border-radius: var(--ag-radius-sm);
  }

  .skill-upload-dropzone {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-primary);

    .icon {
      font-size: 32px !important;
      color: var(--ag-text-muted);
    }

    &-text {
      display: flex;
      gap: 8px;
      align-items: center;
      margin-top: 4px;
      line-height: 20px;
      color: var(--ag-text-regular);
    }

    &-link {
      color: var(--ag-color-primary);
    }
  }
}

.skill-form-help {
  margin-top: 8px;
  font-size: var(--ag-font-size-xs);
  line-height: 20px;
  color: var(--ag-text-muted);
}

.skill-file-card {
  display: flex;
  gap: 12px;
  align-items: center;
  min-height: 60px;
  padding: 9px 12px;
  margin-top: 24px;
  background: var(--ag-bg-surface);
  border: 1px solid var(--ag-border-color);
  border-radius: 3px;

  &-main {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-width: 0;
  }

  &-name {
    min-width: 0;
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
    color: var(--ag-text-secondary);
  }

  &-size {
    font-size: var(--ag-font-size-xs);
    line-height: 20px;
    color: var(--ag-text-muted);
  }

  &-status {
    display: inline-flex;
    flex-shrink: 0;
    gap: 4px;
    align-items: center;

    :deep(.bk-tag) {
      height: 22px;
      padding: 0 6px;
      font-size: var(--ag-font-size-xs);
      line-height: 22px;
      border-radius: 2px;
    }
  }

  &-state {
    display: inline-flex;
    flex-shrink: 0;
    gap: 4px;
    align-items: center;
    justify-content: center;
    min-width: 56px;
    padding: 0 6px;
    font-size: var(--ag-font-size-xs);
    line-height: 22px;
    color: var(--ag-color-success-dark);
    white-space: nowrap;
    background: var(--ag-color-success-light);
    border-radius: 2px;

    &.is-loading {
      color: var(--ag-color-primary);
      background: var(--ag-color-primary-light);
    }

    &.is-error {
      color: var(--ag-color-danger);
      background: var(--ag-color-danger-light);
    }
  }

  &-delete {
    display: inline-flex;
    flex-shrink: 0;
    align-items: center;
    justify-content: center;
    font-size: 16px;
    color: var(--ag-text-muted);

    &:hover {
      color: var(--ag-color-primary);
      cursor: pointer;
    }
  }
}

.skill-notice-alert {
  margin-top: 24px;

  &-title {
    font-weight: 700;
    color: var(--ag-text-secondary);
  }

  &-hint {
    margin-top: 2px;
    color: var(--ag-text-secondary);
  }

  &-list {
    padding-left: 0;

    li {
      position: relative;
      padding-left: 12px;
      color: var(--ag-text-secondary);

      &::before {
        position: absolute;
        top: 9px;
        left: 0;
        width: 4px;
        height: 4px;
        content: '';
        background-color: currentcolor;
        border-radius: 50%;
      }
    }
  }

  :deep(.bk-alert-close-icon) {
    color: var(--ag-text-muted);
  }
}

.skill-section-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 24px;
  margin-bottom: 8px;
  font-size: var(--ag-font-size-xs);
  font-weight: 700;
  line-height: 31px;
  color: var(--ag-text-primary);

  .skill-change-count {
    font-size: var(--ag-font-size-xs);
    font-weight: 400;
    color: $skill-zip-warning-color;

    &-num {
      font-weight: 700;
    }
  }
}

.skill-info-table {
  width: 100%;
  font-size: var(--ag-font-size-xs);
  color: var(--ag-text-primary);
  table-layout: fixed;
  border-collapse: collapse;
  border: 1px solid var(--ag-border-color);

  th,
  td {
    padding: 10px 16px;
    line-height: 20px;
    vertical-align: middle;
    text-align: left;
    overflow-wrap: anywhere;
    border-bottom: 1px solid var(--ag-border-color);
  }

  th {
    font-weight: 400;
    color: var(--ag-text-primary);
    background: var(--ag-bg-page);
  }

  th:first-child {
    padding-left: 16px;
  }

  &.is-compare {
    th {
      &:first-child {
        .skill-info-label {
          width: 132px;
        }
      }

      &:last-child {
        td {
          border-bottom: 0;
        }
      }
    }
  }

  .skill-info-label {
    width: 132px;
    padding-left: 16px;
    color: var(--ag-text-secondary);
    background: var(--ag-bg-page);
  }

  .skill-info-cell {
    color: var(--ag-text-regular);
  }

  .is-after {
    color: $skill-zip-warning-color;

    .skill-tag-list :deep(.bk-tag) {
      color: var(--ag-color-warning);
      background: var(--ag-color-warning-light);
    }
  }

  .is-muted {
    color: var(--ag-text-muted);
  }

  .skill-info-text {
    display: block;

    &.is-description {
      display: -webkit-box;
      overflow: hidden;
      -webkit-line-clamp: 5;
      line-clamp: 5;
      -webkit-box-orient: vertical;
    }
  }

  .skill-tag-list {
    display: inline-flex;
    flex-wrap: wrap;
    gap: 4px;

    :deep(.bk-tag) {
      height: 22px;
      padding: 0 8px;
      font-size: var(--ag-font-size-xs);
      line-height: 20px;
      color: var(--ag-text-regular);
      background: var(--ag-bg-hover);
      border-radius: 2px;
    }
  }
}

.skill-drawer-footer {
  display: flex;
  gap: 8px;
  align-items: center;
  padding-left: 24px;

  :deep(.bk-button) {
    min-width: 88px;
  }
}
</style>
