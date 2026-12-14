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
  <Top @retry="handleRetry" />
  <BkResizeLayout
    class="content-resize"
    collapsible
    initial-divide="342px"
  >
    <template #aside>
      <div class="resize-aside">
        <div class="source-title">
          {{ t('资源列表') }}
        </div>
        <BkSelect
          v-model="stage"
          class="stage-select"
          filterable
          :clearable="false"
          :prefix="t('环境')"
        >
          <BkOption
            v-for="item in stageList"
            :id="item.id"
            :key="item.id"
            :name="getItemName(item)"
            :disabled="['unreleased', 'failure'].includes(item?.release?.status)"
          />
        </BkSelect>
        <div class="mt-0 mx-24px mb-16px">
          <BkInput
            v-model="keyword"
            clearable
          />
        </div>
        <BkCollapse
          v-if="resourceGroupLength"
          v-model="activeName"
          class="resource-menu"
        >
          <template v-for="group of resourceGroup">
            <BkCollapsePanel
              v-if="group?.resources?.length"
              :key="group.labelId"
              :name="group.labelName"
            >
              <template #header>
                <div class="resource-menu-header">
                  <AngleUpFill
                    class="menu-header-icon"
                    :class="[!activeName?.includes(group.labelName) ? 'fold' : '']"
                  />
                  <div class="resource-menu-title">
                    {{ group.labelName }}
                  </div>
                </div>
              </template>

              <template #content>
                <div>
                  <ul class="component-list">
                    <li
                      v-for="component of group.resources"
                      :key="component.id"
                      :class="{ 'active': curResource?.id === component.id }"
                      @click="openResource(component)"
                    >
                      <div>
                        <div class="flex">
                          <p
                            v-bk-xss-html="hightlight(component.name)"
                            class="min-w-10px name"
                            :title="component.name"
                          />
                          <BkTag
                            v-if="component?.kind === 'ai'"
                            theme="info"
                            class="ml-6px"
                          >
                            {{ t('模型代理 API') }}
                          </BkTag>
                        </div>
                      </div>
                      <p
                        v-bk-xss-html="hightlight(component.description || '') || t('暂无描述')"
                        class="label"
                        :title="component.description || undefined"
                      />
                    </li>
                  </ul>
                </div>
              </template>
            </BkCollapsePanel>
          </template>
        </BkCollapse>
        <template v-else-if="keyword">
          <AgTableEmpty
            empty-type="search-empty"
            @clear-filter="keyword = ''"
          />
        </template>
      </div>
    </template>
    <template #main>
      <div
        v-show="resourceGroupLength && curResource"
        class="resize-main"
      >
        <div
          ref="tabContainerRef"
          class="resource-tab"
        >
          <div
            class="resource-list"
          >
            <div
              v-for="resource in resourceTabs"
              :key="resource?.id"
              class="name"
              :class="{ 'active': curResource?.id === resource?.id }"
              :style="{ flex: `0 0 ${tabWidth}`, width: tabWidth }"
              @click="activateResource(resource)"
            >
              <span
                :title="resource?.name"
                class="tab-text"
              >{{ resource?.name }}</span>
              <AgIcon
                name="icon-close"
                class="icon-close"
                size="16"
                @click.stop="handleCloseTab(resource)"
              />
            </div>
          </div>
          <div class="tools">
            <BkSelect
              v-model="selectedResourceId"
              class="bk-select"
              :placeholder="t('搜索')"
              :popover-min-width="188"
              :input-search="false"
              filterable
              @change="handleAddResource"
            >
              <template #trigger>
                <AgIcon
                  name="add-small"
                  size="24"
                  class="tool"
                />
              </template>
              <template v-for="group in resourceGroup">
                <BkOptionGroup
                  v-if="group?.resources?.length"
                  :key="group.labelId"
                  :label="group.labelName"
                  collapsible
                >
                  <BkOption
                    v-for="component in group.resources"
                    :id="component.id"
                    :key="component.id"
                    :name="component.name"
                  />
                </BkOptionGroup>
              </template>
            </BkSelect>

            <BkDropdown>
              <AgIcon
                name="gengduo"
                size="24"
                class="tool"
              />
              <template #content>
                <BkDropdownMenu>
                  <BkDropdownItem
                    v-for="item in dropdownList"
                    :key="item.id"
                    @click="handleResourceClose(item.id)"
                  >
                    {{ item.name }}
                  </BkDropdownItem>
                </BkDropdownMenu>
              </template>
            </BkDropdown>
          </div>
        </div>
        <div class="request-setting-title">
          <div
            class="request-source-name"
            @click="isSpread = !isSpread"
          >
            <RightShape
              class="request-source-icon"
              :class="[isSpread ? 'switch' : '']"
            />
            <span class="source-title">{{ curResource?.name }}</span>
            <span class="source-subtitle">（ {{ curResource?.description }} ）</span>
            <BkTag
              v-if="curResource?.kind === 'ai'"
              theme="info"
            >
              {{ t('模型代理 API') }}
            </BkTag>
          </div>
          <div
            class="request-setting-content"
            :class="{'anim-hidden': !isSpread}"
          >
            <div v-show="isSpread">
              <div class="request-setting-item top-flush">
                <div class="request-setting-label">
                  {{ t('应用认证') }}：
                </div>
                <div class="request-setting-main">
                  <span>
                    ({{ isDefaultAppAuth ? t('默认测试应用') : t('自定义应用') }})
                    bk_app_code：{{ isDefaultAppAuth ? testAppCode : formData.authorization.bk_app_code }}；
                    bk_app_secret：{{ isDefaultAppAuth ? '******' : formData.authorization.bk_app_secret }}
                  </span>
                  <BkPopConfirm
                    width="470"
                    trigger="click"
                    @confirm="saveAppAuthEdit"
                    @cancel="cancelAppAuthEdit"
                  >
                    <EditLine
                      class="edit-auth"
                      @click="handleEditAppAuth"
                    />

                    <template #content>
                      <div class="edit-user-auth">
                        <div class="title">
                          {{ t('应用认证') }}<span>*</span>
                        </div>
                        <BkRadioGroup
                          v-model="appAuthorization.appAuth"
                          class="mb-16px"
                        >
                          <BkRadioButton label="use_test_app">
                            {{ t('默认测试应用') }}
                          </BkRadioButton>
                          <BkRadioButton label="use_custom_app">
                            {{ t('自定义应用') }}
                          </BkRadioButton>
                        </BkRadioGroup>
                        <template v-if="appAuthorization.appAuth === 'use_test_app'">
                          <BkInput
                            class="auth-value"
                            prefix="bk_app_code"
                            :value="testAppCode"
                            disabled
                          />
                          <BkInput
                            class="auth-value"
                            prefix="bk_app_secret"
                            value="******"
                            disabled
                          />
                        </template>
                        <template v-else>
                          <BkInput
                            v-model="appAuthorization.bk_app_code"
                            class="auth-value"
                            prefix="bk_app_code"
                            :placeholder="t('请输入蓝鲸应用 ID')"
                          />
                          <BkInput
                            v-model="appAuthorization.bk_app_secret"
                            class="auth-value"
                            prefix="bk_app_secret"
                            :placeholder="t('请输入蓝鲸应用密钥')"
                          />
                        </template>
                        <div class="edit-user-tips">
                          <InfoLine class="icon" />
                          <span class="tips">{{ t('默认测试应用，网关自动为其短期授权；自定义应用，需主动为应用授权资源访问权限') }}</span>
                        </div>
                      </div>
                    </template>
                  </BkPopConfirm>
                </div>
              </div>
              <div
                v-if="curResource?.verified_user_required"
                class="request-setting-item top-flush"
              >
                <div class="request-setting-label">
                  {{ t('用户认证') }}：
                </div>
                <div class="request-setting-main">
                  <span>{{ userAuthSummary }}</span>
                  <BkPopConfirm
                    width="480"
                    trigger="click"
                    placement="bottom"
                    @confirm="saveUserAuthEdit"
                    @cancel="cancelUserAuthEdit"
                  >
                    <EditLine
                      class="edit-auth"
                      @click="handleEditUserAuth"
                    />

                    <template #content>
                      <div class="edit-user-auth">
                        <div class="title">
                          {{ t('用户认证') }}<span>*</span>
                        </div>
                        <BkRadioGroup
                          v-model="userAuth.userAuthType"
                          class="mb-16px"
                        >
                          <BkRadioButton label="use_cookies">
                            {{ t('当前登录用户') }}
                          </BkRadioButton>
                          <BkRadioButton label="ticket">
                            {{ t('登录态票据') }}
                          </BkRadioButton>
                          <BkRadioButton label="access_token">
                            access_token
                          </BkRadioButton>
                          <BkRadioButton label="personal_token">
                            {{ t('个人令牌') }}
                          </BkRadioButton>
                        </BkRadioGroup>
                        <!-- 当前登录用户 -->
                        <template v-if="userAuth.userAuthType === 'use_cookies'">
                          <BkInput
                            class="auth-value"
                            :prefix="authField"
                            value="******"
                            disabled
                          />
                        </template>
                        <!-- 登录态票据 -->
                        <BkInput
                          v-else-if="userAuth.userAuthType === 'ticket'"
                          v-model="userAuth.ticketValue"
                          class="auth-value"
                          :prefix="authField"
                          :placeholder="t('请输入 Cookies 中，字段 {name} 的值', { name: authField })"
                        />
                        <!-- access_token -->
                        <BkInput
                          v-else-if="userAuth.userAuthType === 'access_token'"
                          v-model="userAuth.accessToken"
                          class="auth-value"
                          type="password"
                          prefix="access_token"
                          :placeholder="t('请输入 access_token')"
                        />
                        <!-- 个人令牌 -->
                        <BkInput
                          v-else
                          v-model="userAuth.personalToken"
                          class="auth-value"
                          type="password"
                          :placeholder="t('请输入个人令牌')"
                        >
                          <template #prefix>
                            <div class="personal-token-prefix">
                              <span class="key">Authorization</span>
                              <span class="pl-8px color-#979ba5">Bearer</span>
                            </div>
                          </template>
                        </BkInput>

                        <BkAlert
                          v-if="userAuthTips"
                          class="user-auth-alert"
                          theme="info"
                          :title="userAuthTips"
                        />
                      </div>
                    </template>
                  </BkPopConfirm>
                </div>
              </div>
            </div>

            <div class="request-setting-item request-source-path">
              <div class="request-setting-label path-title">
                {{ t('请求路径') }}：
              </div>
              <div class="request-setting-main source-path">
                <div class="request-path-box">
                  <BkTag
                    theme="success"
                    class="h-16px lh-16px"
                  >
                    {{ curResource?.method }}
                  </BkTag>
                  <span class="text-12px color-#313238">{{ curResource?.path }}</span>
                </div>
                <BkButton
                  class="w-88px"
                  theme="primary"
                  :loading="isLoading"
                  :disabled="!payloadType || isLoading"
                  @click.stop="handleSend"
                >
                  {{ t('发送') }}
                </BkButton>
                <BkButton
                  class="ml-8px w-88px"
                  @click="viewDoc"
                >
                  {{ t('查看文档') }}
                </BkButton>
              </div>
            </div>
          </div>
        </div>

        <BkResizeLayout
          initial-divide="52px"
          :border="false"
          :min="52"
          placement="bottom"
          class="request-resize h-full overflow-hidden"
        >
          <template #aside>
            <div class="h-full bg-#fff">
              <ResponseContent
                ref="responseContentRef"
                :res="response"
                @response-fold="handleResponseFold"
                @response-unfold="handleResponseUnfold"
              />
            </div>
          </template>
          <template #main>
            <div
              class="request-payload"
              :class="{ 'payload-content-height': tab !== 'Body' }"
            >
              <RequestPayload
                ref="requestPayloadRef"
                :schema="payloadType"
                :tab="tab"
                @active-change="handlePayloadActiveChange"
              />
            </div>
          </template>
        </BkResizeLayout>
      </div>

      <div
        v-show="!resourceGroupLength || !curResource"
        class="exception-part"
      >
        <BkException
          class="justify-center h-full"
          :description="t('暂无数据')"
          scene="part"
          type="empty"
        />
      </div>
    </template>
  </BkResizeLayout>

  <!-- 查看文档侧栏 -->
  <AgSideslider v-model="isShowDoc">
    <template #header>
      <div class="custom-side-header">
        <div class="title">
          {{ t('查看文档详情') }}
        </div>
        <span />
        <div class="subtitle">
          {{ curResource?.name }}
        </div>

        <div class="action-btns">
          <Share
            v-show="curResource?.is_public"
            class="action-share"
            @click="() => openTab(curResource?.name)"
          />
          <CloseLine
            class="action-close"
            @click="isShowDoc = false"
          />
        </div>
      </div>
    </template>
    <template #default>
      <div>
        <Doc
          ref="docContentRef"
          :stage-name="getStageName"
          :stage-id="stage"
          :resource-name="curResource?.name"
        />
      </div>
    </template>
  </AgSideslider>
