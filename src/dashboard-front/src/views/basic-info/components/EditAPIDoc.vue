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
  <BkDialog
    width="640"
    :is-show="modelValue"
    :title="t('编辑 API 文档')"
    @update:is-show="handleUpdateIsShow"
  >
    <div class="doc-form">
      <BkForm
        ref="formRef"
        form-type="vertical"
        :model="docForm"
        :rules="rules"
      >
        <BkFormItem
          :label="t('联系人类型')"
          property="type"
        >
          <BkRadioGroup v-model="docForm.type">
            <BkRadio label="user">
              {{ t('用户') }}
            </BkRadio>
            <BkRadio label="service_account">
              {{ t('服务号') }}
            </BkRadio>
          </BkRadioGroup>
        </BkFormItem>

        <BkFormItem
          v-if="docForm.type === 'user'"
          :label="t('联系人')"
          property="contacts"
          required
        >
          <EditMember
            v-if="!envStore.useBkUserWeb"
            ref="selectorRef"
            mode="edit"
            width="600px"
            field="contacts"
            is-required
            :exclude-self-tips="false"
            :placeholder="t('请选择联系人')"
            :content="docForm.contacts"
            is-error-class="maintainers-error-tip"
            @on-change="handleContactsChange"
          />
          <TenantUserEditor
            v-else
            ref="selectorRef"
            :content="docForm.contacts"
            is-error-class="maintainers-error-tip"
            is-required
            :placeholder="t('请选择联系人')"
            field="contacts"
            mode="edit"
            width="600px"
            @on-change="handleContactsChange"
          />
          <div class="text-12px color-#979ba5 lh-32px">
            <span>{{ t('文档页面上展示出来的文档咨询接口人') }}</span>
          </div>
        </BkFormItem>

        <BkFormItem
          v-if="docForm.type === 'service_account'"
          :label="t('服务号名称')"
          property="service_account.name"
          required
        >
          <BkInput
            v-model="docForm.service_account.name"
            :placeholder="t('请输入服务号名称，如BK助手')"
          />
        </BkFormItem>
        <BkFormItem
          v-if="docForm.type === 'service_account'"
          :label="t('服务号链接')"
          property="service_account.link"
          required
        >
          <BkInput
            v-model="docForm.service_account.link"
            :placeholder="t('如 wxwork://message?uin=00000')"
          />
        </BkFormItem>

        <!-- <BkFormItem
          :label="t('文档地址')"
          class="virtual-required"
          >
          <span class="link">{{ data?.docs_url || '--' }}</span>
          </BkFormItem> -->
      </BkForm>
    </div>
    <template #footer>
      <BkPopover
        width="280"
        placement="top"
        theme="light"
        trigger="click"
      >
        <BkButton class="mr-4px">
          {{ t('预览') }}
        </BkButton>
        <template #content>
          <div class="preview-content">
            <div class="flex justify-between preview-item">
              <div class="title text-14px font-700">
                {{ t('网关详情') }}
              </div>
              <div
                v-if="isShowChatEntry"
                v-bk-tooltips="{
                  content: docForm.type === 'user' ? docForm.contacts?.join(',') : t('联系服务号'),
                  theme: 'light',
                  placement: 'bottom',
                }"
                class="wecom-chat-trigger"
              >
                <AgIcon
                  name="qiye-weixin"
                  size="16"
                  class="doc-wecom icon-ag-qw"
                />
                {{ docForm.type === 'user' ? t('一键拉群') : docForm.service_account.name }}
              </div>
            </div>

            <div class="preview-item">
              <div class="title">
                {{ t('网关展示名') }}
              </div>
              <div class="value break-all">
                {{ getGatewayDisplayName(data) }}
              </div>
            </div>

            <div class="preview-item">
              <div class="title">
                {{ t('网关 ID') }}
              </div>
              <div class="value break-all">
                {{ data?.name || '--' }}
              </div>
            </div>

            <div class="preview-item">
              <div class="title">
                {{ t('网关描述') }}
              </div>
              <div class="value break-all">
                {{ data?.description || '--' }}
              </div>
            </div>

            <div class="preview-item">
              <div class="title">
                {{ t('网关负责人') }}
              </div>
              <div class="value">
                <div class="mt--8px">
                  <EditMember
                    v-if="!envStore.useBkUserWeb"
                    mode="detail"
                    width="600px"
                    field="maintainers"
                    :content="data?.maintainers"
                  />
                  <TenantUserEditor
                    v-else
                    :content="data?.maintainers"
                    field="maintainers"
                    mode="detail"
                    width="600px"
                  />
                </div>
              </div>
            </div>

            <div class="preview-item">
              <div class="title">
                {{ t('文档联系人') }}
              </div>
              <div class="value">
                <div
                  v-show="docForm.type === 'user'"
                  class="mt--8px"
                >
                  <EditMember
                    v-if="!envStore.useBkUserWeb"
                    mode="detail"
                    width="600px"
                    field="contacts"
                    :content="docForm.contacts"
                  />
                  <TenantUserEditor
                    v-else
                    :content="docForm.contacts"
                    field="contacts"
                    mode="detail"
                    width="600px"
                  />
                </div>
                <div v-show="docForm.type === 'service_account'">
                  {{ docForm.service_account.name || '--' }}
                </div>
              </div>
            </div>

            <div class="preview-item">
              <div class="title">
                {{ t('网关访问地址') }}
              </div>
              <div class="value">
                {{ data?.api_domain || '--' }}
              </div>
            </div>
          </div>
        </template>
      </BkPopover>

      <BkButton
        theme="primary"
        :loading="loading"
        class="mr-4px"
        @click="handleCommit"
      >
        {{ t('确定') }}
      </BkButton>
      <BkButton @click="handleCancel">
        {{ t('取消') }}
      </BkButton>
    </template>
  </BkDialog>
