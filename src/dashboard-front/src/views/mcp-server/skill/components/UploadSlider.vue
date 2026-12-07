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
    :title="isEditing ? t('更新 Skill') : t('上传 Skill') "
    render-directive="if"
    :init-data="initData"
    @compare="handleCompare"
    @closed="handleClosed"
  >
    <template #default>
      <BkForm
        ref="formRef"
        :model="formData"
        :rules="formRules"
        form-type="vertical"
        class="px-24px pt-24px skill-form"
      >
        <BkFormItem
          :label="t('Skill 文件')"
          :required="!isEditing"
        >
          <BkUpload
            :key="uploadKey"
            class="skill-upload"
            theme="draggable"
            accept=".zip"
            :multiple="false"
            :size="UPLOAD_MAX_SIZE_MB"
            :before-upload="handleBeforeUpload"
            :custom-request="handleFileUpload"
          >
            <template #default>
              <div class="skill-upload-dropzone">
                <AgIcon
                  name="upload-cloud"
                  size="40"
                />
                <div class="skill-upload-dropzone-text">
                  {{ t('将文件拖到此处或') }}
                  <span class="skill-upload-dropzone-link">{{ t('点击上传') }}</span>
                </div>
              </div>
            </template>
          </BkUpload>
          <div class="skill-form-help">
            {{ t('支持 .zip 类型文件解析处理，单文件大小在 2M 以内') }}
          </div>

          <div
            v-if="fileName"
            class="skill-file-card"
          >
            <ArchiveFill class="color-#3a84ff text-30px" />
            <div class="skill-file-card-main">
              <span
                class="truncate skill-file-card-name"
                :title="fileName"
              >
                {{ fileName }}
              </span>
              <span
                class="skill-file-card-status"
                :class="{ 'is-loading': checking, 'is-error': fileError || checkFailed }"
              >
                <Done
                  v-if="!checking && !fileError && !checkFailed"
                  class="text-24px"
                />
                {{ checking ? t('预检中...') : (fileError || checkFailed ? t('预检未通过') : t('预检通过')) }}
              </span>
            </div>
            <span class="skill-file-card-size">
              {{ formatFileSize(fileSize) }}
            </span>
            <BkButton
              text
              theme="primary"
              class="skill-file-card-remove"
              @click="handleRemoveFile"
            >
              {{ t('删除') }}
            </BkButton>
          </div>

          <BkAlert
            v-if="fileError"
            class="skill-form-error"
            theme="danger"
          >
            {{ fileError }}
          </BkAlert>
          <BkAlert
            v-if="errorIssues.length"
            class="skill-form-issues"
            theme="danger"
          >
            <div
              v-for="(issue, index) in errorIssues"
              :key="index"
              class="skill-form-issues-item"
            >
              {{ formatIssue(issue) }}
            </div>
          </BkAlert>
          <BkAlert
            v-if="warningIssues.length"
            class="skill-form-issues"
            theme="warning"
          >
            <div
              v-for="(issue, index) of warningIssues"
              :key="index"
              class="skill-form-issues-item"
            >
              {{ formatIssue(issue) }}
            </div>
          </BkAlert>
          <div
            v-if="checkResult?.existing_skill"
            class="skill-form-help"
          >
            <template v-if="checkResult?.existing_skill?.status === 'archived'">
              {{ t('该 ID 的 Skill 已归档，请先恢复后再上传新版本。') }}
            </template>
            <template v-else>
              {{ t('该 ID 已存在，将作为它的新版本上传。') }}
            </template>
          </div>
          <div
            v-if="checkResult?.basic_info_diffs?.length"
            class="skill-form-help"
          >
            {{ t('上传包中的 {fields} 与线上不一致，已按上传包填入。', { fields: diffLabels.join('、') }) }}
          </div>
        </BkFormItem>

        <BkFormItem
          label="ID"
          required
        >
          <div class="skill-id-input">
            <span class="skill-id-input-prefix">{{ idPrefix }}</span>
            <BkInput
              :model-value="formData.name"
              readonly
              :placeholder="t('仅支持英文字母、数字或以下字符 -_，且以英文字母、数字开头')"
            />
          </div>
          <div class="skill-form-help">
            {{ t('Skill 的唯一标识，固定前缀为 {prefix}，总长度不超过 64 个字符，创建后不可更改', { prefix: idPrefix }) }}
          </div>
        </BkFormItem>

        <BkFormItem
          :label="t('名称')"
          property="display_name"
          required
        >
          <BkInput
            v-model="formData.display_name"
            :maxlength="SKILL_NAME_MAX_LENGTH"
            :placeholder="t('仅支持中英文字符、数字或以下字符 -_.()，且以中英文字符、数字开头，64个字符内')"
          />
        </BkFormItem>

        <BkFormItem
          :label="t('英文名')"
          property="display_name_en"
        >
          <BkInput
            v-model="formData.display_name_en"
            :maxlength="SKILL_DISPLAY_NAME_MAX_LENGTH"
            :placeholder="t('仅支持英文字符、数字、空格或以下字符 -_()，且以英文字符、数字开头，64 个字符内')"
          />
        </BkFormItem>

        <BkFormItem
          :label="t('描述')"
          property="description"
          required
        >
          <BkInput
            v-model="formData.description"
            type="textarea"
            :rows="4"
            :maxlength="SKILL_DESCRIPTION_MAX_LENGTH"
            show-word-limit
            :placeholder="t('请输入 Skill 的详细描述，包括功能、用途等信息')"
          />
        </BkFormItem>

        <BkFormItem
          property="version"
          :required="!isEditing || hasFile"
        >
          <template #label>
            {{ t('发布版本') }}（{{ t('线上版本') }}：{{ currentVersion || '--' }}）
          </template>
          <!-- 更新态未选文件时只改基本信息（无版本字段），版本号不允许输入 -->
          <BkInput
            v-model="formData.version"
            :disabled="isEditing && !hasFile"
            :placeholder="t('请输入发布版本号')"
          />
          <div
            v-if="hasFile && latestVersion"
            class="skill-form-help"
          >
            {{ t('需大于已有的最高版本 {version}，或与已有版本相同（覆盖）', { version: latestVersion }) }}
          </div>
          <div
            v-else-if="isEditing && !hasFile"
            class="skill-form-help"
          >
            {{ t('未选择 Skill 文件时仅更新基本信息，版本号不可修改') }}
          </div>
        </BkFormItem>

        <BkFormItem
          :label="t('标签')"
          property="tags"
          required
        >
          <BkTagInput
            v-model="formData.tags"
            allow-create
            collapse-tags
            has-delete-icon
            :copyable="false"
            :placeholder="t('请输入标签，enter 保存')"
          />
        </BkFormItem>
      </BkForm>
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
import { Form, Message } from 'bkui-vue';
import { ArchiveFill, Done } from 'bkui-vue/lib/icon';
import { cloneDeep } from 'lodash-es';
import type { UploadRequestOptions } from 'bkui-vue/lib/upload/upload.type';
import semverValid from 'semver/functions/valid';
import semverCompare from 'semver/functions/compare';
import { popInfoBox } from '@/utils/pop-info-box';
import { useGateway } from '@/stores';
import type { IFormMethod } from '@/types/common';
import type {
  ISkillCheckOutput,
  ISkillValidationMessage,
  ISkillVersionPayload,
} from '@/services/types/gateway/skill';
import type {
  IGatewaySkillDetail,
  IGatewaySkillListItem,
  ISkillVersion as ISkillVersionItem,
} from '@/services/types/skill';
import {
  checkSkill,
  getSkillVersions,
  publishSkillVersion,
  updateSkill,
  uploadSkill,
} from '@/services/source/gateway/skill';
import AgSideslider from '@/components/base/ag-sideslider/Index.vue';