</template>

<script lang="ts" setup>
import { openExternalLink } from '@/utils/safe-open';
import { escapeRegExp } from 'lodash-es';
import {
  AngleUpFill,
  CloseLine,
  EditLine,
  InfoLine,
  RightShape,
  Share,
} from 'bkui-vue/lib/icon';
import { Message } from 'bkui-vue';
import Top from '@/views/online-debugging/components/Top.vue';
import RequestPayload from '@/views/online-debugging/components/RequestPayload.vue';
import ResponseContent from '@/views/online-debugging/components/ResponseContent.vue';
import Doc from '@/views/online-debugging/components/Doc.vue';
import AgTableEmpty from '@/components/base/ag-table-empty/Index.vue';
import AgSideslider from '@/components/base/ag-sideslider/Index.vue';
import { kvRowsToObject, objectToKvRows } from '@/views/online-debugging/utils';
import { useEnv } from '@/stores/useEnv';
import { useGateway } from '@/stores/useGateway';
import { getResourceDebugKey, useOnlineDebugging } from './use-online-debugging';
import { getReleasedResourceSchema, getReleasedStageResources } from '@/services/source/gateway/release';
import { createApiTest } from '@/services/source/gateway/api-test';
import type {
  IAPITestAuthorization,
  IAPITestInputSLZ,
  IAPITestOutput,
} from '@/services/types/gateway/api-test.ts';
import type { IResourceListOutput } from '@/services/types/gateway/release.ts';
import { getStageList } from '@/services/source/gateway/stage';
import type { IExtractApiReturn } from '@/services/types/utils.ts';
import AgIcon from '@/components/base/ag-icon/Index.vue';
import type {
  IDebugPayloadSchema,
  IPayloadRowInput,
  IRequestRecordRow,
  ResourceDebugKey,
} from '@/views/online-debugging/types';

