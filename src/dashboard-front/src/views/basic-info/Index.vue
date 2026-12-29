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
  <div class="basic-info-wrapper">
    <BkAlert
      v-if="!basicInfoData.status"
      theme="warning"
      :title="`${t('当前网关已停用，如需使用，请先启用')}`"
      class="mb-15px"
    />
    <BkLoading :loading="basicInfoDetailLoading">
      <section class="header-info">
        <div
          class="header-info-left"
          :class="[
            { 'header-info-left-disabled': !basicInfoData.status }
          ]"
        >
          <span class="name">{{ getGatewayDisplayName(basicInfoData)[0]?.toUpperCase() }}</span>
        </div>
        <div class="header-info-right">
          <div class="header-info-main">
            <div class="header-info-name">
              <div class="gateway-name">
                <span class="name">{{ getGatewayDisplayName(basicInfoData) }}</span>
                <span
                  v-if="hasDistinctDisplayName(basicInfoData)"
                  class="gateway-id"
                >
                  {{ basicInfoData.name }}
                </span>
              </div>
              <div class="header-info-tag">
                <BkTag
                  v-if="basicInfoData.kind === 0"
                  theme="info"
                >
                  {{ t('普通网关') }}
                </BkTag>
                <BkTag
                  v-if="basicInfoData.kind === 1"
                  theme="success"
                >
                  {{ t('可编程网关') }}
                </BkTag>
                <BkTag
                  v-if="basicInfoData.kind === 2"
                  theme="warning"
                >
                  {{ t('AI 网关') }}
                </BkTag>
                <BkTag
                  v-if="basicInfoData.is_official"
                  class="website"
                >
                  {{ t('官方') }}
                </BkTag>
                <div v-if="basicInfoData.status > 0">
                  <BkTag class="enabling">
                    <AgIcon name="yiqiyong" />
                    {{ t('启用中') }}
                  </BkTag>
                </div>
                <BkTag
                  v-if="!basicInfoData.status"
                  class="deactivated"
                >
                  <AgIcon name="minus-circle" />
                  {{ t('已停用') }}
                </BkTag>
                <BkTag
                  v-if="basicInfoData.status && basicInfoData.is_deprecated"
                  theme="danger"
                >
                  deprecated
                </BkTag>
              </div>
            </div>
            <div
              class="header-info-description"
              :title="basicInfoData.description || undefined"
            >
              {{ basicInfoData.description || '--' }}
            </div>
          </div>
          <div
            v-if="canEditBasicInfo || basicInfoData.kind === 1"
            class="header-info-button"
          >
            <template v-if="canEditBasicInfo">
              <BkButton
                v-if="basicInfoData.status > 0"
                v-bk-tooltips="{ content: t('正在发布环境，请稍后再试'), disabled: !releasingStatus }"
                class="deactivate-btn operate-btn"
                :disabled="releasingStatus"
                @click="() => handleOperate('enable')"
              >
                {{ t('停用') }}
              </BkButton>
              <BkButton
                v-else
                v-bk-tooltips="{ content: t('正在发布环境，请稍后再试'), disabled: !releasingStatus }"
                theme="primary"
                class="operate-btn"
                :disabled="releasingStatus"
                @click="() => handleOperate('deactivate')"
              >
                {{ t('立即启用') }}
              </BkButton>
            </template>
            <template v-if="basicInfoData.kind === 1">
              <BkButton
                class="operate-btn"
                @click="showGuide"
              >
                <AgIcon
                  name="help-document-fill"
                  class="icon-help"
                />
                {{ t('查看开发指引') }}
              </BkButton>
            </template>
            <BkDropdown
              v-if="canEditBasicInfo"
              :popover-options="{ clickContentAutoHide: true }"
              placement="bottom-end"
            >
              <div class="icon-deprecated">
                <AgIcon
                  name="more-fill"
                />
              </div>
              <template #content>
                <BkDropdownMenu>
                  <BkDropdownItem
                    v-for="item in dropdownList"
                    :key="item.value"
                    v-bk-tooltips="{
                      content: t('请先停用才可删除'),
                      disabled: item.value !== 'delete' || basicInfoData.status <= 0,
                    }"
                    :disabled="dropdownItemDisabled(item)"
                    :ext-cls="{ 'is-disabled': dropdownItemDisabled(item) }"
                    @click="handleDropdownClick(item)"
                  >
                    {{ item.name }}
                  </BkDropdownItem>
                </BkDropdownMenu>
              </template>
            </BkDropdown>
          </div>
        </div>
      </section>

      <BkAlert
        v-if="basicInfoData.is_deprecated"
        theme="warning"
        class="deprecated-alert"
      >
        <div class="deprecated-alert-content">
          <span class="deprecated-alert-label">{{ t('弃用说明') }}</span>
          <span class="deprecated-alert-note">{{ basicInfoData.deprecated_note || '--' }}</span>
          <div
            v-if="canEditBasicInfo && basicInfoData.status"
            class="deprecated-alert-actions"
          >
            <BkButton
              theme="primary"
              text
              class="action-btn"
              @click="() => handleDeprecatedClick('edit')"
            >
              {{ t('编辑说明') }}
            </BkButton>
            <BkButton
              theme="primary"
              text
              class="action-btn"
              @click="() => handleDeprecatedClick('undeprecated')"
            >
              {{ t('取消弃用标记') }}
            </BkButton>
          </div>
        </div>
      </BkAlert>

      <BkCollapse
        v-model="activeIndex"
        use-card-theme
      >
        <!-- 基础信息 -->
        <BkCollapsePanel
          name="baseInfo"
          class="info-panel"
        >
          <template #header>
            <div class="panel-header flex">
              <AngleUpFill :class="getIconClass('baseInfo')" />
              <div class="info-panel-title">
                {{ t('基础信息') }}
                <div
                  v-if="canEditBasicInfo"
                  class="area-edit"
                  @click.stop="() => handleOperate('edit')"
                >
                  <AgIcon name="edit-line" />
                </div>
              </div>
            </div>
          </template>
          <template #content>
            <div class="info-panel-content">
              <div class="info-panel-item">
                <div class="label">
                  {{ `${t('网关展示名')}：` }}
                </div>
                <div class="value">
                  <span>{{ getGatewayDisplayName(basicInfoData) }}</span>
                </div>
              </div>
              <div class="info-panel-item">
                <div class="label">
                  {{ `${t('网关 ID')}：` }}
                </div>
                <div class="value">
                  <span>{{ basicInfoData.name || '--' }}</span>
                </div>
              </div>
              <template v-if="featureFlagStore.isTenantMode">
                <div class="info-panel-item">
                  <div class="label">
                    {{ `${t('租户模式')}：` }}
                  </div>
                  <div class="value">
                    <span>{{ TENANT_MODE_TEXT_MAP[basicInfoData.tenant_mode] || '--' }}</span>
                  </div>
                </div>
                <div class="info-panel-item">
                  <div class="label">
                    {{ `${t('租户 ID')}：` }}
                  </div>
                  <div class="value">
                    <span>{{ basicInfoData.tenant_id || '--' }}</span>
                    <AgCopyButton :source="basicInfoData.tenant_id" />
                  </div>
                </div>
              </template>
              <div
                v-if="basicInfoData.kind === 1"
                class="info-panel-item"
              >
                <div class="label">
                  {{ `${t('开发语言')}：` }}
                </div>
                <div class="value">
                  <span>{{ basicInfoData.extra_info?.language || '--' }}</span>
                </div>
              </div>
              <div
                v-if="basicInfoData.kind === 1"
                class="info-panel-item"
              >
                <div class="label">
                  {{ `${t('代码仓库')}：` }}
                </div>
                <div class="value">
                  <span>{{ basicInfoData.extra_info?.repository || '--' }}</span>
                  <AgIcon
                    name="jump"
                    @click.stop="() => handleOpenNav(basicInfoData.extra_info.repository)"
                  />
                </div>
              </div>
              <div class="info-panel-item">
                <div class="label">
                  {{ `${t('是否公开')}：` }}
                </div>
                <div class="value">
                  <span>{{ basicInfoData.is_public ? t('是') : t('否') }}</span>
                </div>
              </div>
              <div class="info-panel-item">
                <div class="label">
                  {{ `${t('认证协议')}：` }}
                </div>
                <div class="value">
                  {{ gatewayStore.isResourceAuthV2 ? t('蓝鲸认证 V2') : t('蓝鲸认证 V1') }}
                </div>
              </div>
              <div class="info-panel-item">
                <div class="label">
                  {{ `${t('访问域名')}：` }}
                </div>
                <div class="value">
                  <span>{{ basicInfoData.api_domain || '--' }}</span>
                  <AgCopyButton :source="basicInfoData.api_domain" />
                </div>
              </div>
              <div class="info-panel-item">
                <div class="label">
                  {{ `${t('创建人')}：` }}
                </div>
                <div class="value">
                  <span v-if="!featureFlagStore.isEnableDisplayName">{{ basicInfoData.created_by }}</span>
                  <span v-else><bk-user-display-name :user-id="basicInfoData.created_by" />
                  </span>
                </div>
              </div>
              <div class="info-panel-item">
                <div class="label">
                  {{ `${t('创建时间')}：` }}
                </div>
                <div class="value">
                  <span class="link">{{ basicInfoData.created_time || '--' }}</span>
                </div>
              </div>
              <div
                v-if="featureFlagStore.flags.GATEWAY_APP_BINDING_ENABLED"
                class="info-panel-item"
              >
                <div class="label">
                  {{ `${t('关联蓝鲸应用')}：` }}
                </div>
                <div class="value">
                  <span class="link">{{ basicInfoData.bk_app_codes?.join(',') || '--' }}</span>
                </div>
              </div>
              <div class="info-panel-item app-codes max-w-960px">
                <div class="label">
                  {{ `${t('管理网关的应用列表')}：` }}
                </div>
                <div class="value w-[calc(100%-128px)]">
                  <span>{{ basicInfoData.related_app_codes?.join(', ') || '--' }}</span>
                </div>
              </div>
            </div>
          </template>
        </BkCollapsePanel>

        <!-- API文档 -->
        <BkCollapsePanel
          name="apiDoc"
          class="info-panel"
        >
          <template #header>
            <div class="panel-header flex">
              <AngleUpFill :class="getIconClass('apiDoc')" />
              <div class="info-panel-title">
                {{ t('API文档') }}
                <div
                  v-if="canEditBasicInfo"
                  class="area-edit"
                  @click.stop="showApiDocEdit"
                >
                  <AgIcon name="edit-line" />
                </div>
              </div>
            </div>
          </template>
          <template #content>
            <div class="info-panel-content">
              <div class="info-panel-item">
                <div class="label">
                  {{ `${t('联系人类型')}：` }}
                </div>
                <div class="value">
                  <span class="link">{{ basicInfoData.doc_maintainers?.type === 'user' ? t('用户') : t('服务号') }}</span>
                </div>
              </div>

              <div
                v-show="basicInfoData.doc_maintainers?.type === 'user'"
                class="info-panel-item contact"
              >
                <div class="label">
                  {{ `${t('联系人')}：` }}
                </div>
                <div class="value contact">
                  <span>
                    <EditMember
                      v-if="!featureFlagStore.isEnableDisplayName"
                      mode="detail"
                      width="600px"
                      field="contacts"
                      :content="basicInfoData.doc_maintainers?.contacts"
                    />
                    <TenantUserEditor
                      v-else
                      :content="basicInfoData.doc_maintainers?.contacts"
                      field="contacts"
                      mode="detail"
                      width="600px"
                    />
                  </span>
                  <div class="sub-description">
                    {{ t('文档页面上展示出来的文档咨询接口人') }}
                  </div>
                </div>
              </div>

              <div
                v-show="basicInfoData.doc_maintainers?.type === 'service_account'"
                class="info-panel-item"
              >
                <div class="label">
                  {{ `${t('服务号名称')}：` }}
                </div>
                <div class="value">
                  <span class="link">{{ basicInfoData.doc_maintainers?.service_account?.name || '--' }}</span>
                </div>
              </div>

              <div
                v-show="basicInfoData.doc_maintainers?.type === 'service_account'"
                class="info-panel-item"
              >
                <div class="label">
                  {{ `${t('服务号链接')}：` }}
                </div>
                <div class="value">
                  <span class="link">{{ basicInfoData.doc_maintainers?.service_account?.link || '--' }}</span>
                </div>
              </div>

              <div class="info-panel-item">
                <div class="label">
                  {{ `${t('文档地址')}：` }}
                </div>
                <div class="value">
                  <span
                    v-bk-tooltips="{
                      content: t('网关未开启或公开，暂无文档地址'),
                      placement: 'right',
                      disabled: !!basicInfoData.docs_url,
                    }"
                    class="link"
                  >
                    {{ basicInfoData.docs_url || '--' }}
                  </span>
                  <template v-if="basicInfoData.docs_url">
                    <AgIcon
                      name="jump"
                      @click.stop="handleOpenNav(basicInfoData.docs_url)"
                    />
                    <AgCopyButton :source="basicInfoData.docs_url" />
                  </template>
                </div>
              </div>
            </div>
          </template>
        </BkCollapsePanel>

        <!-- API公钥（指纹） -->
        <BkCollapsePanel
          name="publicKey"
          class="info-panel"
        >
          <template #header>
            <div class="panel-header flex">
              <AngleUpFill :class="getIconClass('publicKey')" />
              <div class="info-panel-title">
                {{ t('API公钥（指纹）') }}
              </div>
            </div>
          </template>
          <template #content>
            <div class="info-panel-content">
              <BkAlert
                theme="warning"
                class="mb-24px"
              >
                <template #title>
                  <div>
                    {{ t('为确保后端服务接入网关的安全性，必须使用 API 公钥解析 X-Bkapi-JWT 头：') }}
                  </div>
                  <div class="my-24px mx-0">
                    <div>- {{ t('验证请求来源：必须确保请求来自合法网关，非网关请求应直接拒绝，以防止非法访问。') }}</div>
                    <div>- {{ t('获取认证信息：提取应用（如 app_code）和用户（如 username）的认证状态，用于业务鉴权逻辑') }}</div>
                  </div>
                  <div class="warning-more">
                    {{ t('注意事项：请勿直接暴露后端服务接口，所有请求必须通过网关进行转发和认证。') }}
                    <a
                      :href="envStore.env.DOC_LINKS.JWT"
                      target="_blank"
                      rel="noopener noreferrer"
                      class="more-detail"
                    >
                      <AgIcon name="link" />
                      {{ t(' 更多详情') }}
                    </a>
                  </div>
                </template>
              </BkAlert>
              <div class="info-panel-item">
                <div class="label w-0px min-w-0!" />
                <div class="value public-key-content">
                  <div class="value-icon-lock">
                    <AgIcon name="lock-fill1" />
                  </div>
                  <div class="value-public-key">
                    <span class="link">
                      {{ basicInfoData.public_key_fingerprint }}
                    </span>
                    <div>
                      <AgCopyButton :source="basicInfoData.public_key" />
                      <AgIcon
                        name="download"
                        size="16"
                        @click.stop="handleDownload"
                      />
                    </div>
                  </div>
                </div>
              </div>
            <!-- <div class="info-panel-item">
              <div class="label w-0px" />
              <div class="value more-tip">
              <AgIcon name="info" />
              <span>{{ t('可用于解密传入后端接口的请求头 X-Bkapi-JWT') }}，</span>
              <a
              :href="envStore.env.DOC_LINKS.JWT"
              target="_blank"
              class="more-detail"
              >{{ t(' 更多详情') }}</a>
              </div>
              </div> -->
            </div>
          </template>
        </BkCollapsePanel>

        <!-- 可编程网关工作流 -->
        <BkCollapsePanel
          v-if="basicInfoData.kind === 1"
          name="programProcess"
          class="info-panel"
        >
          <template #header>
            <div class="panel-header flex">
              <AngleUpFill :class="getIconClass('programProcess')" />
              <div class="info-panel-title">
                {{ t('可编程网关工作流') }}
              </div>
            </div>
          </template>
          <template #content>
            <div class="info-panel-content">
              <img
                class="process-img"
                :src="programmableProcess"
                :alt="t('可编程网关的流程图')"
                width="1824"
                height="446"
                loading="lazy"
                decoding="async"
              >
            </div>
          </template>
        </BkCollapsePanel>

        <!-- 关联操作指引 -->
        <BkCollapsePanel
          v-if="basicInfoData.kind === 1"
          name="relatedOperation"
          class="info-panel"
        >
          <template #header>
            <div class="panel-header flex">
              <AngleUpFill :class="getIconClass('relatedOperation')" />
              <div class="info-panel-title">
                {{ t('关联操作指引') }}
              </div>
            </div>
          </template>
          <template #content>
            <div class="info-panel-content">
              <div class="explain">
                {{ t('可编程网关发布后，系统将在蓝鲸开发者中心部署一个 SaaS 来提供 API 的后端服务，与蓝鲸 SaaS 开发相关的操作均可在蓝鲸开发者中心完成') }}
              </div>
              <div class="guide-wrapper">
                <div class="guide-item">
                  <div class="item-name">
                    {{ t('开发 API') }}
                  </div>
                  <div class="item-values">
                    <div
                      v-for="(item, index) in linksData?.develop"
                      :key="item.name"
                      class="item"
                    >
                      <a
                        class="value"
                        :href="item.link"
                        target="_blank"
                        rel="noopener noreferrer"
                      >{{ item.name }}</a>
                      <span
                        v-if="index !== (linksData.develop?.length ?? 0) - 1"
                        class="line"
                      />
                    </div>
                  </div>
                </div>

                <div class="guide-item">
                  <div class="item-name">
                    {{ t('查询日志') }}
                  </div>
                  <div class="item-values">
                    <div
                      v-for="(item, index) in linksData?.logging"
                      :key="item.name"
                      class="item"
                    >
                      <a
                        class="value"
                        :href="item.link"
                        target="_blank"
                        rel="noopener noreferrer"
                      >{{ item.name }}</a>
                      <span
                        v-if="index !== (linksData.logging?.length ?? 0) - 1"
                        class="line"
                      />
                    </div>
                  </div>
                </div>

                <div class="guide-item">
                  <div class="item-name">
                    {{ t('更多操作') }}
                  </div>
                  <div class="item-values">
                    <div
                      v-for="(item, index) in linksData?.more"
                      :key="item.name"
                      class="item"
                    >
                      <a
                        class="value"
                        :href="item.link"
                        target="_blank"
                        rel="noopener noreferrer"
                      >{{ item.name }}</a>
                      <span
                        v-if="index !== (linksData.more?.length ?? 0) - 1"
                        class="line"
                      />
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </template>
        </BkCollapsePanel>
      </BkCollapse>
    </BkLoading>

    <BkDialog
      width="540"
      :is-show="delApigwDialog.isShow"
      :title="t(`确认删除网关【{basicInfoDataName}】？`, { basicInfoDataName: getGatewayFullName(basicInfoData) })"
      theme="primary"
      @closed="delApigwDialog.isShow = false"
    >
      <div>
        <div
          v-bk-xss-html="delTips"
          class="form-tips"
        />
        <div class="mt-15px">
          <BkInput v-model="formRemoveConfirmApigw" />
        </div>
      </div>
      <template #footer>
        <BkButton
          theme="primary"
          :disabled="!formRemoveApigw"
          :loading="delApigwDialog.loading"
          class="mr-8px"
          @click="handleDeleteApigw"
        >
          {{ t('确定') }}
        </BkButton>
        <BkButton @click="delApigwDialog.isShow = false">
          {{ t('取消') }}
        </BkButton>
      </template>
    </BkDialog>

    <BkDialog
      width="540"
      :is-show="deprecatedDialog.isShow"
      :title="deprecatedDialog.isEdit ? t('编辑弃用说明') : t('确认标记为弃用？')"
      header-align="center"
      theme="primary"
      @closed="deprecatedDialog.isShow = false"
    >
      <div>
        <BkAlert
          class="mb-16px"
          theme="warning"
        >
          <template #title>
            <div>
              {{ t('标记为弃用后，API 文档中网关下所有资源会标记为"deprecated"，不推荐用户调用此网关下的任何 API 接口。') }}
            </div>
          </template>
        </BkAlert>
        <BkForm
          ref="deprecatedFormRef"
          :model="deprecatedDialog.formData"
          form-type="vertical"
        >
          <BkFormItem
            :label="t('弃用说明')"
            property="deprecated_note"
            class="form-item-name"
            required
          >
            <BkInput
              v-model="deprecatedDialog.formData.deprecated_note"
              :placeholder="t('请输入弃用说明，比如：此网关已迁移到新版本，请使用  xx 网关替代。预计在 xxx 天后正式下线')"
              type="textarea"
              :maxlength="100"
              :minlength="1"
              :rows="3"
              show-word-limit
            />
          </BkFormItem>
          <span class="font-size-12px color-#979ba5 top--20px position-relative">
            {{ t('说明将会展示在 API 文档中，帮助用户理解弃用影响以及如何迁移') }}
          </span>
        </BkForm>
      </div>
      <template #footer>
        <BkButton
          theme="primary"
          class="mr-8px"
          :loading="deprecatedDialog.loading"
          @click="handleDeprecatedConfirm"
        >
          {{ t('确定') }}
        </BkButton>
        <BkButton @click="deprecatedDialog.isShow = false">
          {{ t('取消') }}
        </BkButton>
      </template>
    </BkDialog>

    <EditBasicInfoDialog
      v-model="createGatewayShow"
      :init-data="basicInfoDetailData"
      @done="getBasicInfo()"
    />
    <EditAPIDoc
      v-model="isShowApiDoc"
      :data="basicInfoData"
      @done="getBasicInfo()"
    />
    <AgSideslider
      v-model="isShowMarkdown"
      :title="t('查看开发指引')"
      :width="960"
    >
      <section class="py-20px px-24px">
        <AgMarkdownViewer :markdown-html="markdownHtml" />
      </section>
    </AgSideslider>
  </div>