interface IProps {
  gatewayId: number
}

interface IEmits {
  // 新建、发布新版本成功时带上 skill_id，调用方据此跳转详情
  done: [skillId?: string]
}

interface ISkillForm {
  // ID 中除去固定前缀的部分
  name: string
  display_name: string
  display_name_en: string
  description: string
  tags: string[]
  version: string
}

// 关闭前比对用的表单快照
interface ISkillFormSnapshot {
  formData: ISkillForm
  fileName: string
}

const { gatewayId } = defineProps<IProps>();
const emit = defineEmits<IEmits>();

const gatewayStore = useGateway();
const { t } = useI18n();

const UPLOAD_MAX_SIZE_MB = 2;
const SKILL_NAME_MAX_LENGTH = 64;
const SKILL_DISPLAY_NAME_MAX_LENGTH = 64;
const SKILL_DESCRIPTION_MAX_LENGTH = 1024;
// 与后端 SKILL_TAGS_MAX_COUNT 保持一致
const SKILL_TAGS_MAX_COUNT = 10;
const VERSION_PATTERN = /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/;

const DIFF_FIELD_LABELS: Record<string, string> = {
  display_name: '名称',
  display_name_en: '英文名',
  description: '描述',
  tags: '标签',
};

const createEmptyForm = (): ISkillForm => ({
  name: '',
  display_name: '',
  display_name_en: '',
  description: '',
  tags: [],
  version: '',
});