type IStageItem = IExtractApiReturn<typeof getStageList>[number];

interface IResourceGroup {
  labelId: number | string
  labelName: string
  resources: IResourceListOutput[]
}

interface ISelectedResource {
  key: ResourceDebugKey
  gatewayId: number
  stageId: number
  resource: IResourceListOutput
}

interface IResourceTabSnapshot {
  gatewayId: number
  resourceIds: number[]
  activeResourceId: number
}

interface IProps { gatewayId?: number }

const { gatewayId = 0 } = defineProps<IProps>();

const { t } = useI18n();
const gatewayStore = useGateway();
const resourceDebuggingStore = useOnlineDebugging();
const router = useRouter();
const route = useRoute();
const envStore = useEnv();

const keyword = ref('');
const isSpread = ref<boolean>(true);
const apigwId = computed(() => Number(gatewayId));
const stage = shallowRef<number>();
const stageList = shallowRef<IStageItem[]>([]);
const activeName = ref<string[]>([]);
const testAppCode = ref(envStore.env.BK_DEFAULT_TEST_APP_CODE || 'bk_apigw_test');
const originResourceGroup = shallowRef<Record<string, IResourceGroup>>({});
const selectedResource = shallowRef<ISelectedResource>();
const curResource = computed(() => selectedResource.value?.resource);
const resourceSettings = computed(() => {
  const selected = selectedResource.value;
  return selected && resourceDebuggingStore.getResourceSettings(selected.key);
});
const isLoading = computed(() => resourceSettings.value?.requestId !== undefined);
const response = computed(() => resourceSettings.value?.response);
const defaultValue = {
  formData: {
    path: '',
    method: '',
    subpath: '',
    appAuth: 'use_test_app',
    authorization: {
      bk_app_code: '',
      bk_app_secret: '',
      bk_ticket: '',
      bk_token: '',
    },
    params: {
      path: {} as Record<string, string>,
      query: {} as Record<string, string>,
    },
    headers: {} as Record<string, string>,
    // 用户认证：use_cookies | ticket | access_token | personal_token
    userAuthType: 'use_cookies',
    userAuthValue: '',
  },
};
const formData = ref({ ...defaultValue.formData });
const isShowDoc = ref(false);
const requestPayloadRef = useTemplateRef('requestPayloadRef');
const responseContentRef = useTemplateRef('responseContentRef');
const payloadType = shallowRef<IDebugPayloadSchema>();
const tab = ref('Params');
const docContentRef = useTemplateRef('docContentRef');

// 编辑应用认证
const appAuthorization = reactive({
  isEdit: false,
  appAuth: 'use_test_app',
  bk_app_code: '',
  bk_app_secret: '',
});
// 编辑用户认证
const userAuth = reactive({
  isEdit: false,
  userAuthType: 'use_cookies',
  ticketValue: '',
  accessToken: '',
  personalToken: '',
});
const resourceTabs = ref<IResourceListOutput[]>([]);
let tabSnapshot: IResourceTabSnapshot | undefined;
const autoSelectFirstResource = ref(true);
const dropdownList = ref([
  {
    name: t('关闭全部标签页'),
    id: 'close_all',
  },
  {
    name: t('关闭当前标签页'),
    id: 'close_current',
  },
  {
    name: t('关闭其他标签页'),
    id: 'close_others',
  },
]);
const selectedResourceId = ref<number | string>('');
const tabContainerRef = useTemplateRef<HTMLElement>('tabContainerRef');
const containerWidth = ref(0);
const toolsWidth = ref(0);

const authField = computed(() => envStore.env.EDITION === 'te' ? 'bk_ticket' : 'bk_token');

