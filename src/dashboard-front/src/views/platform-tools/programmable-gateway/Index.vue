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
          name="programmable"
          size="64"
        />
      </div>
      <div class="header-title-group">
        <div class="title">
          {{ t('可编程网关') }}
        </div>
        <div class="mb-22px text-12px lh-20px color-#4d4f56">
          {{
            t('蓝鲸可编程网关，是依托于蓝鲸 PaaS 平台， 用户可以基于可编程网关开发框架，通过编码的方式，实现普通网关插件难以实现的一些需求，例如例如封装多个接口调用、接口编排、协议转换等。')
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
          {{ t('可编程网关的理念') }}
        </div>
        <div class="desc">
          {{ t('Code As Gateway Definition， 所有的 API 接口/插件/逻辑以代码为准；运行时自动生成配置注册到 蓝鲸 API 网关。') }}
        </div>
      </div>
      <div class="title-desc-group">
        <div class="title">
          {{ t('可编程网关的能力') }}
        </div>
        <div class="desc">
          <p>{{ t('通过编码，实现自定义逻辑封装，包括多个接口调用，接口编排，协议转换，再次代理等') }}</p>
          <p>{{ t('通过编码，声明网关接口/插件等，自动化注册并发布到蓝鲸 API 网关') }}</p>
        </div>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { openExternalLink } from '@/utils/safe-open';
import AgIcon from '@/components/base/ag-icon/Index.vue';

const { t } = useI18n();

const handleDetailClick = () => {
  openExternalLink('https://github.com/TencentBlueKing/bk-apigateway-framework/blob/master/docs/design.md');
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
