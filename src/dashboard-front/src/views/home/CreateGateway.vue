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
  <div class="create-gateway">
    <div class="create-form">
      <BkForm
        ref="formRef"
        form-type="vertical"
        :model="formData"
        :rules="rules"
      >
        <BkFormItem
          :label="t('网关类型')"
          property="kind"
          required
        >
          <div
            class="type-wrapper flex"
            :class="{ disabled: isEdit }"
          >
            <div
              class="item"
              :class="{ active: formData.kind === 0 }"
              @click="handleKindChange(0)"
            >
              <div class="type flex">
                <div class="icon icon-api">
                  <img
                    :src="apiIcon"
                    :alt="t('API 网关')"
                  >
                </div>
                <div class="title ml-8px">
                  {{ t('API 网关') }}
                </div>
              </div>
              <div class="desc">
                {{ t('标准 API 网关。将已有 HTTP 后端服务注册为资源，统一鉴权、限流、文档、监控与权限管理。') }}
              </div>
              <div class="scene">
                <div class="title">
                  {{ t('适用场景') }}
                </div>
                <div class="content">
                  {{ t('大多数后端业务 API 的统一接入与治理') }}
                </div>
              </div>
              <div class="check-icon-wrapper">
                <AgIcon
                  name="check-1"
                  size="16"
                />
              </div>
            </div>
            <div
              class="item m-l-16px m-r-16px"
              :class="{ active: formData.kind === 2 }"
              @click="handleKindChange(2)"
            >
              <div class="type flex">
                <div class="icon icon-ai">
                  <img
                    :src="aiIcon"
                    :alt="t('AI 网关')"
                  >
                </div>
                <div class="title ml-8px">
                  {{ t('AI 网关') }}
                </div>
              </div>
              <div class="desc">
                {{ t('在普通网关能力之上，新增「模型服务」与「模型代理 API」，把内部 OpenAI 兼容的大模型服务安全、可授权、可审计地暴露为统一调用入口。') }}
              </div>
              <div class="scene">
                <div class="title">
                  {{ t('适用场景') }}
                </div>
                <div class="content">
                  <p>{{ t('模型服务 + 模型代理 API') }}</p>
                  <p>{{ t('复用鉴权 / 发布 / 文档 / 监控') }}</p>
                  <p>{{ t('内部大模型 / chat-completions 服务的受控暴露与统一治理') }}</p>
                </div>
              </div>
              <div class="check-icon-wrapper">
                <AgIcon
                  name="check-1"
                  size="16"
                />
              </div>
            </div>
            <div
              class="item"
              :class="{ active: formData.kind === 1 }"
              @click="handleKindChange(1)"
            >
              <div class="type flex">
                <div class="icon icon-programmable">
                  <img
                    :src="programmableIcon"
                    :alt="t('可编程网关')"
                  >
                </div>
                <div class="title ml-8px">
                  {{ t('可编程网关') }}
                </div>
              </div>
              <div class="desc">
                {{ t('通过编写代码自定义网关逻辑，支持复杂的请求编排、协议转换、自定义鉴权等高级能力。') }}
              </div>
              <div class="scene">
                <div class="title">
                  {{ t('适用场景') }}
                </div>
                <div class="content">
                  {{ t('需要高度定制化网关行为的场景') }}
                </div>
              </div>
              <div class="check-icon-wrapper">
                <AgIcon
                  name="check-1"
                  size="16"
                />
              </div>
            </div>
          </div>
        </BkFormItem>
        <span class="common-form-tips form-item-name-tips">
          {{ t('网关类型在创建后') }}
          <span class="color-#EA3636 ml--2px">{{ t('不可更改') }}</span>,
          {{ t('请按业务形态谨慎选择') }}
        </span>
        <BkAlert
          v-show="formData.kind === 1"
          theme="info"
          class="mt--10px mb-16px"
        >
          {{ t('通过编码的方式配置和管理网关的功能，支持接口组合、协议转换和接口编排等功能') }}
        </BkAlert>
        <BkFormItem
          :label="t('网关 ID')"
          class="form-item-with-tips"
          property="name"
          required
        >
          <BkInput
            v-model.trim="formData.name"
            :disabled="isEdit"
            :maxlength="formData.kind === 1 ? 16 : 30"
            :placeholder="nameInputPlaceholder"
            clearable
            show-word-limit
            :prefix="formData.kind === 2 ? 'bkai-' : undefined"
          />
          <p class="common-form-tips">
            {{ t('网关的唯一标识，创建后不可更改') }}
          </p>
        </BkFormItem>
        <BkFormItem
          :label="t('网关展示名')"
          class="form-item-with-tips"
          property="display_name"
          required
        >
          <BkInput
            v-model.trim="formData.display_name"
            :maxlength="64"
            :placeholder="t('请输入网关展示名')"
            clearable
            show-word-limit
          />
          <p class="common-form-tips">
            {{ t('用于页面展示，可随时修改') }}
          </p>
        </BkFormItem>
        <BkFormItem
          v-if="formData.kind === 1"
          :label="t('开发语言')"
          property="extra_info.language"
          required
        >
          <BkSelect
            v-model="formData.extra_info.language"
            :disabled="isEdit"
            class="bk-select"
          >
            <BkOption
              v-for="item in languageList"
              :id="item.value"
              :key="item.value"
              :name="item.label"
            />
          </BkSelect>
        </BkFormItem>
        <BkFormItem
          :label="t('维护人员')"
          property="maintainers"
          :required="false"
          class="member-selector-form"
          :class="[{ 'is-error': isShowMemberError}]"
        >
          <UserSelector
            v-model="formData.maintainers"
            @change="handleMemberChange"
          />
          <div
            v-if="isShowMemberError"
            class="color-#ea3636 text-12px p-t-4px leading-[1]"
          >
            {{ t('维护人员不能为空') }}
          </div>
        </BkFormItem>
        <BkFormItem
          :label="t('描述')"
          property="description"
        >
          <BkInput
            v-model.trim="formData.description"
            :maxlength="500"
            :placeholder="t('请输入网关描述')"
            type="textarea"
          />
        </BkFormItem>

        <template v-if="formData.kind === 1 && envStore.env.EDITION === 'te'">
          <BkFormItem
            :label="t('代码仓库')"
            property="extra_info.repository"
            required
          >
            <BkInput
              v-model="formData.extra_info.repository"
              disabled
            />
          </BkFormItem>
          <span class="common-form-tips form-item-name-tips">
            {{ t('自动创建开源仓库，将模板代码初始化到仓库中，并将创建者设定为仓库管理员') }}
          </span>
          <BkAlert
            v-if="isShowRepoAuthAlert"
            theme="error"
            class="common-form-tips form-item-name-tips"
          >
            <template #title>
              <div class="flex items-center justify-between">
                <span>{{ isRepoAuthError ? t('代码仓库授权状态检测失败') : t('代码仓库未授权') }}</span>
                <span
                  v-if="isRepoAuthError"
                  class="color-#3A84FF cursor-pointer"
                  @click="handleRetryAuthCheck"
                >
                  {{ t('重新检测') }}
                </span>
                <span
                  v-else
                  class="color-#3A84FF cursor-pointer"
                  @click="handleGoToAuth"
                >
                  {{ t('去授权') }}
                  <AgIcon
                    name="jump"
                    color="#3A84FF"
                  />
                </span>
              </div>
            </template>
          </BkAlert>
        </template>

        <template v-if="formData.kind === 1 && envStore.env.EDITION === 'ee' && !isEdit">
          <BkFormItem
            :label="t('代码源')"
            required
          >
            <div class="flex items-center">
              <div class="repository-item active">
                <img
                  :src="bareGit"
                  :alt="t('Git 代码库')"
                >
                <p class="text">
                  {{ t('Git 代码库') }}
                </p>
                <div class="checked-icon">
                  <AgIcon name="check-circle-shape" />
                </div>
              </div>
            </div>
          </BkFormItem>
          <BkFormItem
            :label="t('代码仓库地址')"
            property="programmable_gateway_git_info.repository"
            required
          >
            <BkInput
              v-model.trim="formData.programmable_gateway_git_info.repository"
              placeholder="http(s)://xxx.git"
            />
          </BkFormItem>
          <BkFormItem
            :label="t('账号')"
            property="programmable_gateway_git_info.account"
            required
          >
            <BkInput v-model.trim="formData.programmable_gateway_git_info.account" />
          </BkFormItem>
          <BkFormItem
            :label="t('密码')"
            property="programmable_gateway_git_info.password"
            required
          >
            <BkInput
              v-model.trim="formData.programmable_gateway_git_info.password"
              type="password"
              :placeholder="t('建议使用 access_token')"
            />
          </BkFormItem>
        </template>

        <BkFormItem
          :label="t('是否公开')"
          property="is_public"
          required
        >
          <span class="pr-4px">
            <BkSwitcher
              v-model="formData.is_public"
              theme="primary"
            />
          </span>
          <span class="common-form-tips">{{
            t('公开，则用户可查看资源文档、申请资源权限；不公开，则网关对用户隐藏')
          }}</span>
        </BkFormItem>

        <GatewayAuthProtocol
          v-if="isEdit"
          v-model="formData.oauth2_app_enabled"
          disabled
        />

        <template v-if="featureFlagStore.isTenantMode && !isEdit">
          <template v-if="userStore.info.tenant_id === 'system'">
            <BkFormItem
              :label="t('租户模式')"
              property="tenant_mode"
            >
              <BkSelect
                v-model="formData.tenant_mode"
                :clearable="false"
                :filterable="false"
                :input-search="false"
                @change="handleTenantModeChange"
              >
                <BkOption
                  :label="t('全租户（Global）')"
                  value="global"
                />
                <BkOption
                  :label="t('单租户（Single）')"
                  value="single"
                />
              </BkSelect>
            </BkFormItem>
            <BkFormItem
              v-if="formData.tenant_mode === 'single'"
              :label="t('租户 ID')"
              property="tenant_id"
            >
              <BkInput
                v-model="formData.tenant_id"
                disabled
              />
            </BkFormItem>
          </template>
        </template>

        <template v-if="isEdit">
          <BkFormItem
            v-if="featureFlagStore.flags.GATEWAY_APP_BINDING_ENABLED"
            :label="t('关联蓝鲸应用')"
            property="bk_app_codes"
          >
            <BkTagInput
              v-model="formData.bk_app_codes"
              :placeholder="t('请输入蓝鲸应用 ID，并按 enter 确认')"
              allow-create
              has-delete-icon
              collapse-tags
              :copyable="false"
              :list="[]"
            />
            <span class="common-form-tips">{{ t('仅影响 HomePage 中运维开发分数的计算') }}</span>
          </BkFormItem>
          <BkFormItem
            :label="t('管理网关的应用列表 ')"
            property="related_app_codes"
          >
            <BkTagInput
              v-model="formData.related_app_codes"
              :placeholder="t('请输入蓝鲸应用 ID，并按 enter 确认')"
              allow-create
              has-delete-icon
              :copyable="false"
              collapse-tags
            />
            <span class="common-form-tips">{{ t('允许列表中的应用使用 sdk 或者开放 API 调用网关接口，同步环境/资源以及发布版本') }}</span>
          </BkFormItem>
        </template>
      </BkForm>
      <div>
        <BkPopConfirm
          v-if="!formData.maintainers?.includes(userStore.info.username) && isEdit"
          width="288"
          :content="t('您已将自己从维护人员列表中移除，移除后您将失去查看和编辑网关的权限。请确认！')"
          trigger="click"
          ext-cls="confirm-custom-btn"
          @confirm="handleConfirmCreate"
          @cancel="handleCancel"
        >
          <BkButton
            theme="primary"
            class="min-w-88px"
            :loading="submitLoading"
          >
            {{ t('保存') }}
          </BkButton>
        </BkPopConfirm>
        <BkButton
          v-else
          theme="primary"
          class="min-w-88px"
          :loading="submitLoading"
          @click="handleConfirmCreate"
        >
          {{ t('确定') }}
        </BkButton>
        <BkButton
          class="m-l-8px min-w-88px"
          @click="handleCancel"
        >
          {{ t('取消') }}
        </BkButton>
      </div>
    </div>

    <div class="progress">
      <div class="title">
        {{ gatewayKindLabel }}
      </div>
      <BkTimeline :list="progressList" />
    </div>
  </div>