// 用户认证方式收起后的摘要
const userAuthSummary = computed(() => {
  const { userAuthType, userAuthValue } = formData.value;
  switch (userAuthType) {
    case 'ticket':
      return userAuthValue
        ? `（${t('登录态票据')}）${authField.value}：******`
        : `（${t('登录态票据')}）${t('未配置')}`;
    case 'access_token':
      return userAuthValue
        ? '（access_token）******'
        : `（access_token）${t('未配置')}`;
    case 'personal_token':
      return userAuthValue
        ? `（${t('个人令牌')}）Bearer ******`
        : `（${t('个人令牌')}）${t('未配置')}`;
    default:
      return t('当前登录用户（自动读取 Cookie）');
  }
});

// 各认证方式的说明，个人令牌不展示请求头示例
const userAuthTips = computed(() => {
  const field = authField.value;
  switch (userAuth.userAuthType) {
    case 'use_cookies':
      return `${t('从 Cookie 中获取当前登录用户的票据（{name}）。', { name: field })}${t('请求头示例')}：X-Bkapi-Authorization: {"${field}":"<Cookie ${field}>"}`;
    case 'ticket':
      return `${t('将自定义票据写入请求头 X-Bkapi-Authorization，与应用认证一起传递。')}${t('请求头示例')}：X-Bkapi-Authorization: {"${field}":"<自定义 ${field}>"}`;
    case 'access_token':
      return `${t('请求头示例')}：X-Bkapi-Authorization: {"access_token":"YOUR_ACCESS_TOKEN"}`;
    default:
      return '';
  }
});

const availableTabWidth = computed(() => {
  const width = containerWidth.value - toolsWidth.value;
  return width > 0 ? width : 0;
});

const TAB_MIN_WIDTH = 100;
const TAB_MAX_WIDTH = 168;

const tabWidth = computed(() => {
  if (!availableTabWidth.value || resourceTabs.value.length === 0) {
    return `${TAB_MIN_WIDTH}px`;
  }
  const width = availableTabWidth.value / resourceTabs.value.length;
  const finalWidth = Math.min(TAB_MAX_WIDTH, Math.max(TAB_MIN_WIDTH, width));
  return `${finalWidth}px`;
});

const willExceedMinWidth = (addCount = 1) => {
  if (!availableTabWidth.value) return false;
  const finalCount = resourceTabs.value.length + addCount;
  if (finalCount === 0) return false;
  return availableTabWidth.value / finalCount < TAB_MIN_WIDTH;
};

const showTabLimitMessage = () => {
  Message({
    theme: 'warning',
    message: t('已达到页签数量上限，请先删除部分页签再创建新的页签'),
  });
};

let tabResizeObserver: ResizeObserver | null = null;
let toolsResizeObserver: ResizeObserver | null = null;

const updateToolsWidth = (el: HTMLElement) => {
  const style = getComputedStyle(el);
  const marginLeft = parseFloat(style.marginLeft) || 0;
  const marginRight = parseFloat(style.marginRight) || 0;
  toolsWidth.value = el.getBoundingClientRect().width + marginLeft + marginRight;
};

const updateTabContainerWidth = (entry: ResizeObserverEntry) => {
  containerWidth.value = entry.contentRect.width;

  const toolsEl = tabContainerRef.value?.querySelector<HTMLElement>('.tools');
  if (toolsEl) {
    updateToolsWidth(toolsEl);
  }
  else {
    toolsWidth.value = 0;
  }
};

onMounted(() => {
  if (!tabContainerRef.value) return;

  tabResizeObserver = new ResizeObserver((entries) => {
    for (const entry of entries) {
      updateTabContainerWidth(entry);
    }
  });
  tabResizeObserver.observe(tabContainerRef.value);

  const toolsEl = tabContainerRef.value.querySelector<HTMLElement>('.tools');
  if (toolsEl) {
    toolsResizeObserver = new ResizeObserver((entries) => {
      for (const entry of entries) {
        updateToolsWidth(entry.target as HTMLElement);
      }
    });
    toolsResizeObserver.observe(toolsEl);
  }
});

onBeforeUnmount(() => {
  saveActiveDraft();
  selectedResource.value = undefined;
  tabResizeObserver?.disconnect();
  toolsResizeObserver?.disconnect();
});

const isDefaultAppAuth = computed(() => formData.value.appAuth === 'use_test_app');

const getStageName = computed(() => {
  if (!stage.value) return '';
  const target = stageList.value?.find(item => item.id === stage.value);
  return target?.name;
});

const curGroup = computed(() => {
  for (const key of Object.keys(originResourceGroup.value)) {
    const cur = originResourceGroup.value[key];
    const match = cur?.resources?.some(item => item.id === curResource.value?.id);
    if (match) {
      return cur;
    }
  }
  return null;
});

const resourceGroup = computed(() => {
  const group: Record<string, IResourceGroup> = {};
  let keys = Object.keys(originResourceGroup.value).sort();

  if (keys.includes(t('默认'))) {
    const list = keys.filter(item => item !== t('默认'));
    keys = [t('默认'), ...list];
  }
  for (const key of keys) {
    let resources: IResourceListOutput[] = [];
    const item = originResourceGroup.value[key];
    if (!keyword.value) {
      resources = item?.resources || [];
    }
    else {
      item?.resources?.forEach((resource) => {
        if ((resource.name || '').indexOf(keyword.value) > -1
          || (resource.description || '').indexOf(keyword.value) > -1) {
          resources.push(resource);
        }
      });
    }

    if (resources.length) {
      group[key] = {
        labelId: item.labelId,
        labelName: item.labelName,
        resources,
      };
    }
  }

  return group;
});

const resourceGroupLength = computed(() => {
  return Object.keys(resourceGroup.value)?.length;
});

watch(
  () => keyword.value,
  (val: string) => {
    const keys = Object.keys(resourceGroup.value);
    if (val) {
      activeName.value = keys;
    }
    else if (curGroup.value) {
      activeName.value = [curGroup.value?.labelName];
    }
    else {
      activeName.value = keys[0] ? [keys[0]] : [];
    }
  },
);

watch(
  () => curResource.value,
  (resource) => {
    if (resource?.method && ['POST', 'PUT'].includes(resource.method)) {
      tab.value = 'Body';
    }
    else {
      tab.value = 'Params';
    }
  },
);

watch(isShowDoc, () => {
  if (isShowDoc.value) {
    nextTick(() => {
      docContentRef.value?.init();
    });
  }
});

const handlePayloadActiveChange = (value: string) => {
  tab.value = value;
};