const isShow = ref(false);
const isEditing = ref(false);
// 网关接口路径参数统一为完整的 skill_id（g_{网关名}_{name}）
const editingSkillId = ref('');
const currentVersion = ref('');
const latestVersion = ref('');
const submitting = ref(false);
const checking = ref(false);
const fileName = ref('');
const fileSize = ref(0);
const fileError = ref('');
const uploadKey = ref(0);
const selectedFile = ref<File | null>(null);
const checkResult = ref<ISkillCheckOutput | null>(null);
// 预检回填后的表单快照，用于判断用户在回填结果上是否又手动改过基本信息
const uploadedSnapshot = ref<ISkillForm | null>(null);
// 提交时后端返回的 errors（如包校验不通过），与预检的 errors 合并展示
const submitIssues = ref<ISkillValidationMessage[]>([]);
const formData = ref<ISkillForm>(createEmptyForm());
const formRef = useTemplateRef<InstanceType<typeof Form> & IFormMethod>('formRef');
const initData = ref<ISkillFormSnapshot>();
// 请求令牌：关闭侧滑、切换 Skill、删除或重新选择文件时递增，用过期的预检/版本查询响应直接丢弃
const requestSeq = ref(0);

const invalidatePendingRequests = () => {
  requestSeq.value += 1;
  return requestSeq.value;
};

const gatewayName = computed(() => gatewayStore.currentGateway?.name || gatewayStore.apigwName || String(gatewayId));
const idPrefix = computed(() => `g_${gatewayName.value}_`);
const hasFile = computed(() => !!selectedFile.value);
const checkFailed = computed(() => !!checkResult.value?.errors?.length);
// errors 阻断提交，warnings 只提示
const errorIssues = computed<ISkillValidationMessage[]>(() => [
  ...(checkResult.value?.errors || []),
  ...submitIssues.value,
]);
const warningIssues = computed<ISkillValidationMessage[]>(() => checkResult.value?.warnings || []);
const diffLabels = computed(() => (checkResult.value?.basic_info_diffs || [])
  .map(field => DIFF_FIELD_LABELS[field] || field));
// 提交按钮禁用时给出具体原因，避免用户不知道为什么点不了
const submitDisabledReason = computed(() => {
  if (checking.value) {
    return t('预检中...');
  }
  if (checkFailed.value) {
    return t('预检未通过，请检查上传包');
  }
  if (checkResult.value?.existing_skill?.status === 'archived') {
    return t('该 ID 的 Skill 已归档，请先恢复后再上传新版本。');
  }
  if (!isEditing.value && !hasFile.value) {
    return t('请先上传 Skill 文件');
  }
  if (hasFile.value && !checkResult.value?.package) {
    return t('预检未通过，请检查上传包');
  }
  return '';
});
const canSubmit = computed(() => !submitDisabledReason.value);