</template>

<script lang="ts" setup>
import { getStructuredApiError } from '@/utils/error';
import {
  FrontendEncryptError,
  buildEncryptedFieldValue,
  getMaxPlaintextBytes,
  getUtf8ByteLength,
  isEncryptedFieldValue,
} from '@/utils/frontend-encrypt';
import { openExternalLink } from '@/utils/safe-open';
import { getEnvVars } from '@/services/source/platform/setting';
import {
  checkNameAvailable,
  checkRepoAuthorization,
  createGateway,
  patchGateway,
} from '@/services/source/gateway/gateway';
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { useUserInfo } from '@/stores/useUserInfo';
import { useGatewayDisplayNameCheck } from '@/hooks/use-gateway-display-name-check';
import { popInfoBox } from '@/utils/pop-info-box';
import { TagInput as BkTagInput, Form, Message, Tag, Timeline } from 'bkui-vue';
import { cloneDeep } from 'lodash-es';
import type { IFormMethod } from '@/types/common';
import type { IGatewayCreateInputSLZ } from '@/services/types/gateway/gateway.ts';
import { toGatewayFormData, toGatewayUpdatePayload } from '@/utils/gateway-form';
import { getGatewayDisplayName } from '@/utils/gateway-name';
import UserSelector from '@/components/user/user-selector/Index.vue';
import GatewayAuthProtocol from '@/components/gateway-auth-protocol/Index.vue';
import bareGit from '@/images/gateway/repo-bare-git.png';
import apiIcon from '@/images/gateway/type-api.png';
import aiIcon from '@/images/gateway/type-ai.png';
import programmableIcon from '@/images/gateway/type-programmable.png';
import type { Component } from 'vue';
import AgIcon from '@/components/base/ag-icon/Index.vue';