const groupResources = (resources: IResourceListOutput[]) => {
  const groups = new Map<string, IResourceGroup>();
  resources.forEach((resource) => {
    const labels = resource.labels?.length
      ? resource.labels
      : [{
        id: 'default',
        name: t('默认'),
      }];
    labels.forEach((label) => {
      const labelName = typeof label === 'string' ? label : label.name;
      const labelId = typeof label === 'string' ? label : label.id;
      const group = groups.get(labelName) ?? {
        labelId,
        labelName,
        resources: [],
      };
      group.resources.push(resource);
      groups.set(labelName, group);
    });
  });
  return Object.fromEntries(groups);
};

const getItemName = (item: IStageItem) => {
  if (!['unreleased', 'failure'].includes(item?.release?.status)) {
    return item.name;
  }
  if (item?.release?.status === 'unreleased') {
    return `${item.name} （未发布）`;
  }
  if (item?.release?.status === 'failure' && !item?.resource_version?.version) {
    return `${item.name} （发布失败）`;
  }
  else {
    return item.name;
  }
};

const isCurrentSelection = (selected: ISelectedResource) =>
  selectedResource.value === selected
  && apigwId.value === selected.gatewayId
  && stage.value === selected.stageId;

const loadResourcePayload = async (selected: ISelectedResource) => {
  const { gatewayId, stageId, resource } = selected;
  const schema = await getReleasedResourceSchema(gatewayId, stageId, resource.id).catch((error: unknown) => {
    console.log(error);
    return undefined;
  });

  if (!isCurrentSelection(selected)) return;

  const parameters = schema?.parameter_schema ?? [];
  payloadType.value = {
    rawPayload: { text: JSON.stringify(schema?.body_example ?? {}, null, 2) },
    queryPayload: parameters.filter(item => item.in === 'query'),
    pathPayload: parameters.filter(item => item.in === 'path'),
    headersPayload: parameters.filter(item => item.in === 'header'),
    priorityPath: getPathParameters(resource.path),
  };
};

const getPathParameters = (path: string) => {
  const parameters: IPayloadRowInput[] = [];
  for (const match of path.matchAll(/\{([^}]+)\}/g)) {
    parameters.push({
      name: match[1],
      in: 'path',
      required: true,
      schema: { type: 'string' },
    });
  }
  return parameters;
};

const hightlight = (value: string) => {
  if (keyword.value) {
    return value.replace(new RegExp(`(${escapeRegExp(keyword.value)})`), '<em class="ag-keyword">$1</em>');
  }
  return value;
};

watch(apigwId, async (id, _, onCleanup) => {
  let active = true;
  onCleanup(() => {
    active = false;
  });
  stage.value = undefined;
  stageList.value = [];
  if (!id) return;

  try {
    const stages = await getStageList(id);
    if (active) stageList.value = stages ?? [];
  }
  catch (error) {
    console.log(error);
  }
}, { immediate: true });

const setAsideHeight = (height: number) => {
  const aside = document.querySelector<HTMLElement>('.request-resize .bk-resize-layout-aside');

  if (aside) {
    aside.style.height = `${height}px`;
  }
};

const handleResponseFold = () => {
  setAsideHeight(52);
};

const handleResponseUnfold = () => {
  setAsideHeight(400);
};

const saveActiveDraft = () => {
  const selected = selectedResource.value;
  const schema = payloadType.value;
  if (!selected || !schema) return;

  const payload = requestPayloadRef.value?.getData(schema);
  if (!payload) return;

  resourceDebuggingStore.saveDraft(selected.key, {
    rawPayload: { text: payload.body?.raw ?? schema.rawPayload?.text ?? '{}' },
    headersPayload: payload.headers ?? schema.headersPayload,
    pathPayload: payload.params?.path ?? (schema.priorityPath?.length ? schema.priorityPath : schema.pathPayload),
    queryPayload: payload.params?.query ?? schema.queryPayload,
  });
};

const resetSelection = () => {
  selectedResource.value = undefined;
  payloadType.value = undefined;
  isShowDoc.value = false;
};

const activateResource = (resource: IResourceListOutput, draft?: IDebugPayloadSchema) => {
  const stageId = stage.value;
  if (!stageId) return;

  const key = getResourceDebugKey(apigwId.value, stageId, resource.id);
  if (selectedResource.value?.key === key && !draft) return;

  saveActiveDraft();
  if (draft) {
    // 回填历史草稿时作废该资源此前的响应回写。
    resourceDebuggingStore.clearResource(key);
  }

  const selected = {
    key,
    gatewayId: apigwId.value,
    stageId,
    resource,
  };
  selectedResource.value = selected;
  autoSelectFirstResource.value = false;
  payloadType.value = draft ?? resourceDebuggingStore.getResourceSettings(key)?.draft;
  if (!payloadType.value) void loadResourcePayload(selected);

  const groupName = curGroup.value?.labelName;
  if (groupName && !activeName.value.includes(groupName)) {
    activeName.value.push(groupName);
  }
};

const openResource = (resource: IResourceListOutput, draft?: IDebugPayloadSchema) => {
  if (!resourceTabs.value.some(tab => tab.id === resource.id)) {
    if (willExceedMinWidth(1)) {
      showTabLimitMessage();
      return;
    }
    resourceTabs.value.push(resource);
  }
  activateResource(resource, draft);
};

const clearTabCache = (selected: ISelectedResource, tabs: IResourceListOutput[]) => {
  tabs.forEach(({ id }) => {
    resourceDebuggingStore.clearResource(getResourceDebugKey(selected.gatewayId, selected.stageId, id));
  });
};

const handleCloseTab = (resource: IResourceListOutput) => {
  const selected = selectedResource.value;
  const index = resourceTabs.value.findIndex(tab => tab.id === resource.id);
  if (!selected || index === -1) return;

  clearTabCache(selected, [resource]);
  resourceTabs.value.splice(index, 1);
  if (selected.resource.id !== resource.id) return;

  resetSelection();
  const nextResource = resourceTabs.value[Math.max(0, index - 1)];
  if (nextResource) activateResource(nextResource);
};