</template>

<script lang="ts" setup>
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { cloneDeep } from 'lodash-es';
import { Form, Message } from 'bkui-vue';
import { getGatewayDetail, patchGateway } from '@/services/source/gateway/gateway';
import type { IGatewayUpdateInputSLZ } from '@/services/types/gateway/gateway';
import type { IExtractApiReturn } from '@/services/types/utils';
import EditMember from '@/views/basic-info/components/EditMember.vue';
import TenantUserEditor from '@/components/user/tenant-user-editor/Index.vue';
import { getGatewayDisplayName } from '@/utils/gateway-name';

interface IForm {
  type: string
  contacts: string[]
  service_account: {
    name: string
    link: string
  }
}

interface IProps {
  modelValue?: boolean
  data?: IExtractApiReturn<typeof getGatewayDetail>
}

interface IEmits {
  'update:modelValue': [value: boolean]
  'done': [void]
}

const {
  modelValue = false,
  data = undefined,
} = defineProps<IProps>();

const emit = defineEmits<IEmits>();

const { t } = useI18n();
const featureFlagStore = useFeatureFlag();
const envStore = useEnv();

const InitForm = (): IForm => {
  return {
    type: 'user',
    contacts: [],
    service_account: {
      name: '',
      link: '',
    },
  };
};

const formRef = useTemplateRef<InstanceType<typeof Form> & { clearValidate: () => void }>('formRef');
const selectorRef = useTemplateRef<InstanceType<typeof EditMember | typeof TenantUserEditor> & {
  isShowError: boolean
  isEditable: boolean
}>('selectorRef');
const loading = ref<boolean>(false);
const docForm = ref<IForm>(InitForm());

// 外发环境（ee）不展示
const isChatEntryEnabled = computed(() => (
  envStore.env.EDITION === 'te' && featureFlagStore.flags.ALLOW_CREATE_APPCHAT
));

// 服务号类型仍需展示服务号名称，用户类型在外发环境不展示
const isShowChatEntry = computed(() => (
  docForm.value.type === 'service_account' || isChatEntryEnabled.value
));

const rules = {
  'service_account.link': [
    {
      required: true,
      message: t('请填写服务号链接'),
      trigger: 'change',
    },
    {
      validator: (value: string) => {
        const reg = /^wxwork:\/\//;
        return reg.test(value);
      },
      message: t('请输入正确的服务号链接，支持以下协议：wxwork://'),
      trigger: 'change',
    },
  ],
  'contacts': [
    {
      required: true,
      message: t('联系人不能为空'),
      trigger: 'blur',
    },
  ],
};

watch(
  () => modelValue,
  () => {
    if (modelValue && data) {
      docForm.value = cloneDeep(data.doc_maintainers);
      nextTick(() => {
        if (selectorRef.value) {
          selectorRef.value.isEditable = true;
        }
      });
    }
  },
);

// 重新挂载后置回编辑态，保证弹窗内联系人字段始终可编辑
watch(
  () => docForm.value.type,
  (type) => {
    if (type === 'user') {
      nextTick(() => {
        if (selectorRef.value) {
          selectorRef.value.isEditable = true;
        }
      });
    }
  },
);

const handleCancel = () => {
  // setTimeout(() => {
  //   docForm.value = InitForm();
  // }, 200);
  handleUpdateIsShow(false);
};

const handleCommit = async () => {
  try {
    await formRef.value?.validate();

    loading.value = true;

    const payload: Record<string, unknown> = { ...data };
    // 展示名和认证协议在基本信息弹窗中更新，保存文档联系人时省略。
    delete payload.display_name;
    delete payload.oauth2_app_enabled;

    const { type, contacts, service_account } = docForm.value;
    if (type === 'user') {
      payload.doc_maintainers = {
        type,
        contacts,
        service_account: {
          name: '',
          link: '',
        },
      };
      if (!contacts.length) {
        return;
      }
    }
    else {
      payload.doc_maintainers = {
        type,
        contacts: [],
        service_account,
      };
    }

    await patchGateway(data!.id, payload as IGatewayUpdateInputSLZ);

    emit('done');
    handleUpdateIsShow(false);
    Message({
      message: t('更新成功'),
      theme: 'success',
      width: 'auto',
    });
  }
  finally {
    loading.value = false;
  }
};

const handleUpdateIsShow = (value: boolean) => {
  nextTick(() => {
    formRef.value?.clearValidate();
    if (selectorRef.value) {
      selectorRef.value.isShowError = false;
      if (!value) {
        selectorRef.value.isEditable = false;
      }
    }
  });
  emit('update:modelValue', value);
};

const handleContactsChange = (data: Record<string, string[]>) => {
  docForm.value.contacts = data.contacts ?? [];
};

</script>

<style lang="scss" scoped>
.doc-form {
  :deep(.bk-form-item) {
    margin-bottom: 16px;
  }

  .virtual-required {
    position: relative;

    &::before {
      position: absolute;
      top: 2px;
      left: 62px;
      color: var(--ag-color-danger);
      content: '*';
    }

    .link {
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-primary);
    }
  }
}

.preview-content {
  padding: 4px;

  .preview-item {
    &:not(:nth-last-child(1)) {
      margin-bottom: 16px;
    }

    .title {
      margin-bottom: 4px;
      color: var(--ag-text-secondary);
    }

    .value {
      font-size: var(--ag-font-size-xs);
      color: var(--ag-text-primary);
    }
  }

  .wecom-chat-trigger {
    font-size: var(--ag-font-size-xs);
    color: var(--ag-color-primary);
    cursor: pointer;
  }
}
</style>