// bkui-vue@3.0.10 上游组件类型声明与运行时 props 存在偏差，以 Component 声明避免误报
const BkTimeline: Component = Timeline;

// 代码仓库授权状态：idle=未检测，authorized=已授权，unauthorized=未授权，error=检测失败
type RepoAuthStatus = 'idle' | 'authorized' | 'unauthorized' | 'error';

const { t } = useI18n();
const router = useRouter();
const route = useRoute();
const userStore = useUserInfo();
const featureFlagStore = useFeatureFlag();
const envStore = useEnv();
const gatewayStore = useGateway();

const formRef = useTemplateRef<InstanceType<typeof Form> & IFormMethod>('formRef');
const formData = ref({
  ...toGatewayFormData(),
  maintainers: userStore.info.username ? [userStore.info.username] : [],
  tenant_mode: 'single',
  tenant_id: 'default',
  programmable_gateway_git_info: {
    repository: '',
    account: '',
    password: '',
  },
});
const gatewayKindLabel = computed(() => {
  switch (formData.value.kind) {
    case 1:
      return t('可编程网关发布流程');
    case 2:
      return t('AI 网关发布流程');
    default:
      return t('普通网关发布流程');
  }
});
const AUTH_POLLING_INTERVAL = 3000;
const submitLoading = ref(false);
const isShowMemberError = ref(false);
const repositoryUrl = shallowRef('');
const repoAuthStatus = shallowRef<RepoAuthStatus>('idle');
const authUrl = shallowRef('');
// 授权状态串行轮询定时器与请求代际控制
let authPollingTimer: ReturnType<typeof setTimeout> | null = null;
let authPollingVersion = 0;
let authRequestVersion = 0;
let pendingAuthCheck: Promise<RepoAuthStatus | null> | null = null;
// 提交代际控制与在途环境配置刷新 Promise（取消/卸载时作废在途异步提交，重试时等待刷新完成）
let submitVersion = 0;
let pendingEnvRefresh: Promise<unknown> | null = null;
let isUnmounted = false;