const handleResourceClose = (type: string) => {
  const selected = selectedResource.value;
  if (!selected) return;

  switch (type) {
    case 'close_all':
      clearTabCache(selected, resourceTabs.value);
      resourceTabs.value = [];
      activeName.value = [];
      resetSelection();
      break;
    case 'close_current':
      handleCloseTab(selected.resource);
      break;
    case 'close_others':
      clearTabCache(selected, resourceTabs.value.filter(tab => tab.id !== selected.resource.id));
      resourceTabs.value = [selected.resource];
      break;
  }
};

const handleAddResource = () => {
  if (!selectedResourceId.value) return;

  const resource = Object.values(resourceGroup.value)
    .flatMap(group => group.resources)
    .find(item => item.id === selectedResourceId.value);
  if (resource) openResource(resource);
  selectedResourceId.value = '';
};

const handleEditAppAuth = () => {
  appAuthorization.bk_app_code = formData.value.authorization.bk_app_code;
  appAuthorization.bk_app_secret = formData.value.authorization.bk_app_secret;
  appAuthorization.appAuth = formData.value.appAuth;
  appAuthorization.isEdit = true;
};

const saveAppAuthEdit = () => {
  if (appAuthorization.appAuth === 'use_test_app') {
    formData.value.authorization.bk_app_code = '';
    formData.value.authorization.bk_app_secret = '';
  }
  else {
    formData.value.authorization.bk_app_code = appAuthorization.bk_app_code;
    formData.value.authorization.bk_app_secret = appAuthorization.bk_app_secret;
  }

  formData.value.appAuth = appAuthorization.appAuth;
  appAuthorization.isEdit = false;
};

const cancelAppAuthEdit = () => {
  appAuthorization.isEdit = false;
};

const handleEditUserAuth = () => {
  const { userAuthType, userAuthValue } = formData.value;
  userAuth.userAuthType = userAuthType || 'use_cookies';
  userAuth.ticketValue = userAuth.userAuthType === 'ticket' ? userAuthValue : '';
  userAuth.accessToken = userAuth.userAuthType === 'access_token' ? userAuthValue : '';
  userAuth.personalToken = userAuth.userAuthType === 'personal_token' ? userAuthValue : '';
  userAuth.isEdit = true;
};

const saveUserAuthEdit = () => {
  const modeValues: Record<string, string> = {
    use_cookies: '',
    ticket: userAuth.ticketValue,
    access_token: userAuth.accessToken,
    personal_token: userAuth.personalToken,
  };

  formData.value.userAuthType = userAuth.userAuthType;
  formData.value.userAuthValue = modeValues[userAuth.userAuthType] ?? '';
  userAuth.isEdit = false;
};

const cancelUserAuthEdit = () => {
  userAuth.isEdit = false;
};

const checkFormData = (data: IAPITestInputSLZ & { authorization: IAPITestAuthorization }) => {
  const pathValues = Object.values(data.path_params);
  const pathKeys = Object.keys(data.path_params);
  const codeReg = /^[a-z][a-z0-9-_]+$/;
  if (pathKeys?.length && pathValues.some(val => !val?.length)) {
    Message({
      theme: 'error',
      message: t('请输入完整的路径参数'),
    });
    return false;
  }
  if (data.authorization.bk_app_code && !codeReg.test(data.authorization.bk_app_code)) {
    Message({
      theme: 'error',
      delay: 5000,
      message: t('应用 ID 格式不正确，只能包含：小写字母、数字、连字符(-)、下划线(_)，首字母必须是字母'),
    });
    return false;
  }

  return true;
};

const formatPayload = (selected: ISelectedResource, schema: IDebugPayloadSchema) => {
  const payload = requestPayloadRef.value?.getData(schema);
  if (!payload) return false;
  const { headers = [] } = payload;
  const { path = [], query = [] } = payload.params ?? {};
  const { raw = '' } = payload.body ?? {};

  const { resource, stageId } = selected;
  if (!resource.method) return false;
  const { userAuthType } = formData.value;
  const userAuthValue = (formData.value.userAuthValue || '').trim();
  const useCookiesAuth = (userAuthType || 'use_cookies') === 'use_cookies';
  const data = {
    stage_id: stageId,
    resource_id: resource.id,
    method: resource.method,
    query_params: kvRowsToObject(query),
    path_params: kvRowsToObject(path),
    headers: kvRowsToObject(headers),
    body: raw,
    // 资源未开启用户认证时，不携带 Cookie 认证信息
    use_user_from_cookies: Boolean(resource.verified_user_required) && useCookiesAuth,
    use_test_app: isDefaultAppAuth.value,
    authorization: { ...formData.value?.authorization },
  } satisfies IAPITestInputSLZ;

  // 默认应用认证数据过滤
  if (isDefaultAppAuth.value) {
    data.authorization.bk_app_secret = '';
    data.authorization.bk_app_code = '';
  }

  if (userAuthType === 'ticket' && userAuthValue) {
    // 登录态票据
    data.authorization[authField.value] = userAuthValue;
  }
  else if (userAuthType === 'access_token' && userAuthValue) {
    // access_token
    data.headers['X-Bkapi-Authorization'] = JSON.stringify({ access_token: userAuthValue });
  }
  else if (userAuthType === 'personal_token' && userAuthValue) {
    // 个人令牌
    data.headers.Authorization = `Bearer ${userAuthValue}`;
  }

  if (checkFormData(data)) {
    return data;
  }
  return false;
};

const handleSend = async () => {
  const selected = selectedResource.value;
  const schema = payloadType.value;
  if (!selected || !schema || !isCurrentSelection(selected)) return;

  const requestId = resourceDebuggingStore.startRequest(selected.key);
  if (requestId === undefined) return;

  let result: IAPITestOutput | undefined;
  try {
    const isValid = await requestPayloadRef.value?.validate();
    if (!isValid || !isCurrentSelection(selected)) return;

    const data = formatPayload(selected, schema);
    if (data) result = await createApiTest(selected.gatewayId, data);
  }
  catch (e) {
    console.log(e);
  }
  finally {
    resourceDebuggingStore.finishRequest(selected.key, requestId, result);
  }
};

const viewDoc = (e: Event) => {
  e?.stopPropagation();
  isShowDoc.value = true;
};

const openTab = (name?: string) => {
  if (!name) {
    return;
  }
  const routeData = router.resolve({
    name: 'ApiDocDetail',
    params: {
      curTab: 'gateway',
      targetName: gatewayStore.currentGateway?.name,
      componentName: name,
    },
  });
  openExternalLink(routeData.href, '_blank');
};

