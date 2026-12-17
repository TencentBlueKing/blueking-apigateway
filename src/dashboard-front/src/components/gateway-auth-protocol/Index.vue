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
  <BkFormItem
    :label="t('认证协议')"
    property="oauth2_app_enabled"
    required
  >
    <BkRadioGroup
      v-model="enabled"
      :disabled="disabled"
      class="protocol-options"
    >
      <BkRadioButton
        v-for="protocol in protocols"
        :key="protocol.key"
        :label="protocol.enabled"
      >
        {{ protocol.name }}
        <BkTag
          v-if="protocol.enabled"
          theme="success"
          size="small"
        >
          {{ t('推荐') }}
        </BkTag>
      </BkRadioButton>
    </BkRadioGroup>
    <div class="protocol-description">
      <template v-if="enabled">
        <p>{{ t('蓝鲸认证 V2 支持 OAuth2 授权、个人令牌等方式。目前向前兼容蓝鲸认证 V1 X-Bkapi-Authorization 调用方式。') }}</p>
        <p class="protocol-warning">
          <AgIcon
            name="exclamation-circle-fill"
            class="color-#ff9c01"
          />
          {{ t('使用蓝鲸认证 V2 时，如果 API 本身使用了 Authorization: Bearer 请求头，会被平台覆盖。') }}
        </p>
      </template>
      <p v-else>
        {{ t('当前仅支持通过 X-Bkapi-Authorization 传递认证票据的调用方式。') }}
      </p>
    </div>
  </BkFormItem>
</template>

<script lang="ts" setup>
interface IProps {
  disabled?: boolean
}

const enabled = defineModel<boolean>({ required: true });

const { disabled = false } = defineProps<IProps>();

const { t } = useI18n();
const protocols = computed(() => [
  {
    key: 'v1',
    name: t('蓝鲸认证 V1'),
    enabled: false,
  },
  {
    key: 'v2',
    name: t('蓝鲸认证 V2'),
    enabled: true,
  },
] as const);
</script>

<style lang="scss" scoped>
.protocol-options {
  display: flex;

  :deep(.bk-radio-button) {
    flex: 1;
  }
}

.protocol-description {
  padding: 8px 12px;
  margin-top: 8px;
  font-size: var(--ag-font-size-xs);
  line-height: 20px;
  color: var(--ag-text-regular);
  background: var(--ag-bg-page);
  border-radius: var(--ag-radius-sm);

  p {
    margin: 0;
  }

  .protocol-warning {
    display: flex;
    gap: 6px;
    align-items: baseline;
    margin-top: 4px;
  }
}
</style>