</template>

<script setup lang="ts">
import { openExternalLink } from '@/utils/safe-open';
import {
  InfoBox,
  Message,
} from 'bkui-vue';
import {
  deleteGateway,
  getGatewayDetail,
  getGuideDocs,
  patchGateway,
  updateGatewayStatus,
} from '@/services/source/gateway/gateway';
import { AngleUpFill } from 'bkui-vue/lib/icon';
import type { IExtractApiReturn } from '@/services/types/utils.ts';
import type { IGatewayUpdateInputSLZ } from '@/services/types/gateway/gateway.ts';
import { cloneDeep } from 'lodash-es';
import MarkdownIt from 'markdown-it';
import { highlightCode } from '@/utils/highlight';
import programmableProcess from '@/images/gateway/programmable-process.webp';
import EditMember from './components/EditMember.vue';
import AgSideslider from '@/components/base/ag-sideslider/Index.vue';
import AgMarkdownViewer from '@/components/base/ag-markdown-viewer/Index.vue';
import EditBasicInfoDialog from './components/EditBasicInfoDialog.vue';
import { TENANT_MODE_TEXT_MAP } from '@/enums';
import { useEnv } from '@/stores/useEnv';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import { useGatewayRoleStore } from '@/stores/useGatewayRole';
import { useGatewayRole } from '@/hooks/use-gateway-role';
import { popInfoBox } from '@/utils/pop-info-box';
import TenantUserEditor from '@/components/user/tenant-user-editor/Index.vue';
import EditAPIDoc from '@/views/basic-info/components/EditAPIDoc.vue';
import { useGatewayReleasingStatus } from './use-gateway-releasing-status';
import { getGatewayErrorRoute } from '@/utils/gateway-access-error';
import { isGatewayNavigationPending } from '@/router/gateway-role-guard';
import { getGatewayDisplayName, getGatewayFullName, hasDistinctDisplayName } from '@/utils/gateway-name';
import { downloadBlob } from '@/utils/download';