const handleRetry = (row: IRequestRecordRow) => {
  const groups = row.gateway_id === apigwId.value ? Object.values(originResourceGroup.value) : [];
  const resource = groups.flatMap(group => group.resources).find(item => item.name === row.resource_name);
  if (!resource) {
    Message({
      theme: 'warning',
      message: t('当前环境找不到该资源，无法重试'),
    });
    return;
  }

  const { path_params, query_params, headers, body } = row.request;
  openResource(resource, {
    pathPayload: objectToKvRows(path_params),
    queryPayload: objectToKvRows(query_params),
    headersPayload: objectToKvRows(headers),
    rawPayload: { text: body ?? '{}' },
  });
};

watch(
  [stageList, () => route.query.stage_id],
  ([stages, requestedStageId]) => {
    if (!stages.length || route.name !== 'OnlineDebugging' || Number(route.params.id) !== apigwId.value) return;

    const requestedStage = stages.find(item => item.id === Number(requestedStageId));
    if (requestedStage) {
      stage.value = requestedStage.id;
    }
    else if (!stage.value) {
      const publishedStage = stages.find(item => item.release?.status === 'success' || item.resource_version?.version);
      stage.value = (publishedStage ?? stages[0]).id;
    }

    if (requestedStageId) {
      const query = { ...route.query };
      delete query.stage_id;
      void router.replace({
        path: route.path,
        query,
        hash: route.hash,
      });
    }
  },
);

watch(stage, async (stageId, _, onCleanup) => {
  let active = true;
  onCleanup(() => {
    active = false;
  });

  const previous = selectedResource.value;
  // 加载期间可能再次切换环境，保留清空界面前的页签和选中资源。
  if (previous) {
    tabSnapshot = {
      gatewayId: previous.gatewayId,
      resourceIds: resourceTabs.value.map(({ id }) => id),
      activeResourceId: previous.resource.id,
    };
  }

  saveActiveDraft();
  resetSelection();
  originResourceGroup.value = {};
  resourceTabs.value = [];
  activeName.value = [];
  autoSelectFirstResource.value = true;

  const gatewayId = apigwId.value;
  const stageInfo = stageList.value.find(item => item.id === stageId);
  // 发布失败的环境可能仍有可调试的已生效版本。
  if (!stageId || !stageInfo?.resource_version?.version || stageInfo.release?.status === 'unreleased') return;

  try {
    const resources = await getReleasedStageResources(gatewayId, stageId, {
      limit: 10000,
      offset: 0,
    }) ?? [];
    if (!active || gatewayId !== apigwId.value) return;

    originResourceGroup.value = groupResources(resources);
    const snapshot = tabSnapshot;
    tabSnapshot = undefined;
    if (snapshot?.gatewayId !== gatewayId) return;

    const byId = new Map(resources.map(resource => [resource.id, resource]));
    const restoredTabs = snapshot.resourceIds.flatMap((id) => {
      const resource = byId.get(id);
      return resource ? [resource] : [];
    });
    resourceTabs.value = restoredTabs;
    const next = restoredTabs.find(({ id }) => id === snapshot.activeResourceId) ?? restoredTabs[0];
    if (next) activateResource(next);
  }
  catch (error) {
    console.log(error);
  }
}, { flush: 'sync' });

watch(resourceGroup, (groups) => {
  const firstResource = Object.values(groups)[0]?.resources[0];
  if (autoSelectFirstResource.value && firstResource) {
    resourceTabs.value = [firstResource];
    activateResource(firstResource);
  }
});

watch([selectedResource, response], ([, result]) => {
  if (result) handleResponseUnfold();
  else responseContentRef.value?.setInit();
}, { flush: 'post' });

</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

.bk-resize-layout-border {
  border: none;
}

.content-resize {
  height: 100%;

  :deep(.bk-resize-trigger:hover) {
    border-right: 2px solid var(--ag-color-primary);
  }

  &.bk-resize-layout-collapsed {
    :deep(.bk-resize-layout-aside) {
      border-right: none;
    }
  }

  .resize-aside {
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    height: 100%;
    padding: 24px 0;
    background: var(--ag-bg-surface);

    .source-title {
      padding: 0 24px;
      margin-bottom: 10px;
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      color: var(--ag-text-primary);
    }

    .stage-select {
      margin: 0 24px 12px;
    }
  }

  .request-setting-title {
    padding: 24px 24px 4px;
    background: var(--ag-bg-surface);
    box-shadow: var(--ag-shadow-card);

    .request-source-name {
      display: flex;
      align-items: center;
      margin-bottom: 12px;
      cursor: pointer;

      .request-source-icon {
        transform: rotate(0deg);
        transition: all var(--ag-transition-slow) ease;

        &.switch {
          transform: rotate(90deg);
        }
      }

      .source-title {
        margin: 0 8px;
        font-size: var(--ag-font-size-md);
        font-weight: 700;
        color: var(--ag-text-primary);
      }

      .source-subtitle {
        margin-top: 2px;
        font-size: var(--ag-font-size-xs);
        color: var(--ag-text-muted);
      }
    }
  }

  .request-setting-content {
    max-height: 116px;
    padding: 0 22px 20px;
    transition: all var(--ag-transition-slow) ease;

    &.anim-hidden {
      max-height: 56px;
    }

    .request-setting-item {
      display: flex;
      align-items: center;
      margin-bottom: 4px;
      line-height: 28px;

      &.top-flush {
        align-items: self-start;
      }

      .request-setting-label {
        margin-right: 4px;
        font-size: var(--ag-font-size-xs);
        color: var(--ag-text-regular);
        text-align: right;
      }

      .request-setting-main {
        font-size: var(--ag-font-size-xs);
      }
    }
  }
}

.edit-auth {
  margin-left: 6px;
  font-size: var(--ag-font-size-base);
  color: var(--ag-color-primary);
  cursor: pointer;
}

.request-source-path {
  display: flex;
  align-items: center;

  .path-title {
    margin-right: 4px;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-regular);
  }

  .source-path {
    display: flex;
    align-items: center;

    .request-path-box {
      padding: 2px 15px 2px 6px;
      margin-right: 8px;
      background: var(--ag-bg-page);
      border-radius: var(--ag-radius-sm);
    }
  }
}