const charLength = (value: string) => [...value].length;

const formRules = computed(() => ({
  display_name: [
    {
      validator: (value: string) => {
        const length = charLength(value?.trim() || '');
        return length >= 1 && length <= SKILL_NAME_MAX_LENGTH;
      },
      message: t('长度应为 1-64'),
      trigger: 'blur',
    },
    {
      validator: (value: string) => !/[\r\n]/.test(value || ''),
      message: t('不能包含换行'),
      trigger: 'blur',
    },
  ],
  display_name_en: [
    {
      validator: (value: string) => {
        // 选填：空白输入视为未填写，不触发「长度应为 1-64」
        const text = value?.trim() || '';
        return !text || charLength(text) <= SKILL_DISPLAY_NAME_MAX_LENGTH;
      },
      message: t('长度应为 1-64'),
      trigger: 'blur',
    },
  ],
  description: [
    {
      validator: (value: string) => {
        // 与名称口径一致：纯空白不算填写
        const length = charLength(value?.trim() || '');
        return length >= 1 && length <= SKILL_DESCRIPTION_MAX_LENGTH;
      },
      message: t('长度应为 1-1024'),
      trigger: 'blur',
    },
  ],
  version: [
    {
      // required: true 用于覆盖 BkFormItem 内置的「不能为空」提示
      required: true,
      // 发布版本默认必填；更新态未选文件时版本号不可编辑也不提交，不参与校验（避免阻断只改基本信息）
      validator: (value: string) => !!value?.trim() || (isEditing.value && !hasFile.value),
      message: t('请输入发布版本号'),
      trigger: 'blur',
    },
    {
      validator: (value: string) => !hasFile.value || VERSION_PATTERN.test(value?.trim() || ''),
      message: t('版本号格式应为 1.0.0'),
      trigger: 'blur',
    },
  ],
  tags: [
    {
      validator: (value: string[]) => {
        if (!value?.length || value.length > SKILL_TAGS_MAX_COUNT) {
          return false;
        }
        const normalized = value.map(tag => tag.trim().toLowerCase());
        const lengthsValid = value.every((tag) => {
          const length = charLength(tag.trim());
          return length >= 1 && length <= SKILL_DISPLAY_NAME_MAX_LENGTH;
        });
        return lengthsValid && new Set(normalized).size === normalized.length;
      },
      message: t('最多 10 个标签，每个 1-64 个字符且不重复'),
      trigger: ['blur', 'change'],
    },
  ],
}));

const formatIssue = (issue: ISkillValidationMessage) => {
  const location = [issue.file, issue.field].filter(Boolean).join(' ');
  return location ? `${location}: ${issue.message}` : issue.message;
};

const formatFileSize = (size: number) => {
  if (size < 1024) {
    return `${size} B`;
  }
  if (size < 1024 * 1024) {
    return `${(size / 1024).toFixed(1)} KB`;
  }
  return `${(size / 1024 / 1024).toFixed(2)} M`;
};

interface IErrorBody {
  code?: string | number
  message?: string
  data?: unknown
}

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

const applyPackage = (pkg: ISkillCheckOutput['package']) => {
  formData.value = {
    // ID 由后端展示为 g_{网关名}_{package.name}，前端只展示 name 部分
    name: pkg?.name || '',
    display_name: pkg?.display_name || '',
    display_name_en: pkg?.display_name_en || '',
    description: pkg?.description || '',
    tags: [...(pkg?.tags || [])],
    version: pkg?.version || '',
  };
  // 快照与响应式表单隔离，避免后续编辑同步修改比对基线
  uploadedSnapshot.value = cloneDeep(formData.value);
};

const getMaxVersion = (versions: ISkillVersionItem[]) => versions
  .map(item => item.version)
  .filter(version => semverValid(version))
  .reduce((max, version) => (!max || semverCompare(version, max) > 0 ? version : max), '');