interface IBasicInfoType extends IExtractApiReturn<typeof getGatewayDetail> {
  programmable_gateway_git_info?: {
    repository: string
    account: string
    password: string
  }
}

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const featureFlagStore = useFeatureFlag();
const envStore = useEnv();
const gatewayStore = useGateway();
const roleStore = useGatewayRoleStore();
const { canEditBasicInfo } = useGatewayRole();

// 网关id
const apigwId = ref(0);
const formRemoveConfirmApigw = ref('');
const basicInfoDetailLoading = ref(false);
const isShowMarkdown = ref(false);
const markdownHtml = ref('');
const isShowApiDoc = ref(false);
// 弃用操作互斥：未弃用仅显示「标记为弃用」，已弃用仅显示「取消弃用标记」
const dropdownList = computed(() => [
  basicInfoData.value.is_deprecated
    ? {
      name: t('取消弃用标记'),
      value: 'undeprecated',
    }
    : {
      name: t('标记为弃用'),
      value: 'deprecated',
    },
  {
    name: t('删除'),
    value: 'delete',
  },
]);

const {
  releasingStatus,
  refreshReleasingStatus,
  startReleasingStatusPolling,
} = useGatewayReleasingStatus(apigwId, canEditBasicInfo);

const dropdownItemDisabled = (item: { value: string }) => {
  if (item?.value === 'delete') {
    return basicInfoData.value.status > 0;
  }
  // 弃用/取消弃用：仅启用中的网关可操作
  return !basicInfoData.value.status;
};