const maxPasswordBytes = computed(() => getMaxPlaintextBytes(envStore.env.FRONTEND_ENCRYPT?.public_key));

const defaultFormData = ref(cloneDeep(formData.value));

const isNameAvailable = ref(true);
// 可编程网关名称保留字
const RESERVED_NAME_WORDS = ['-dot-', '0us0', '--', '-m-'];
// 命中的保留字，用于错误提示
const matchedReservedWord = ref('');

// 实际提交的网关 ID（AI 网关带 bkai- 前缀），展示名为空时用其兜底查重
const submittedGatewayName = () => {
  const name = (formData.value.name ?? '').trim();
  return formData.value.kind === 2 ? `bkai-${name}` : name;
};

const { checkDisplayName } = useGatewayDisplayNameCheck({
  // 编辑场景（从基本信息页跳转）需要排除网关自身
  gatewayId: () => formData.value.id,
  gatewayName: submittedGatewayName,
  displayName: () => formData.value.display_name,
});

const rules = {
  'display_name': [
    {
      required: true,
      message: t('请输入网关展示名'),
      trigger: 'blur',
    },
    {
      validator: () => checkDisplayName(),
      message: t('展示名已被使用'),
      trigger: 'blur',
    },
  ],
  'name': [
    {
      required: true,
      message: t('请填写网关 ID'),
      trigger: 'blur',
    },
    {
      validator: (value: string) => value.length >= 3,
      message: t('不能小于3个字符'),
      trigger: 'blur',
    },
    {
      validator: (value: string) => value.length <= 30,
      message: t('不能多于30个字符'),
      trigger: 'blur',
    },
    {
      validator: (value: string) => {
        const reg = formData.value.kind !== 1 ? /^[a-z][a-z0-9-]*$/ : /^[a-z0-9-]{3,16}$/;
        return reg.test(value);
      },
      message: () => formData.value.kind !== 1
        ? t('由小写字母、数字、连接符（-）组成，首字符必须是小写字母，长度大于3小于30个字符')
        : t('只能包含小写字母(a-z)、数字(0-9)和半角连接符(-)，长度在 3-16 之间'),
      trigger: 'blur',
    },
    {
      validator: (value: string) => {
        // 可编程网关名称不允许包含保留字
        if (formData.value.kind !== 1 || !value) return true;
        matchedReservedWord.value = RESERVED_NAME_WORDS.find(word => value.includes(word)) ?? '';
        return !matchedReservedWord.value;
      },
      message: () => t('网关 ID 不能包含保留字 {word}', { word: matchedReservedWord.value }),
      trigger: 'blur',
    },
    {
      validator: async (value: string) => {
        try {
          if (isEdit.value) return true;
          if (!value) return true;

          const name = formData.value.kind === 2 ? `bkai-${value}` : value;
          const response = await checkNameAvailable({ name });
          isNameAvailable.value = response?.is_available;
          return isNameAvailable.value;
        }
        // eslint-disable-next-line @typescript-eslint/no-unused-vars
        catch (_) {
          return false;
        }
      },
      message: t('网关 ID 已被占用'),
      trigger: 'blur',
    },
  ],
  'programmable_gateway_git_info.repository': [
    {
      required: true,
      message: t('请填写代码仓库地址'),
      trigger: 'change',
    },
    {
      validator: (value: string) => {
        const authority = /^https?:\/\/([^/]+)\//.exec(value)?.[1];
        if (!authority || /[@%]/.test(authority) || authority.endsWith(':') || /[\s?#\\]/.test(value)) {
          return false;
        }
        try {
          const url = new URL(value);
          return url.port !== '0' && url.pathname.endsWith('.git');
        }
        catch {
          return false;
        }
      },
      message: t('请输入正确的代码仓库地址，http(s)://xxx.git'),
      trigger: 'change',
    },
  ],
  'programmable_gateway_git_info.password': [
    {
      validator: (value: string) => {
        if (!envStore.env.FRONTEND_ENCRYPT?.enabled || !value) {
          return true;
        }
        return getUtf8ByteLength(value) <= maxPasswordBytes.value;
      },
      message: () => t('密码长度不能超过 {max} 字节', { max: maxPasswordBytes.value }),
      trigger: 'change',
    },
  ],
};

const languageList = [
  {
    value: 'python',
    label: 'Python',
  },
  {
    value: 'go',
    label: 'Go',
  },
];

const isEdit = computed(() => {
  return !!formData.value?.id;
});

// 仅 TE 版新建可编程网关需要检查代码仓库授权状态
const isTeProgrammableCreate = computed(
  () => envStore.env.EDITION === 'te' && formData.value.kind === 1 && !isEdit.value,
);

const isShowRepoAuthAlert = computed(
  () => isTeProgrammableCreate.value
    && (repoAuthStatus.value === 'unauthorized' || repoAuthStatus.value === 'error'),
);

const isRepoAuthError = computed(() => repoAuthStatus.value === 'error');

const nameInputPlaceholder = computed(() =>
  formData.value.kind !== 1
    ? t('请输入小写字母、数字、连字符(-)，以小写字母开头')
    : t('只能包含小写字母(a-z)、数字(0-9)和半角连接符(-)，长度在 3-16 之间'));

const progressList = computed(() => {
  if (formData.value.kind === 0) {
    return [
      {
        tag: t('创建网关'),
        content: `<span class="progress-subtitle">${t('初始化环境： prod ，并可新增环境')}</span>`,
        color: 'blue',
      },
      {
        tag: t('配置后端服务'),
        content: `<span class="progress-subtitle">${t('每个环境都可以单独配置后端 API 的域名')}</span>`,
      },
      {
        tag: t('资源配置'),
        content: `<span class="progress-subtitle">${t('页面添加或通过 Swagger/OpenAPI 文件导入')}</span>`,
      },
      {
        tag: t('生成版本'),
        content: `<span class="progress-subtitle">${t('资源列表快照可以用于对比差异，并生成 SDK')}</span>`,
      },
      {
        tag: t('发布到环境'),
        content: `<span class="progress-subtitle">${t('发布成后，即可通过网关访问 API')}</span>`,
      },
    ];
  }
  else if (formData.value.kind === 1) {
    return [
      {
        tag: t('创建网关'),
        content: `<span class="progress-subtitle">
          ${t('自动创建代码仓库并包含代码示例初始化')} <b>2</b> ${t('套环境：stag 和 prod')}
        </span>`,
        color: 'blue',
      },
      {
        tag: t('开发 API'),
        content: `<p class="progress-subtitle progress-p">${t('在代码仓库定义资源配置')}</p>
        <p class="progress-subtitle">${t('同时可对 API 进行')} <b>${t('网络协议转、接口组合编排')}</b> ${t('等')}</p>`,
      },
      {
        tag: t('发布到环境'),
        content: `<p class="progress-subtitle progress-p">${t('自动生成版本')}</p>
        <p class="progress-subtitle">${t('自动部署 web 服务，并将域名到注册后端服务地址')}</p> `,
      },
    ];
  }
  return [
    {
      tag: t('创建网关'),
      content: `<span class="progress-subtitle">
        ${t('初始化环境： prod ，并可新增环境')}
      </span>`,
      color: 'blue',
    },
    {
      tag: h(
        'div',
        {
          class: 'timeline-title-with-tag',
        },
        [
          t('配置模型服务'),
          h(
            Tag,
            {
              theme: 'info',
            },
            {
              default: () => 'AI',
            },
          ),
        ],
      ),
      content: h(
        'p',
        {
          class: 'progress-subtitle',
        },
        t('按环境配置 OpenAI 兼容的 endpoint、auth、model 等，并做连通测试'),
      ),
      nodeType: 'vnode',
    },
    {
      tag: t('资源配置'),
      content: `<p class="progress-subtitle">${t('新建「模型代理 API」引用模型服务，或新建普通资源')}</p>`,
    },
    {
      tag: t('生成版本'),
      content: `<p class="progress-subtitle">${t('资源列表快照可以用于对比差异')}</p> `,
    },
    {
      tag: t('发布到环境'),
      content: `<p class="progress-subtitle">${t('发布后下发 APISIX，即可通过网关受控调用模型')}</p>`,
    },
  ];
});

watch(
  [
    () => featureFlagStore.flags.ENABLE_MULTI_TENANT_MODE,
    () => userStore.info.tenant_id,
  ],
  ([isTenantMode, tenantId]) => {
    const tenant = {
      tenant_id: isTenantMode ? tenantId || 'system' : 'default',
      tenant_mode: isTenantMode && tenantId === 'system' ? 'global' : 'single',
    };
    Object.assign(formData.value, tenant);
    Object.assign(defaultFormData.value, tenant);
  },
  { immediate: true },
);

watch(
  () => userStore.info.username,
  () => {
    if (!isEdit.value && userStore.info.username) {
      if (!formData.value.maintainers.length) {
        formData.value.maintainers = [userStore.info.username];
      }
      if (!defaultFormData.value.maintainers.length) {
        defaultFormData.value.maintainers = [userStore.info.username];
      }
    }
  },
  { immediate: true },
);

watch(
  () => formData.value?.name,
  () => {
    setRepositoryAddress();
    // 展示名为空时以网关 ID 兜底查重，ID 变化后需要重新查重
    if (!formData.value.display_name?.trim()) {
      formRef.value?.clearValidate('display_name');
    }
  },
);

// 编辑模式：从 BasicInfo 页面跳转时，从 useGateway store 获取 initData
onMounted(() => {
  if (route.query.from === 'basic-info') {
    const currentGateway = gatewayStore.currentGateway;
    if (currentGateway?.id) {
      formData.value = {
        ...formData.value,
        ...toGatewayFormData(currentGateway),
      };
      defaultFormData.value = cloneDeep(formData.value);
    }
  }
});

// 清除授权状态轮询（递增轮询代际，使在途轮询回调不再继续调度）
const clearAuthPolling = () => {
  authPollingVersion += 1;
  if (authPollingTimer !== null) {
    clearTimeout(authPollingTimer);
    authPollingTimer = null;
  }
};

// 重置仓库授权状态并使在途检测请求失效
const resetRepoAuthorization = () => {
  clearAuthPolling();
  authRequestVersion += 1;
  pendingAuthCheck = null;
  repoAuthStatus.value = 'idle';
  authUrl.value = '';
};

// 检查代码仓库授权状态（同一周期内复用在途请求，过期响应不回写）
const checkAuthorization = (): Promise<RepoAuthStatus | null> => {
  if (isUnmounted || !isTeProgrammableCreate.value) {
    return Promise.resolve(null);
  }
  if (pendingAuthCheck) {
    return pendingAuthCheck;
  }

  const requestVersion = authRequestVersion;
  const request = checkRepoAuthorization()
    .then<RepoAuthStatus | null>((res) => {
      if (isUnmounted || requestVersion !== authRequestVersion || !isTeProgrammableCreate.value) {
        return null;
      }
      const authorized = res?.authorized ?? false;
      const status: RepoAuthStatus = authorized ? 'authorized' : 'unauthorized';
      repoAuthStatus.value = status;
      authUrl.value = res?.address ?? '';
      if (authorized) {
        clearAuthPolling();
      }
      return status;
    })
    .catch<RepoAuthStatus | null>(() => {
      if (isUnmounted || requestVersion !== authRequestVersion || !isTeProgrammableCreate.value) {
        return null;
      }
      repoAuthStatus.value = 'error';
      return 'error';
    })
    .finally(() => {
      if (pendingAuthCheck === request) {
        pendingAuthCheck = null;
      }
    });

  pendingAuthCheck = request;
  return request;
};

const setRepositoryAddress = () => {
  // 离开 TE 可编程网关新建态（含切换为普通/AI 网关或进入编辑态）时停止轮询并重置授权状态
  if (!isTeProgrammableCreate.value) {
    resetRepoAuthorization();
    return;
  }

  const gatewayName = formData.value.name.trim();
  formData.value.extra_info.repository = repositoryUrl.value.replace('{{gateway_name}}', gatewayName);

  if (!gatewayName) {
    resetRepoAuthorization();
    return;
  }

  // 仓库授权属于当前用户维度，与具体网关名无关：仅在尚未检测时发起请求，避免逐字符输入重复请求
  if (repoAuthStatus.value === 'idle') {
    void checkAuthorization();
  }
};

const handleKindChange = (type: number) => {
  if (isEdit.value) return;

  formData.value.kind = type;
  setRepositoryAddress();
};

const handleMemberChange = (members: string[]) => {
  isShowMemberError.value = !members.length;
};

const getUrlPrefix = async () => {
  const res = await getEnvVars();
  if (isUnmounted) return;
  repositoryUrl.value = res?.BK_PAAS_APP_REPO_URL_TMPL ?? '';
  if (isTeProgrammableCreate.value) {
    formData.value.extra_info.repository = repositoryUrl.value.replace('{{gateway_name}}', formData.value.name.trim());
  }
};

if (envStore.env.EDITION === 'te') {
  void getUrlPrefix();
}

// 启动授权状态串行轮询，待上次请求完成后再调度下一次，避免慢请求重叠
const startAuthPolling = () => {
  clearAuthPolling();
  if (isUnmounted || !isTeProgrammableCreate.value) {
    return;
  }

  const pollingVersion = authPollingVersion;
  const scheduleNext = () => {
    authPollingTimer = setTimeout(async () => {
      authPollingTimer = null;
      if (isUnmounted || pollingVersion !== authPollingVersion || !isTeProgrammableCreate.value) {
        return;
      }
      const authStatus = await checkAuthorization();
      if (
        isUnmounted
        || pollingVersion !== authPollingVersion
        || !isTeProgrammableCreate.value
        || authStatus === 'authorized'
      ) {
        return;
      }
      scheduleNext();
    }, AUTH_POLLING_INTERVAL);
  };

  scheduleNext();
};

// 重新检测代码仓库授权状态
const handleRetryAuthCheck = () => {
  void checkAuthorization();
};

// 跳转到代码仓库授权页面；授权地址缺失时重新检测并在仍无地址时提示错误
const handleGoToAuth = async () => {
  if (authUrl.value) {
    startAuthPolling();
    openExternalLink(authUrl.value);
    return;
  }

  const authStatus = await checkAuthorization();
  if (authStatus === 'unauthorized') {
    if (authUrl.value) {
      startAuthPolling();
      openExternalLink(authUrl.value);
    }
    else {
      Message({
        message: t('获取代码仓库授权地址失败，请稍后重试'),
        theme: 'error',
      });
    }
  }
};

const handleTenantModeChange = (tenant_mode: string) => {
  if (tenant_mode === 'global') {
    formData.value.tenant_id = '';
  }
  else if (tenant_mode === 'single') {
    formData.value.tenant_id = userStore.info.tenant_id || 'system';
  }
};

const isSubmitStale = (version: number) => isUnmounted || version !== submitVersion;

const refreshEnvConfig = () => {
  if (!pendingEnvRefresh) {
    pendingEnvRefresh = envStore.fetchEnv()
      .catch(() => undefined)
      .finally(() => {
        pendingEnvRefresh = null;
      });
  }
  return pendingEnvRefresh;
};

const getEncryptErrorMessage = (err: unknown): string => {
  if (err instanceof FrontendEncryptError) {
    if (err.code === 'PLAINTEXT_TOO_LONG') {
      return t('密码长度不能超过 {max} 字节', { max: maxPasswordBytes.value });
    }
    if (err.code === 'PUBLIC_KEY_MISSING' || err.code === 'PUBLIC_KEY_INVALID') {
      return t('加密配置异常，请刷新页面后重试');
    }
  }
  return t('密码加密失败，请刷新页面后重试');
};

const handleConfirmCreate = async () => {
  if (submitLoading.value) {
    return;
  }

  const currentSubmitVersion = ++submitVersion;

  try {
    try {
      await formRef.value?.validate();
    }
    catch {
      return;
    }
    if (isSubmitStale(currentSubmitVersion)) {
      return;
    }

    if (!isNameAvailable.value) {
      return;
    }

    if (!formData.value.maintainers.length) {
      return;
    }

    // 可编程网关在 te 版中提交前确保代码仓库已授权（复用在途检测，避免检测中/失败/外部已授权导致状态滞后）
    if (isTeProgrammableCreate.value && repoAuthStatus.value !== 'authorized') {
      submitLoading.value = true;
      const authStatus = await checkAuthorization();
      if (isSubmitStale(currentSubmitVersion)) {
        return;
      }

      if (authStatus === 'unauthorized') {
        popInfoBox({
          isShow: true,
          type: 'warning',
          title: t('代码仓库未授权'),
          subTitle: t('请先完成代码仓库授权后再提交'),
          confirmText: t('去授权'),
          cancelText: t('取消'),
          onConfirm: () => {
            void handleGoToAuth();
          },
          onCancel: () => {
            clearAuthPolling();
          },
        });
        return;
      }

      if (authStatus !== 'authorized') {
        return;
      }
    }

    submitLoading.value = true;
    const data = cloneDeep(formData.value);
    const { id } = data;

    if (id) {
      const payload = toGatewayUpdatePayload(
        data,
        defaultFormData.value,
        featureFlagStore.flags.GATEWAY_APP_BINDING_ENABLED ?? false,
      );
      await patchGateway(id, payload);
      if (isSubmitStale(currentSubmitVersion)) {
        return;
      }
      Message({
        message: t('编辑成功'),
        theme: 'success',
        width: 'auto',
      });
      if (gatewayStore.currentGateway?.id === id) {
        gatewayStore.setCurrentGateway({
          ...gatewayStore.currentGateway,
          ...payload,
        });
      }
      router.push(`/${id}/basic-info`);
    }
    else {
      const extraInfo = data.kind === 1 ? data.extra_info : undefined;
      const payload: IGatewayCreateInputSLZ = {
        name: submittedGatewayName(),
        display_name: data.display_name,
        description: data.description,
        maintainers: data.maintainers,
        developers: data.developers,
        is_public: data.is_public,
        kind: data.kind,
        extra_info: extraInfo,
        bk_app_codes: data.bk_app_codes,
        tenant_mode: data.tenant_mode,
        tenant_id: data.tenant_id,
      };
      let usedEncryptedPassword = false;
      if (data.kind === 1 && envStore.env.EDITION === 'ee') {
        // 若上一次失败触发的环境变量刷新仍在途，先等待刷新完成再读取最新配置
        if (pendingEnvRefresh) {
          await pendingEnvRefresh;
          if (isSubmitStale(currentSubmitVersion)) {
            return;
          }
        }
        try {
          const encryptedPassword = await buildEncryptedFieldValue(
            data.programmable_gateway_git_info.password,
            envStore.env.FRONTEND_ENCRYPT,
          );
          if (isSubmitStale(currentSubmitVersion)) {
            return;
          }
          usedEncryptedPassword = isEncryptedFieldValue(encryptedPassword);
          payload.programmable_gateway_git_info = {
            ...data.programmable_gateway_git_info,
            password: encryptedPassword,
          };
        }
        catch (err) {
          if (isSubmitStale(currentSubmitVersion)) {
            return;
          }
          if (
            err instanceof FrontendEncryptError
            && (err.code === 'PUBLIC_KEY_MISSING' || err.code === 'PUBLIC_KEY_INVALID')
          ) {
            void refreshEnvConfig();
          }
          Message({
            message: getEncryptErrorMessage(err),
            theme: 'error',
          });
          return;
        }
        if (extraInfo) {
          extraInfo.repository = data.programmable_gateway_git_info.repository;
        }
      }

      let response: Awaited<ReturnType<typeof createGateway>>;
      try {
        response = await createGateway(payload);
      }
      catch (err) {
        // 加密提交遇到参数校验失败（如后端公钥切换或开关变更）时刷新环境配置，便于重试
        if (usedEncryptedPassword && getStructuredApiError(err)?.code === 'INVALID_ARGUMENT') {
          void refreshEnvConfig();
        }
        return;
      }

      if (isSubmitStale(currentSubmitVersion)) {
        return;
      }

      reset();
      if (payload.kind === 1) {
        router.push({
          name: 'GatewayGuide',
          params: {
            id: response.id,
            name: payload.name,
          },
          query: {
            displayName: payload.display_name,
          },
        });
      }
      else {
        Message({
          message: t('网关（{name}）创建成功', { name: getGatewayDisplayName(payload) }),
          theme: 'success',
        });
        router.push({ name: 'Home' });
      }
    }
  }
  finally {
    if (currentSubmitVersion === submitVersion) {
      submitLoading.value = false;
    }
  }
};

const reset = () => {
  resetRepoAuthorization();
  formRef?.value?.clearValidate();
  formData.value = cloneDeep(defaultFormData.value);
  isShowMemberError.value = false;
};

const handleCancel = () => {
  submitVersion += 1;
  submitLoading.value = false;
  reset();
  router.back();
};

// 未取消就离开页面时也要停止授权状态轮询并丢弃在途异步提交结果
onBeforeUnmount(() => {
  isUnmounted = true;
  submitVersion += 1;
  resetRepoAuthorization();
});

</script>

<style lang="scss" scoped>
.create-gateway {
  box-sizing: border-box;
  display: flex;
  width: 1280px;
  padding: 16px 0 24px;
  margin: 0 auto;

  .create-form {
    flex: 1;
    padding: 24px;
    background: var(--ag-bg-surface);
    box-shadow: 0 2px 4px 0 #0000001a;

    .form-item-with-tips {
      .common-form-tips {
        margin: 4px 0 0;
        line-height: 18px;
      }
    }

    .form-item-name-tips {
      position: relative;
      top: -20px;
    }

    .common-form-tips {
      font-size: var(--ag-font-size-xs);
      color: var(--ag-text-muted);
    }

    .repository-item {
      box-sizing: border-box;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      width: 124px;
      min-height: 88px;
      padding: 8px 4px;
      cursor: pointer;
      border: 1px solid var(--ag-border-color-strong);
      border-radius: var(--ag-radius-sm);

      img {
        width: 40px;
        height: 40px;
      }

      .text {
        font-size: var(--ag-font-size-base);
        color: var(--ag-text-regular);
        text-align: center;
      }

      &.active {
        position: relative;
        border: 1px solid var(--ag-color-primary);

        .checked-icon {
          position: absolute;
          top: -9px;
          right: -9px;
          display: flex;
          align-items: center;
          justify-content: center;
          width: 18px;
          height: 18px;
          background-color: var(--ag-bg-surface);

          .apigateway-icon {
            width: 14px;
            height: 14px;
            color: var(--ag-color-primary);
          }
        }
      }
    }

    .type-wrapper {
      .item {
        position: relative;
        display: flex;
        flex-direction: column;
        padding: 16px;
        background: var(--ag-bg-surface);
        border: 1px solid var(--ag-border-color);
        border-radius: var(--ag-radius-md);
        box-shadow: var(--ag-shadow-card);

        .check-icon-wrapper {
          position: absolute;
          top: 0;
          right: 0;
          display: none;
          align-items: flex-start;
          justify-content: flex-end;
          width: 28px;
          height: 28px;
          color: var(--ag-text-inverse);

          &::before {
            position: absolute;
            top: 0;
            right: -1px;
            width: 100%;
            height: 100%;
            content: '';
            background: var(--ag-color-primary);
            clip-path: polygon(0 0, 100% 0, 100% 100%);
          }

          .apigateway-icon {
            position: relative;
            z-index: 1;
          }
        }

        &:hover {
          background: var(--ag-bg-surface);
          border: 1px solid var(--ag-color-primary);
        }

        &.active {
          background: var(--ag-color-primary-lighter);
          border: 1px solid var(--ag-color-primary);

          .scene {
            background: var(--ag-bg-subtle);
          }

          .check-icon-wrapper {
            display: flex;
          }
        }

        &:not(.active) {
          cursor: pointer;
        }
      }

      &.disabled {
        .item {
          cursor: not-allowed;
          opacity: 50%;
        }
      }

      .type {
        margin-bottom: 12px;

        .icon {
          display: flex;
          align-items: center;
          justify-content: center;
          width: 32px;
          height: 32px;
          border-radius: var(--ag-radius-md);

          img {
            display: block;
            width: 20px;
            height: 20px;
          }

          &.icon-api {
            background: var(--ag-color-primary);
          }

          &.icon-ai {
            background: #6328ff;
          }

          &.icon-programmable {
            background: #0e3377;
          }
        }

        .title {
          font-size: var(--ag-font-size-base);
          font-weight: bold;
          color: var(--ag-text-primary);
        }
      }

      .desc {
        margin-bottom: 12px;
        font-size: var(--ag-font-size-xs);
        line-height: 20px;
        color: var(--ag-text-secondary);
      }

      .scene {
        box-sizing: border-box;
        width: 240px;
        min-height: 118px;
        padding: 6px 8px;
        margin-top: auto;
        background: var(--ag-bg-page);
        border-radius: var(--ag-radius-md);

        .title {
          font-size: var(--ag-font-size-xs);
          font-weight: bold;
          line-height: 24px;
          color: var(--ag-text-secondary);
        }

        .content {
          font-size: var(--ag-font-size-xs);
          line-height: 20px;
          color: var(--ag-text-muted);
        }
      }
    }
  }

  .progress {
    box-sizing: border-box;
    width: 360px;
    padding: 24px;
    margin-left: 24px;
    background: var(--ag-bg-surface);
    box-shadow: var(--ag-shadow-card);

    .title {
      padding-bottom: 16px;
      font-size: var(--ag-font-size-base);
      font-weight: bold;
      color: var(--ag-text-secondary);
    }
  }
}

:deep(.timeline-title-with-tag) {
  display: inline-flex;
  gap: 6px;
  align-items: center;
}

:deep(.progress-subtitle) {
  font-size: var(--ag-font-size-xs);
  line-height: 20px;
  color: var(--ag-text-muted);
}

:deep(.progress-p) {
  margin-bottom: 4px;
}

:deep(.bk-timeline-content) {
  word-break: normal !important;
}

:deep(.ag-markdown-view pre) {
  background: var(--ag-bg-page);
}

:deep(.ag-markdown-view code) {
  color: var(--ag-text-secondary);
}

:deep(.ag-markdown-view .ag-copy-btn) {
  color: var(--ag-color-primary);
  background: var(--ag-bg-page);
}

.member-selector-form {
  :deep(.bk-form-label) {
    &::after {
      position: absolute;
      top: 0;
      width: 14px;
      color: var(--ag-color-danger);
      text-align: center;
      content: '*';
    }
  }

  &.is-error {
    :deep(.bk-tag-input-trigger),
    :deep(.tags-container) {
      border-color: var(--ag-color-danger);
    }
  }
}
</style>