const loadVersions = async (skillId: string) => {
  const seq = requestSeq.value;
  try {
    const versions = await getSkillVersions(gatewayId, skillId);
    // 结果返回时已切换/关闭当前 Skill，丢弃过期响应
    if (seq !== requestSeq.value || !isEditing.value || editingSkillId.value !== skillId) {
      return;
    }
    currentVersion.value = versions.find(item => item.is_current)?.version || '';
    latestVersion.value = getMaxVersion(versions);
  }
  catch {
    if (seq !== requestSeq.value || !isEditing.value || editingSkillId.value !== skillId) {
      return;
    }
    currentVersion.value = '';
    latestVersion.value = '';
  }
};

const resetForm = () => {
  // 让在途的预检与版本查询全部失效，避免旧响应回填到当前表单
  invalidatePendingRequests();
  formData.value = createEmptyForm();
  selectedFile.value = null;
  fileName.value = '';
  fileSize.value = 0;
  fileError.value = '';
  checkResult.value = null;
  submitIssues.value = [];
  uploadKey.value += 1;
  uploadedSnapshot.value = null;
  isEditing.value = false;
  editingSkillId.value = '';
  currentVersion.value = '';
  latestVersion.value = '';
  submitting.value = false;
  checking.value = false;
  nextTick(() => formRef.value?.clearValidate?.());
};

// 快照需与响应式表单隔离，否则后续编辑会同步修改比对基线
const getFormSnapshot = (): ISkillFormSnapshot => ({
  formData: cloneDeep(formData.value),
  fileName: fileName.value,
});

// 列表页通过 ref 调用：不传 = 新建上传，传入 Skill = 更新（可不传文件）
const show = async (skill?: IGatewaySkillListItem | IGatewaySkillDetail) => {
  resetForm();
  if (skill) {
    const version = 'version' in skill ? skill.version : skill.current_version?.version || '';
    isEditing.value = true;
    editingSkillId.value = skill.skill_id;
    currentVersion.value = version;
    formData.value = {
      name: skill.name,
      display_name: skill.display_name || '',
      display_name_en: skill.display_name_en || '',
      description: skill.description || '',
      tags: [...(skill.tags || [])],
      // 没选文件时版本号输入框禁用（PUT 不含版本字段），这里只用于回显线上版本
      version,
    };
    loadVersions(skill.skill_id);
  }
  initData.value = getFormSnapshot();
  isShow.value = true;
};

// AgSideslider 在关闭前通过 compare 回调取当前表单，再与 initData 快照比对
const handleCompare = (callback: (data: ISkillFormSnapshot) => void) => {
  callback(getFormSnapshot());
};

const handleClosed = () => {
  resetForm();
};

const handleBeforeUpload = (file: File) => {
  fileError.value = '';
  if (!file.name.toLowerCase().endsWith('.zip')) {
    fileError.value = t('仅支持 .zip 文件');
    return false;
  }
  if (file.size > UPLOAD_MAX_SIZE_MB * 1024 * 1024) {
    fileError.value = t('文件大小不能超过 {size} M', { size: UPLOAD_MAX_SIZE_MB });
    return false;
  }
  return true;
};