.edit-user-auth {
  min-height: 180px;

  .title {
    margin-bottom: 8px;
    font-size: var(--ag-font-size-xs);
    color: var(--ag-text-regular);

    span {
      margin-left: 6px;
      vertical-align: middle;
      color: var(--ag-color-danger);
    }
  }

  .auth-value {
    margin-bottom: 16px;
  }

  .personal-token-prefix {
    display: flex;
    align-items: center;
    align-self: stretch;
    padding: 0 8px;
    color: var(--ag-text-regular);
    background-color: var(--ag-bg-page);
    border-right: 1px solid var(--ag-border-color-strong);

    .key {
      padding-right: 8px;
      border-right: 1px solid var(--ag-border-color);
    }
  }

  .edit-user-tips {
    display: flex;
    align-items: flex-start;
    margin-bottom: 8px;
    font-size: var(--ag-font-size-base);

    .icon {
      margin-top: 2px;
    }

    .tips {
      margin-left: 6px;
      font-size: var(--ag-font-size-xs);
      line-height: 20px;
      color: var(--ag-text-regular);
      word-break: break-all;
    }
  }

  .user-auth-alert {
    margin-bottom: 8px;

    :deep(.bk-alert-wraper) {
      align-items: flex-start;

      .bk-alert-title {
        line-height: 20px;
        word-break: break-all;
      }
    }
  }
}

.request-payload {
  box-sizing: border-box;
  height: calc(100% - 24px);
  max-height: calc(100% - 16px);
  padding-bottom: 14px;
  padding-left: 24px;
  margin: 16px 24px 8px;
  overflow-y: auto;
  background: var(--ag-bg-surface);
  border-radius: var(--ag-radius-sm);
  box-shadow: var(--ag-shadow-card);

  &.payload-content-height {
    height: auto;
    max-height: calc(100% - 24px);
  }
}

.resource-menu {
  flex: 1 1 auto;
  min-height: 0;
  overflow: auto;

  :deep(.icon-angle-right) {
    display: none;
  }

  @include custom-scrollbar;

  .custom-icon {
    display: inline-block;
    margin: -3px 6px 0 0;
    font-size: 13px;
    vertical-align: middle;
  }

  .resource-menu-header {
    display: flex;
    align-items: center;
    padding: 0 24px 7px;
    cursor: pointer;

    .resource-menu-title {
      margin-left: 8px;
      font-size: var(--ag-font-size-xs);
      color: var(--ag-text-regular);
    }

    .menu-header-icon {
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-muted);
      transition: all var(--ag-transition-base);

      &.fold {
        transform: rotate(-90deg);
      }
    }
  }

  :deep(.bk-collapse-content) {
    padding: 2px 0;
  }

  .component-list {
    padding: 0;
    margin: 0;
    list-style: none;

    >li {
      position: relative;
      padding: 6px 36px 6px 56px;
      overflow: hidden;
      text-overflow: ellipsis;
      font-size: var(--ag-font-size-xs);
      white-space: nowrap;
      cursor: pointer;

      &:hover,
      &.active {
        background: var(--ag-color-primary-lighter);

        .name,
        .label {
          color: var(--ag-color-primary);
        }
      }
    }

    .name {
      font-weight: 700;
      color: var(--ag-text-regular);
    }

    .label {
      color: var(--ag-text-muted);
    }

    .name,
    .label {
      overflow: hidden;
      text-overflow: ellipsis;
      line-height: 20px;
      white-space: nowrap;
    }
  }
}

.custom-side-header {
  position: relative;
  width: 100%;

  .action-btns {
    position: absolute;
    top: 50%;
    right: 24px;
    display: flex;
    align-items: center;
    transform: translateY(-50%);

    .action-share,
    .action-close {
      width: 14px;
      margin: 0;
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-muted);
      cursor: pointer;
      background: transparent;

      &:hover {
        color: var(--ag-color-primary);
      }
    }

    .action-share {
      margin-right: 26px;
    }

    .action-close {
      width: 16px;
    }
  }
}

.request-resize {
  flex: 1;

  :deep(.bk-resize-trigger:hover) {
    border-top: 2px solid var(--ag-color-primary);
  }
}

.resize-main {
  display: flex;
  flex-direction: column;
  height: 100%;
}

.exception-part {
  box-sizing: border-box;
  height: 100%;
  margin: 24px;
  background-color: var(--ag-bg-surface);
}

.resource-tab {
  display: flex;
  align-items: center;
  border-bottom: 1px solid var(--ag-border-color);

  .resource-list {
    display: flex;
    align-items: center;

    .name {
      position: relative;
      box-sizing: border-box;
      display: flex;
      align-items: center;
      min-width: 100px;
      padding: 10px 24px;
      margin-left: 0;
      overflow: hidden;
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-secondary);
      cursor: pointer;

      .tab-text {
        flex: 1 1 0;
        min-width: 0;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
      }

      .icon-close {
        position: absolute;
        top: 6px;
        right: 6px;
        display: none;
      }

      &:hover {
        .icon-close {
          display: block;
          color: var(--ag-text-secondary);
          background: #d9d9d9;
          border-radius: 7px;
        }
      }

      &::before {
        position: absolute;
        top: 50%;
        right: 0;
        width: 1px;
        height: 12px;
        content: ' ';
        background: #d9d9d9;
        transform: translateY(-50%);
      }

      &.active {
        margin-bottom: -1px;
        margin-left: -1px;
        color: var(--ag-color-primary);
        background-color: var(--ag-bg-surface);
        border-top: 2px solid var(--ag-color-primary);
        border-bottom: 1px solid var(--ag-bg-surface);

        &:hover {
          .icon-close {
            display: block;
            color: var(--ag-text-muted);
            background: var(--ag-bg-surface);
          }
        }

        &::before {
          top: 0;
          height: 100%;
          transform: translateY(0);
        }

        &::after {
          position: absolute;
          top: 0;
          left: 0;
          width: 1px;
          height: 100%;
          content: ' ';
          background: #d9d9d9;
        }
      }
    }
  }

  .tools {
    display: flex;
    align-items: center;
    margin-left: 6px;

    .tool {
      margin: 10px 7px;
      cursor: pointer;

      &:hover {
        background-color: var(--ag-bg-surface);
        border-radius: var(--ag-radius-md);
      }
    }
  }
}
</style>