const handleDropdownClick = (item: { value: string }) => {
  if (dropdownItemDisabled(item)) {
    return;
  }
  if (item.value === 'delete') {
    handleOperate('delete');
  }
  else {
    handleDeprecatedClick(item.value);
  }
};

// 当前网关基本信息（默认值仅在 API 数据加载前作为占位，会在 getBasicInfo 中立即替换）
const basicInfoData = ref<IBasicInfoType>({
  id: 0,
  status: 1,
  name: '',
  display_name: '',
  description: '',
  description_en: '',
  public_key_fingerprint: '',
  bk_app_codes: [],
  related_app_codes: [],
  docs_url: '',
  api_domain: '',
  created_by: '',
  created_time: '',
  updated_time: '',
  public_key: '',
  maintainers: [],
  developers: [],
  is_public: true,
  is_official: false,
  kind: 0,
  api_type: null,
  user_auth_type: '',
  allow_update_gateway_auth: false,
  gateways_of_accessed_by_user: [],
  gateways_of_accessed_by_gateway: [],
  related_applications: null,
  links: '',
  is_deprecated: false,
  deprecated_note: '',
  tenant_mode: '',
  tenant_id: '',
  doc_maintainers: {
    type: '',
    contacts: [],
    service_account: {
      name: '',
      link: '',
    },
  },
  extra_info: {
    language: 'python',
    repository: '',
  },
  programmable_gateway_git_info: {
    repository: '',
    account: '',
    password: '',
  },
} as IBasicInfoType);
const delApigwDialog = ref({
  isShow: false,
  loading: false,
});
const statusChanging = ref(false);
const createGatewayShow = ref(false);
const basicInfoDetailData = ref(cloneDeep(basicInfoData.value));
const deprecatedFormRef = useTemplateRef<InstanceType<typeof import('bkui-vue')['Form']>>('deprecatedFormRef');
const deprecatedDialog = ref({
  isShow: false,
  isEdit: false,
  loading: false,
  formData: { deprecated_note: '' },
});