// 自定义上传只做服务端预检，不在这里保存文件之外的任何内容
const handleFileUpload = async ({ file }: UploadRequestOptions) => {
  const uploadedFile = file as File;
  // 每次选择文件都作废上一次预检，避免先发后到的响应覆盖当前表单
  const seq = invalidatePendingRequests();
  const checkedSkillId = isEditing.value ? editingSkillId.value : '';
  // 判断响应是否仍属于「当前的这次预检」：令牌未变且目标 Skill 未变
  const isLatestRequest = () => seq === requestSeq.value
    && checkedSkillId === (isEditing.value ? editingSkillId.value : '');
  selectedFile.value = uploadedFile;
  fileName.value = uploadedFile.name;
  fileSize.value = uploadedFile.size;
  checking.value = true;
  checkResult.value = null;
  submitIssues.value = [];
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
    if (isEditing.value) {
      // 预检未返回线上信息时保留 loadVersions 的结果，避免把「线上版本」清空
      if (result?.existing_skill?.current_version) {
        currentVersion.value = result.existing_skill.current_version;
      }
      if (result?.existing_skill?.latest_version) {
        latestVersion.value = result.existing_skill.latest_version;
      }
    }
    else {
      // 新建态的版本状态跟随本次预检，避免残留上一个上传包的线上版本
      currentVersion.value = result?.existing_skill?.current_version || '';
      latestVersion.value = result?.existing_skill?.latest_version || '';
    }
    if (result?.package) {
      applyPackage(result.package);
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

// 删除文件只清文件相关状态，基本信息由调用方按场景决定清空还是回退
const clearFileState = () => {
  selectedFile.value = null;
  fileName.value = '';
  fileSize.value = 0;
  fileError.value = '';
  checkResult.value = null;
  submitIssues.value = [];
  checking.value = false;
  uploadKey.value += 1;
  uploadedSnapshot.value = null;
};

// 只比对上传包回填的基础字段，版本号是新填的，不算「手改基本信息」；口径与 getBasicInfo 提交保持一致
const pickBasicInfo = (form: ISkillForm) => ({
  name: form.name.trim(),
  display_name: form.display_name.trim(),
  display_name_en: form.display_name_en.trim(),
  // 描述提交时不做 trim，这里保持一致，避免「只改了尾部空格」被误判成未修改
  description: form.description,
  tags: form.tags.map(tag => tag.trim()).filter(Boolean),
});

// 用户在预检回填之后是否又手动改过基本信息
const hasManualBasicInfoChanges = () => {
  if (!uploadedSnapshot.value) {
    return false;
  }
  const current = pickBasicInfo(formData.value);
  const base = pickBasicInfo(uploadedSnapshot.value);
  return current.name !== base.name
    || current.display_name !== base.display_name
    || current.display_name_en !== base.display_name_en
    || current.description !== base.description
    || current.tags.length !== base.tags.length
    || current.tags.some((tag, index) => tag !== base.tags[index]);
};

const removeFile = () => {
  // 删除文件同样作废在途预检，避免响应回填已被删除的文件信息
  invalidatePendingRequests();
  // 没回填过上传包时，表单里是用户自己填的内容，没有「自动填入」可撤销，只清文件态
  const hasAppliedPackage = !!uploadedSnapshot.value;
  clearFileState();
  if (!hasAppliedPackage) {
    nextTick(() => formRef.value?.clearValidate?.());
    return;
  }
  if (isEditing.value) {
    // 更新态：撤销本次上传自动填入的内容，回到打开侧滑时的线上信息
    const snapshot = initData.value?.formData;
    formData.value = snapshot ? cloneDeep(snapshot) : createEmptyForm();
    formData.value.version = currentVersion.value || formData.value.version;
  }
  else {
    // 新建态：基本信息全部来自上传包，文件删除后一并清空
    formData.value = createEmptyForm();
  }
  // 新建态的线上/最高版本也来自上传包，随文件一起清掉，避免残留上一个包的版本信息
  if (!isEditing.value) {
    currentVersion.value = '';
    latestVersion.value = '';
  }
  nextTick(() => formRef.value?.clearValidate?.());
};

const handleRemoveFile = () => {
  if (!hasManualBasicInfoChanges()) {
    removeFile();
    return;
  }
  popInfoBox({
    isShow: true,
    type: 'warning',
    title: t('确认删除文件？'),
    subTitle: isEditing.value
      ? t('删除后，本次上传自动填入的信息及你在其基础上的修改，都会还原为打开侧滑时的内容。')
      : t('删除后，已从上传包填入的基本信息会被清空。'),
    confirmText: t('删除'),
    cancelText: t('取消'),
    confirmButtonTheme: 'danger',
    onConfirm: removeFile,
  });
};

const getBasicInfo = () => ({
  display_name: formData.value.display_name.trim(),
  display_name_en: formData.value.display_name_en.trim() || null,
  description: formData.value.description,
  tags: formData.value.tags.map(tag => tag.trim()).filter(Boolean),
});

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
  let formValid = true;
  try {
    await formRef.value?.validate();
  }
  catch {
    formValid = false;
  }
  if (!formValid || !canSubmit.value) {
    return;
  }

  submitIssues.value = [];

  // 更新且没选文件：只改基本信息，不产生新版本
  if (isEditing.value && !hasFile.value) {
    submitting.value = true;
    try {
      await updateSkill(gatewayId, editingSkillId.value, getBasicInfo());
      Message({
        theme: 'success',
        message: t('更新成功'),
      });
      isShow.value = false;
      emit('done');
    }
    catch (error) {
      submitIssues.value = (getErrorBody(error)?.data as { errors?: ISkillValidationMessage[] })?.errors || [];
      Message({
        theme: 'error',
        message: getErrorMessage(error) || t('系统错误'),
      });
    }
    finally {
      submitting.value = false;
    }
    return;
  }

  const payload: ISkillVersionPayload = {
    ...getBasicInfo(),
    version: formData.value.version.trim(),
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
    submitIssues.value = issueData?.errors || [];
    Message({
      theme: 'error',
      message: errorBody.message || t('系统错误'),
    });
  }
  finally {
    submitting.value = false;
  }
};

defineExpose({ show });
</script>

<style lang="scss" scoped>
.skill-form {

  :deep(.bk-upload-list),
  :deep(.bk-upload__list) {
    display: none !important;
  }

  // bkui-vue 的标签输入框边框画在 trigger 上，表单的错误态规则没有覆盖
  :deep(.bk-form-item.is-error) {

    .bk-tag-input-trigger,
    .bk-tag-input-trigger.active {
      border-color: #ea3636;
      transition: all 0.15s;
    }
  }

  :deep(.bk-alert-wraper) {
    align-items: center;
  }
}

.skill-upload {

  :deep(.bk-upload-trigger--draggable) {
    width: 100%;
    height: 104px;
    border: 1px dashed #c4c6cc;
    border-radius: 2px;
  }
}

.skill-upload-dropzone {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  color: #313238;

  .icon {
    color: #979ba5;
  }

  &-text {
    display: flex;
    align-items: center;
    gap: 4px;
    color: #63656e;
  }

  &-link {
    color: #3a84ff;
  }
}

.skill-id-input {
  display: flex;
  align-items: center;

  &-prefix {
    display: inline-flex;
    height: 32px;
    padding: 0 10px;
    font-size: 12px;
    line-height: 30px;
    color: #313238;
    white-space: nowrap;
    background: #f5f7fa;
    border: 1px solid #c4c6cc;
    border-right: 0;
    border-radius: 2px 0 0 2px;
  }

  :deep(.bk-input) {
    flex: 1;
    min-width: 0;
    border-radius: 0 2px 2px 0;
  }
}

.skill-form-help,
.skill-form-error,
.skill-form-issues {
  margin-top: 8px;
  font-size: 12px;
  line-height: 20px;
}

.skill-form-help {
  color: #63656e;
}

.skill-form-issues {
  margin-top: 12px;

  &-item + &-item {
    margin-top: 4px;
  }
}

.skill-file-card {
  display: flex;
  min-height: 62px;
  padding: 10px 16px;
  margin-top: 12px;
  background: #ffffff;
  border: 1px solid #dcdee5;
  border-radius: 3px;
  align-items: center;
  gap: 8px;

  &-main {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-width: 0;
  }

  &-name {
    font-size: 14px;
    line-height: 22px;
    color: #63656e;
  }

  &-status {
    display: flex;
    align-items: center;
    font-size: 12px;
    line-height: 20px;
    color: #2caf5e;

    &.is-loading {
      color: #3a84ff;
    }

    &.is-error {
      color: #ea3636;
    }
  }

  &-size {
    flex-shrink: 0;
    font-size: 14px;
    font-weight: 700;
    color: #313238;
  }

  &-remove {
    flex-shrink: 0;
  }
}

.skill-drawer-footer {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-left: 24px;

  :deep(.bk-button) {
    min-width: 88px;
  }
}
</style>
