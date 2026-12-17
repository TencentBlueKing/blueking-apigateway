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
  <div class="platform-tools-automated-guide-page">
    <div class="card-wrapper intro">
      <div class="header-icon-wrapper">
        <AgIcon
          class="color-#3a84ff"
          name="automate"
          size="64"
        />
      </div>
      <div class="header-title-group">
        <div class="title">
          {{ t('自动化接入网关') }}
        </div>
        <div class="mb-22px text-12px lh-20px color-#4d4f56">
          {{
            t('蓝鲸 API 网关提供了 apigw-manager SDK，它是一个用于管理 API 网关的工具，提供了一套完整的工具和功能，可以帮助您更轻松地管理 API 网关，提高系统的安全性和可靠性。')
          }}
        </div>
        <BkButton
          class="w-88px"
          @click="handleDetailClick"
        >
          {{ t('查看详情') }}
        </BkButton>
      </div>
    </div>
    <div class="card-wrapper">
      <div class="title-desc-group">
        <div class="title">
          Django Command
        </div>
        <div class="desc">
          {{ djangoCommandDesc }}
        </div>
      </div>
      <div class="title-desc-group">
        <div class="title">
          {{ t('Docker 镜像') }}
        </div>
        <div class="desc">
          {{
            t('对于非 Django 项目，提供了 Docker 基础镜像，封装了 SDK 同步网关的相关功能，以便非 Django 项目轻松管理 API 网关。')
          }}
        </div>
      </div>
      <div class="title-desc-group">
        <div class="title">
          {{ t('Django 中间件') }}
        </div>
        <div class="desc">
          {{ djangoMiddlewareDesc }}
        </div>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { openExternalLink } from '@/utils/safe-open';
import AgIcon from '@/components/base/ag-icon/Index.vue';

const { t } = useI18n();

const djangoCommandDesc = computed(() => t('SDK 提供了 Django Command，支持网关注册、同步、发布等功能。您可以根据需要编排指令，以满足您的特定需求，并集成到您的项目自动执行 API 网关同步过程，以便更轻松地管理 API 网关。'));
const djangoMiddlewareDesc = computed(() => t('SDK 还提供了 Django 中间件，用于解析 API 网关请求后端接口时添加的请求头 X-Bkapi-JWT，以方便后端服务校验请求是否来自 API 网关。这个中间件可以确保只有来自蓝鲸 API 网关的请求才能访问您的后端服务，从而提高系统的安全性。'));

const handleDetailClick = () => {
  openExternalLink('https://github.com/TencentBlueKing/bkpaas-python-sdk/tree/master/sdks/apigw-manager');
};

</script>

<style lang="scss" scoped>
.platform-tools-automated-guide-page {
  padding: 24px;

  .card-wrapper {
    padding: 24px;
    background: var(--ag-bg-surface);
    border-radius: var(--ag-radius-sm);
    box-shadow: var(--ag-shadow-card);

    &:not(:last-child) {
      margin-bottom: 16px;
    }
  }

  .intro {
    display: flex;
    gap: 16px;

    .header-icon-wrapper {
      display: flex;
      align-items: center;
      justify-content: center;
      width: 80px;
      height: 80px;
      background: var(--ag-color-primary-lighter);
      border-radius: var(--ag-radius-lg);
    }

    .header-title-group {
      margin-top: 16px;

      .title {
        margin-bottom: 8px;
        font-size: var(--ag-font-size-md);
        font-weight: 700;
        line-height: 24px;
        color: var(--ag-text-primary);
      }
    }
  }

  .title-desc-group {
    &:not(:last-of-type) {
      margin-bottom: 32px;
    }

    .title {
      margin-bottom: 12px;
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      color: var(--ag-text-primary);
      letter-spacing: 0;
    }

    .desc {
      font-size: var(--ag-font-size-xs);
      line-height: 20px;
      color: var(--ag-text-secondary);
      letter-spacing: 0;
    }
  }
}
</style>