let isUnmounted = false;
let basicInfoVersion = 0;

const formRemoveApigw = computed(() => {
  return basicInfoData.value.name === formRemoveConfirmApigw.value;
});

const delTips = computed(() => {
  return t('请完整输入 <code class="gateway-del-tips">{name}</code> 来确认删除网关！', {
    name: basicInfoData.value.name,
  });
});

// 展示名和认证协议在基本信息弹窗中更新，其他入口保存时省略。
const buildUpdatePayload = (data: object) => {
  const payload = cloneDeep(data) as Record<string, unknown>;
  delete payload.display_name;
  delete payload.oauth2_app_enabled;
  return payload as IGatewayUpdateInputSLZ;
};

const linksData = computed(() => (basicInfoData.value.links as unknown) as {
  develop?: {
    name: string
    link: string
  }[]
  logging?: {
    name: string
    link: string
  }[]
  more?: {
    name: string
    link: string
  }[]
});

const activeIndex = ref<string[]>(['baseInfo', 'apiDoc', 'publicKey']);

const getIconClass = (activeCollapse: string) => {
  return activeIndex.value?.includes(activeCollapse) ? 'panel-header-show' : 'panel-header-hide';
};

// 获取网关基本信息
const getBasicInfo = async (force = true) => {
  // 保存请求可能在离开页面后才完成，不能再发起旧网关的详情请求干扰目标导航。
  if (isUnmounted || isGatewayNavigationPending(router)) {
    return;
  }
  const id = apigwId.value;
  const version = ++basicInfoVersion;
  const currentRoute = router.currentRoute.value;
  try {
    // 初次进入复用守卫刚加载的详情，编辑完成后强制刷新，同时更新布局使用的 Store。
    const data = await gatewayStore.ensureGatewayDetail(id, force);
    if (!isUnmounted && id === apigwId.value && version === basicInfoVersion) {
      // 本地编辑可能先修改字段再请求后端，不能通过对象引用提前污染布局缓存。
      basicInfoData.value = cloneDeep(data) as IBasicInfoType;
    }
  }
  catch (error) {
    if (!isUnmounted && !isGatewayNavigationPending(router)
      && currentRoute === router.currentRoute.value && version === basicInfoVersion) {
      await router.replace(getGatewayErrorRoute(error, id, currentRoute.fullPath));
    }
  }
};

const syncBasicInfo = () => {
  // 保存成功后同步布局缓存；旧页面的异步保存不能覆盖用户新切换到的网关。
  if (!isUnmounted && !isGatewayNavigationPending(router)
    && basicInfoData.value.id === Number(route.params.id)) {
    basicInfoVersion += 1;
    gatewayStore.setCurrentGateway(cloneDeep(basicInfoData.value));
  }
};

watch(
  () => route.params.id,
  () => {
    if (route.params?.id) {
      apigwId.value = Number(route.params.id);
      void getBasicInfo(false);
    }
  },
  {
    immediate: true,
  },
);

const showApiDocEdit = () => {
  isShowApiDoc.value = true;
};

const md = new MarkdownIt({
  linkify: false,
  html: true,
  breaks: true,
  highlight: (str: string, lang: string) => highlightCode(str, lang, true),
});

const showGuide = async () => {
  const data = await getGuideDocs(apigwId.value);
  markdownHtml.value = md.render(data.content);
  isShowMarkdown.value = true;
};

const handleDeleteApigw = async () => {
  const id = apigwId.value;
  try {
    delApigwDialog.value.loading = true;
    await deleteGateway(id);
    // 删除网关时显式撤销角色，详情 Store 不再隐式操作权限缓存。
    roleStore.invalidateGatewayRole(id);
    Message({
      theme: 'success',
      message: t('删除成功'),
      width: 'auto',
    });
    delApigwDialog.value.isShow = false;
    setTimeout(() => {
      router.push({ name: 'Home' });
      gatewayStore.clearCurrentGateway();
      gatewayStore.setApigwId(0);
      gatewayStore.setApigwName('');
    }, 200);
  }
  catch (e) {
    console.error(e);
    Message({
      theme: 'error',
      message: t('删除失败'),
      width: 'auto',
    });
  }
  finally {
    delApigwDialog.value.loading = false;
  }
};

const handleChangeApigwStatus = async () => {
  const status = basicInfoData.value.status === 1 ? 0 : 1;
  try {
    statusChanging.value = true;
    await updateGatewayStatus(apigwId.value, { status });
    basicInfoData.value = Object.assign(basicInfoData.value, { status });
    syncBasicInfo();
    Message({
      theme: 'success',
      message: status === 1 ? t('启用网关成功') : t('停用网关成功'),
      width: 'auto',
    });

    releasingStatus.value = true;
    startReleasingStatusPolling();
    await getBasicInfo();
  }
  catch (e) {
    console.error(e);
  }
  finally {
    statusChanging.value = false;
  }
};

const openDeprecatedDialog = (isEdit: boolean) => {
  deprecatedDialog.value.isEdit = isEdit;
  deprecatedDialog.value.isShow = true;
  deprecatedDialog.value.formData.deprecated_note = isEdit
    ? basicInfoData.value.deprecated_note ?? ''
    : '';
  setTimeout(() => {
    deprecatedFormRef.value?.clearValidate();
  }, 0);
};

const handleDeprecatedClick = (type: string) => {
  if (!basicInfoData.value.status) return;

  if (type === 'deprecated' && !basicInfoData.value.is_deprecated) {
    openDeprecatedDialog(false);
  }
  else if (type === 'edit' && basicInfoData.value.is_deprecated) {
    openDeprecatedDialog(true);
  }
  else if (type === 'undeprecated' && basicInfoData.value.is_deprecated) {
    popInfoBox({
      isShow: true,
      title: t('确认取消弃用标记？'),
      subTitle: t('去除后，API 文档中的“deprecated”标记将被移除'),
      cancelText: t('取消'),
      onConfirm: async () => {
        basicInfoData.value.is_deprecated = false;
        basicInfoData.value.deprecated_note = '';

        await patchGateway(apigwId.value, buildUpdatePayload(basicInfoData.value));
        syncBasicInfo();
        Message({
          message: t('更新成功'),
          theme: 'success',
          width: 'auto',
        });
      },
    });
  }
};

const handleDeprecatedConfirm = async () => {
  try {
    await deprecatedFormRef.value?.validate();
    deprecatedDialog.value.loading = true;
    const { deprecated_note } = deprecatedDialog.value.formData;

    basicInfoData.value.is_deprecated = true;
    basicInfoData.value.deprecated_note = deprecated_note;

    await patchGateway(apigwId.value, buildUpdatePayload(basicInfoData.value));
    syncBasicInfo();
    Message({
      message: t('更新成功'),
      theme: 'success',
      width: 'auto',
    });
    deprecatedDialog.value.isShow = false;
  }
  finally {
    deprecatedDialog.value.loading = false;
  }
};

const handleOperate = async (type: string) => {
  if (['enable', 'deactivate'].includes(type)) {
    let isReleasing: boolean | undefined;
    try {
      isReleasing = await refreshReleasingStatus();
    }
    catch {
      // 无法确认发布状态时不执行启停，错误由统一 HTTP 层提示。
      return;
    }
    if (isReleasing === undefined) {
      return;
    }
    if (isReleasing) {
      startReleasingStatusPolling();
      Message({
        theme: 'warning',
        message: t('正在发布环境，请稍后再试'),
        width: 'auto',
      });
      return;
    }

    let title = t('确认要启用网关？');
    let subTitle = '';
    if (basicInfoData.value.status > 0) {
      title = t('确认是否停用网关【{name}】？', { name: getGatewayFullName(basicInfoData.value) });
      subTitle = t('网关停用后，网关下所有资源不可访问，请确认是否继续操作？');
    }

    InfoBox({
      title,
      subTitle,
      confirmText: t('确认'),
      onConfirm: () => {
        if (statusChanging.value || !canEditBasicInfo.value || isUnmounted) {
          return;
        }
        handleChangeApigwStatus();
      },
    });
    return;
  }

  if (['edit'].includes(type)) {
    basicInfoDetailData.value = cloneDeep(basicInfoData.value);
    createGatewayShow.value = true;
    return;
  }

  if (['delete'].includes(type)) {
    delApigwDialog.value.isShow = true;
    formRemoveConfirmApigw.value = '';
    return;
  }
};

const handleOpenNav = (url?: string) => {
  if (url) {
    openExternalLink(url, '_blank');
  }
  else {
    Message({
      theme: 'warning',
      message: t('暂无可跳转链接'),
      width: 'auto',
    });
  }
};

const handleDownload = () => {
  const { name, public_key } = basicInfoData.value;
  downloadBlob(new Blob([public_key], { type: 'text/plain' }), `bk_apigw_public_key_${name}.pub`);
};

onUnmounted(() => {
  isUnmounted = true;
});

</script>

<style lang="scss" scoped>
.basic-info-wrapper {
  padding: 24px;
  font-size: var(--ag-font-size-xs);

  .header-info {
    display: flex;
    padding: 24px;
    margin-bottom: 24px;
    background: var(--ag-bg-surface);
    box-shadow: var(--ag-shadow-card);

    &-left {
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
      width: 80px;
      height: 80px;
      background: var(--ag-color-primary-lighter);
      border-radius: var(--ag-radius-lg);

      .name {
        font-size: 40px;
        font-weight: 700;
        color: var(--ag-color-primary);
      }

      &-disabled {
        background: var(--ag-bg-hover);

        .name {
          color: var(--ag-text-disabled);
        }
      }
    }

    &-right {
      display: flex;
      flex: 1;
      align-items: center;
      min-width: 0;
      padding: 0 16px;

      .header-info-main {
        flex: 1;
        min-width: 0;
      }

      .header-info-name {
        display: flex;

        .gateway-name {
          display: flex;
          flex-direction: column;

          .name {
            font-size: var(--ag-font-size-md);
            font-weight: 700;
            line-height: 24px;
            color: var(--ag-text-secondary);
          }

          .gateway-id {
            font-size: var(--ag-font-size-xs);
            line-height: 20px;
            color: var(--ag-text-muted);
          }
        }

        .header-info-tag {
          display: flex;
          margin-left: 8px;
          font-size: var(--ag-font-size-xs);

          .bk-tag {
            margin: 2px 4px 2px 0;
          }

          .website {
            padding: 8px;
            color: var(--ag-color-primary);
            background-color: #edf4ff;
          }

          .enabling {
            color: #14a568;
            background-color: #e4faf0;
          }

          .deactivated {
            color: var(--ag-text-regular);
            background-color: var(--ag-bg-hover);
          }

          .icon-ag-yiqiyong,
          .icon-ag-minus-circle {
            font-size: var(--ag-font-size-base);
          }
        }
      }

      .header-info-description {
        margin-top: 12px;
        margin-bottom: 24px;
        overflow: hidden;
        text-overflow: ellipsis;
        line-height: 26px;
        color: var(--ag-text-primary);
        white-space: nowrap;
      }

      .header-info-button {
        display: flex;
        flex: none;
        align-items: center;
        margin-left: 16px;

        .operate-btn {
          min-width: 88px;
          margin-right: 8px;

          .icon-help {
            margin-right: 2px;
            color: var(--ag-text-disabled);
          }
        }

        .deactivate-btn {
          &:hover {
            color: var(--ag-text-inverse);
            background-color: var(--ag-color-danger-hover);
            border-color: var(--ag-color-danger-hover);
          }

          &.is-disabled:hover {
            color: var(--ag-border-color);
            background-color: #f9fafd;
            border-color: var(--ag-border-color);
          }
        }
      }
    }
  }

  .deprecated-alert {
    margin-bottom: 24px;

    :deep(.bk-alert-wraper) {
      align-items: center;
      padding: 10px 16px;
    }

    .deprecated-alert-content {
      display: flex;
      flex: 1;
      align-items: center;
      min-width: 0;
      line-height: 20px;
    }

    .deprecated-alert-label {
      flex: none;
      margin-right: 8px;
      font-weight: 700;
      color: var(--ag-text-primary);
    }

    .deprecated-alert-note {
      flex: 1;
      min-width: 0;
      color: var(--ag-text-primary);
      word-break: break-all;
    }

    .deprecated-alert-actions {
      display: flex;
      flex: none;
      align-items: center;
      margin-left: 12px;

      .action-btn {
        font-size: var(--ag-font-size-xs);

        & + .action-btn {
          margin-left: 16px;
        }
      }
    }
  }

  .info-panel {
    padding: 12px 24px;
    margin-bottom: 24px;
    background-color: var(--ag-bg-surface);
    box-shadow: var(--ag-shadow-card);

    .panel-header {
      cursor: pointer;
    }

    .panel-header-show {
      transform: rotate(0deg);
      transition: var(--ag-transition-base);
    }

    .panel-header-hide {
      transform: rotate(-90deg);
      transition: var(--ag-transition-base);
    }

    .info-panel-title {
      display: flex;
      align-items: center;
      margin-left: 4px;
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      color: var(--ag-text-primary);

      .area-edit {
        margin-left: 14px;
        color: var(--ag-text-muted);
        cursor: pointer;

        &:hover {
          color: var(--ag-color-primary-hover);
        }
      }
    }

    .info-panel-content {
      max-width: 1060px;
      padding-top: 24px;
      padding-left: 100px;

      .info-panel-item {
        display: flex;
        align-items: center;
        line-height: 32px;

        &.contact {
          align-items: flex-start;
        }

        &.app-codes {
          max-width: 960px;
          overflow: hidden;

          .value {
            min-width: 0;

            span {
              overflow: hidden;
              text-overflow: ellipsis;
              white-space: nowrap;
            }
          }
        }

        .label {
          min-width: 120px;
          color: var(--ag-text-regular);
          text-align: right;
        }

        .value {
          display: flex;
          flex: 1;
          align-items: center;
          margin-left: 8px;
          vertical-align: middle;
          color: var(--ag-text-primary);

          &.contact {
            display: block;

            .sub-description {
              margin-bottom: 6px;
              font-size: var(--ag-font-size-xs);
              line-height: 12px;
              color: var(--ag-text-muted);
            }
          }

          .icon-ag-copy-info,
          .icon-ag-jump {
            padding: 3px;
            margin-left: 3px;
            color: var(--ag-color-primary);
            cursor: pointer;
          }

          .link {
            margin-right: 14px;
          }

          .more-detail {
            color: var(--ag-color-primary);
            cursor: pointer;
          }

          .apigateway-icon {
            font-size: var(--ag-font-size-md);
            color: var(--ag-text-muted);

            &:hover {
              color: var(--ag-color-primary);
              cursor: pointer;
            }

            &.icon-ag-lock-fill1 {
              &:hover {
                color: var(--ag-text-muted);
                cursor: default;
              }
            }
          }

          &.more-tip {
            display: flex;
            align-items: center;

            .icon-ag-info {
              margin-right: 5px;
              color: var(--ag-text-regular);
            }
          }

          &.public-key-content {
            flex: none;
            width: 100%;
            height: 40px;
            margin-left: 0;
            line-height: 40px;
            color: var(--ag-text-regular);
            background-color: var(--ag-bg-page);

            .value-icon-lock {
              width: 40px;
              text-align: center;
              background-color: var(--ag-bg-hover);
              border-radius: var(--ag-radius-sm) 0 0 var(--ag-radius-sm);
            }

            .value-public-key {
              display: flex;
              justify-content: space-between;
              width: calc(100% - 40px);
              padding-right: 12px;
              padding-left: 32px;
            }
          }
        }
      }

      .explain {
        margin-bottom: 14px;
        font-size: var(--ag-font-size-xs);
        color: var(--ag-text-secondary);
      }

      .guide-wrapper {
        border-top: 1px solid var(--ag-border-color);

        .guide-item {
          display: flex;
          height: 42px;
          padding-left: 16px;
          line-height: 42px;
          border-bottom: 1px solid var(--ag-border-color);

          .item-name {
            font-size: var(--ag-font-size-xs);
            font-weight: bold;
            color: var(--ag-text-secondary);
          }

          .item-values {
            display: flex;
            margin-left: 164px;

            .item {
              display: flex;
            }

            .line {
              width: 1px;
              height: 13px;
              margin: 15px 8px 0;
              background-color: var(--ag-border-color-strong);
            }

            .value {
              font-size: var(--ag-font-size-xs);
              color: var(--ag-color-primary);
              cursor: pointer;
            }
          }
        }
      }

      .process-img {
        width: 100%;
        height: auto;
        background: var(--ag-bg-page);
      }
    }
  }
}

.icon-deprecated {
  width: 24px;
  height: 24px;
  line-height: 24px;
  color: var(--ag-text-secondary);
  text-align: center;
  cursor: pointer;
  border-radius: var(--ag-radius-full);

  &:hover {
    background: var(--ag-bg-muted);
  }
}

.bk-dropdown-item.is-disabled {
  color: var(--ag-border-color) !important;
  cursor: not-allowed;
}

.form-item-name {
  :deep(.bk-form-error) {
    position: relative;
  }
}

.warning-more .more-detail {
  color: var(--ag-color-primary);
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

.form-tips {
  :deep(.gateway-del-tips) {
    padding: 3px 4px;
    margin: 0;
    color: #c7254e;
    background-color: rgb(0 0 0 / 4%);
    border-radius: 3px;
  }
}
</style>
