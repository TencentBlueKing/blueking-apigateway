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
          @change="handleStageChange"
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
                      :key="component.name"
                      :class="{ 'active': curComponentName === component.name }"
                      @click="() => handleShowDoc(component)"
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
        v-show="resourceGroupLength && !!curComponentName"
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
              @click="handleResourceSwitch(resource)"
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
                  :disabled="isLoading"
                  @click="(e: MouseEvent) => handleSend(e, curResource?.name)"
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
        v-show="!resourceGroupLength || !curComponentName"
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
import { useOnlineDebugging } from './use-online-debugging';
import { getReleasedResourceSchema, getReleasedStageResources } from '@/services/source/gateway/release';
import { createApiTest } from '@/services/source/gateway/api-test';
import type {
  IAPITestAuthorization,
  IAPITestInputSLZ,
  IAPITestOutput,
} from '@/services/types/gateway/api-test.ts';
import type { IResourceListOutput } from '@/services/types/gateway/release.ts';
import { getGatewayDetail } from '@/services/source/gateway/gateway';
import { getStageList } from '@/services/source/gateway/stage';
import type { IExtractApiReturn } from '@/services/types/utils.ts';
import AgIcon from '@/components/base/ag-icon/Index.vue';
import type { IGatewayRetrieveOutput } from '@/services/types/gateway/gateway.ts';
import type {
  IDebugPayloadSchema,
  IPayloadRowInput,
  IRequestRecordRow,
} from '@/views/online-debugging/types';

type IStageItem = IExtractApiReturn<typeof getStageList>[number];

interface IResourceGroup {
  labelId: number | string
  labelName: string
  resources: IResourceListOutput[]
}

interface IProps { gatewayId?: number }

const { gatewayId = 0 } = defineProps<IProps>();

const { t } = useI18n();
const gatewayStore = useGateway();
const resourceDebuggingStore = useOnlineDebugging();
const router = useRouter();
const route = useRoute();
const envStore = useEnv();

const isLoading = ref(false);
const keyword = ref('');
const isSpread = ref<boolean>(true);
const stage = ref<number>();
const stageList = ref<IStageItem[]>([]);
const resourceList = ref<IResourceListOutput[]>([]);
const activeName = ref<string[]>([]);
const testAppCode = ref(envStore.env.BK_DEFAULT_TEST_APP_CODE || 'bk_apigw_test');
const curApigw = ref<Partial<IGatewayRetrieveOutput> & {
  statusBoolean?: boolean
  statusForFe?: boolean
  maintainersForFe?: string[]
  user_auth_type?: string
}>({
  name: '',
  description: '',
  status: 0,
  statusBoolean: false,
  statusForFe: false,
  is_public: true,
  user_auth_type: '',
  maintainers: [],
  maintainersForFe: [],
});
const originResourceGroup = ref<Record<string, IResourceGroup>>({});
const curComponentName = ref<string>('');
const curResource = ref<Partial<IResourceListOutput>>({});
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
const payloadType = reactive<Required<IDebugPayloadSchema>>({
  rawPayload: {},
  queryPayload: [],
  pathPayload: [],
  priorityPath: [],
  headersPayload: [],
  fromDataPayload: [],
});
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
const response = ref<Partial<IAPITestOutput>>({});

const resourceTabs = ref<IResourceListOutput[]>([]);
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

const clearDebuggingCacheData = (names: string[]) => {
  if (!names?.length) return;

  names.forEach((name) => {
    resourceDebuggingStore.setResourceSettings(name, {});
  });
};

const handleResourceClose = (type: string) => {
  switch (type) {
    case 'close_all':
      clearDebuggingCacheData(resourceTabs.value.map(item => item.name));
      resourceTabs.value = [];
      curResource.value = {};
      curComponentName.value = '';
      activeName.value = [];
      autoSelectFirstResource.value = false;
      isLoading.value = false;
      break;
    case 'close_current':
      if (curResource.value?.id) {
        const currentIndex = resourceTabs.value.findIndex(item => item.id === curResource.value.id);
        if (currentIndex !== -1) {
          clearDebuggingCacheData([resourceTabs.value[currentIndex].name]);
          resourceTabs.value.splice(currentIndex, 1);
          if (resourceTabs.value.length > 0) {
            const newIndex = currentIndex > 0 ? currentIndex - 1 : 0;
            const newResource = resourceTabs.value[newIndex];
            handleDebuggingCacheData(newResource, false);
          }
          else {
            curResource.value = {};
            curComponentName.value = '';
            isLoading.value = false;
          }
        }
      }
      break;
    case 'close_others':
      if (curResource.value?.id) {
        clearDebuggingCacheData(
          resourceTabs.value.filter(item => item.id !== curResource.value.id).map(item => item.name),
        );
        resourceTabs.value = resourceTabs.value.filter(item => item.id === curResource.value.id);
      }
      break;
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
  tabResizeObserver?.disconnect();
  toolsResizeObserver?.disconnect();
});

const apigwId = computed(() => Number(gatewayId));

const isDefaultAppAuth = computed(() => formData.value.appAuth === 'use_test_app');

const getStageName = computed(() => {
  if (!stage.value) return '';
  const target = stageList.value?.find(item => item.id === stage.value);
  return target?.name;
});

const curGroup = computed(() => {
  for (const key of Object.keys(originResourceGroup.value)) {
    const cur = originResourceGroup.value[key];
    const match = cur?.resources?.find((item) => {
      return item.name === curComponentName.value;
    });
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

  // 默认选择：仅页面首次加载时生效
  if (autoSelectFirstResource.value && !curComponentName.value) {
    if (Object.keys(group).length > 0) {
      activeName.value = [Object.keys(group)[0]];
      const firstResource = group[Object.keys(group)[0]]?.resources[0];
      if (firstResource) {
        curResource.value = firstResource;
        curComponentName.value = firstResource?.name;
        resourceTabs.value = [firstResource];
        isLoading.value = false;
        getResourceParams();
        autoSelectFirstResource.value = false; // 若选中成功则禁用自动选中
      }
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

watch(
  () => route.query?.stage_id,
  (stageId) => {
    if (!stageId || route.name !== 'OnlineDebugging') return;
    stage.value = Number(stageId) || 0;
    if (stage.value) {
      handleStageChange(stage.value);
      const restQuery = { ...route.query };
      delete restQuery.stage_id;
      router.replace({
        path: route.path,
        query: restQuery,
        hash: route.hash,
      });
    }
  },
  { immediate: true },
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

const getApigwReleaseResources = async () => {
  if (!stage.value) return;

  try {
    const query = {
      limit: 10000,
      offset: 0,
    };
    const res = await getReleasedStageResources(apigwId.value, stage.value, query);
    const group: Record<string, IResourceGroup> = {};
    const defaultItem: IResourceGroup = {
      labelId: 'default',
      labelName: t('默认'),
      resources: [],
    };
    resourceList.value = res;
    // 根据标签将资源分类
    resourceList.value?.forEach((resource) => {
      const { labels } = resource;
      if (labels?.length) {
        labels.forEach((label) => {
          if (typeof label === 'object') {
            if (group[label.id]) {
              group[label.id]?.resources.push(resource);
            }
            else {
              if (group[label.name]) {
                group[label.name]?.resources.push(resource);
              }
              else {
                const obj: IResourceGroup = {
                  labelId: label.id,
                  labelName: label.name,
                  resources: [resource],
                };
                group[label.name] = obj;
              }
            }
          }
          else {
            if (group[label]) {
              group[label]?.resources?.push(resource);
            }
            else {
              const obj: IResourceGroup = {
                labelId: label,
                labelName: label,
                resources: [resource],
              };
              group[label] = obj;
            }
          }
        });
      }
      else {
        defaultItem.resources.push(resource);
      }
    });
    if (defaultItem.resources.length) {
      group[t('默认')] = defaultItem;
    }
    originResourceGroup.value = group;
  }
  catch (e) {
    console.log(e);
  }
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

const handleStageChange = (payload: number) => {
  const hasData = stageList.value.find(item => item.id === payload);
  // 未发布则不需要调资源列表（发布失败，但已有生效版本仍需要调资源列表）
  if (hasData && !['unreleased'].includes(hasData?.release?.status) && hasData?.resource_version?.version) {
    getApigwReleaseResources();
  }
};

const clearSchema = () => {
  payloadType.rawPayload = {};
  payloadType.queryPayload = [];
  payloadType.pathPayload = [];
  payloadType.priorityPath = [];
  payloadType.headersPayload = [];
  payloadType.fromDataPayload = [];
};

const getResourceParams = async () => {
  if (!apigwId.value || !stage.value || !curResource.value?.id) return;
  const res = await getReleasedResourceSchema(apigwId.value, stage.value, curResource.value?.id);

  clearSchema();
  if (res?.body_example) {
    payloadType.rawPayload = res?.body_example;
  }

  res?.parameter_schema?.forEach((item) => {
    if (item.in === 'query') {
      payloadType.queryPayload?.push(item);
    }
    else if (item.in === 'path') {
      payloadType.pathPayload?.push(item);
    }
    else if (item.in === 'header') {
      payloadType.headersPayload?.push(item);
    }
  });
  matchPath(curResource.value);
};

// path 参数
const matchPath = (resource: Partial<IResourceListOutput>) => {
  if (!resource) return;

  const { path } = resource;
  const pathArr: IPayloadRowInput[] = [];

  if (path && path.indexOf('{') !== -1) {
    path.split('/').forEach((str: string) => {
      if (str.indexOf('{') !== -1) {
        const tempStr = str.split('{')[1];
        pathArr.push({
          name: tempStr.split('}')[0],
          description: '',
          in: 'path',
          required: true,
          schema: { type: 'string' },
        });
      }
    });
  }

  payloadType.priorityPath = pathArr;
};

// 点击资源列表项
const handleShowDoc = (resource: IResourceListOutput) => {
  if (resource.id === curResource.value?.id) {
    return;
  }

  // 如果当前已达到最大 tab 数，且点击的是未打开的资源，则提示并不创建新 tab
  if (!resourceTabs.value.some(tab => tab.id === resource.id) && willExceedMinWidth(1)) {
    showTabLimitMessage();
    return;
  }

  // 只在当前 tab 列表中不存在时才添加，避免重复
  if (!resourceTabs.value.some(tab => tab.id === resource.id)) {
    resourceTabs.value.push(resource);
  }

  handleDebuggingCacheData(resource, resourceTabs.value?.length !== 1);
};

const hightlight = (value: string) => {
  if (keyword.value) {
    return value.replace(new RegExp(`(${keyword.value})`), '<em class="ag-keyword">$1</em>');
  }
  return value;
};

const getApigwStages = async () => {
  const pageParams = {
    no_page: true,
    order_by: 'name',
  } as Parameters<typeof getStageList>[1];

  try {
    const res = await getStageList(apigwId.value, pageParams);
    stageList.value = res || [];
    if (stageList.value.length) {
      const effectiveStage = stageList.value.find(item => item.release?.status === 'success' || item.resource_version?.version) || stageList.value[0];
      const { id, release, resource_version } = effectiveStage;

      if (!stage.value) {
        stage.value = id;
      }
      // 未发布则不需要调资源列表（发布失败，但已有生效版本仍需要调资源列表）
      if (!['unreleased'].includes(release?.status) && resource_version?.version) {
        getApigwReleaseResources();
      }
    }
  }
  catch (e) {
    console.log(e);
  }
};

const getApigwDetail = async () => {
  try {
    const res = await getGatewayDetail(apigwId.value);
    curApigw.value = res;
    curApigw.value.statusBoolean = Boolean(curApigw.value?.status);
  }
  catch (e) {
    console.log(e);
  }
};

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

const handleDebuggingCacheData = (resource: IResourceListOutput, save = true) => {
  // 将当前资源的调试数据保存
  if (save) {
    const payload = requestPayloadRef.value?.getData();
    if (payload && curResource.value?.name) {
      const { headers } = payload;
      const { path, query } = payload.params ?? {};
      const { raw } = payload.body ?? {};
      const payloadCache = {
        headersPayload: headers,
        queryPayload: query,
        pathPayload: path,
        rawPayload: raw,
        priorityPath: [],
        fromDataPayload: [],
      };

      resourceDebuggingStore.setResourceSettings(
        curResource.value.name,
        {
          payloadType: payloadCache,
          response: response.value,
        },
      );
    }
  }
  // 将切换资源的调试数据读取到当前界面
  curResource.value = resource;
  curComponentName.value = resource?.name;
  isLoading.value = false;
  const settings = resourceDebuggingStore.getResourceSettings(resource.name);
  if (settings?.payloadType && JSON.stringify(settings) !== '{}') {
    const {
      rawPayload,
      queryPayload,
      pathPayload,
      priorityPath,
      headersPayload,
      fromDataPayload,
    } = settings.payloadType;

    // 兼容 rawPayload 可能已经是字符串、对象等多种类型
    let parsedRawPayload: unknown = rawPayload;
    if (typeof rawPayload === 'string' && rawPayload.trim() !== '') {
      try {
        parsedRawPayload = JSON.parse(rawPayload);
      }
      catch (error) {
        console.log(error);
        parsedRawPayload = rawPayload; // 保持原样，避免抛错
      }
    }
    payloadType.rawPayload = parsedRawPayload || {};
    payloadType.queryPayload = (queryPayload as IPayloadRowInput[]) || [];
    payloadType.pathPayload = (pathPayload as IPayloadRowInput[]) || [];
    payloadType.priorityPath = (priorityPath as IPayloadRowInput[]) || [];
    payloadType.headersPayload = (headersPayload as IPayloadRowInput[]) || [];
    payloadType.fromDataPayload = (fromDataPayload as IPayloadRowInput[]) || [];
    response.value = (settings.response as Partial<IAPITestOutput>) || {};
  }
  else {
    getResourceParams();
    responseContentRef.value?.setInit();
    response.value = {};
  }

  if (JSON.stringify(response.value) === '{}') {
    handleResponseFold();
  }
  else {
    handleResponseUnfold();
  }
};

const handleResourceSwitch = (resource: IResourceListOutput) => {
  if (resource.id === curResource.value?.id) {
    return;
  }

  handleDebuggingCacheData(resource);
  if (curGroup.value?.labelName) {
    activeName.value = [...activeName.value, curGroup.value.labelName];
  }
};

const handleCloseTab = (resource: IResourceListOutput) => {
  const index = resourceTabs.value.findIndex(tab => tab.id === resource.id);
  if (index === -1) return;

  const isCurrent = curResource.value?.id === resource.id;

  // 从 resourceTabs 中移除
  clearDebuggingCacheData([resourceTabs.value[index].name]);
  resourceTabs.value.splice(index, 1);

  if (isCurrent && resourceTabs.value.length > 0) {
    // 如果关闭的是当前活跃的 tab，且还有其他 tab，则切换到前一位资源
    const newIndex = Math.max(0, index - 1);
    const newResource = resourceTabs.value[newIndex];
    handleDebuggingCacheData(newResource, false);
    activeName.value = curGroup.value?.labelName ? [curGroup.value.labelName] : [];
  }
  else if (isCurrent && resourceTabs.value.length === 0) {
    // 如果没有其他 tab，清空当前资源
    curResource.value = {};
    curComponentName.value = '';
    response.value = {};
    isLoading.value = false;
  }
};

const handleAddResource = () => {
  if (!selectedResourceId.value) return;

  // 从 resourceGroup 中查找对应的资源对象
  let targetResource: IResourceListOutput | undefined;
  for (const groupKey of Object.keys(resourceGroup.value)) {
    const group = resourceGroup.value[groupKey];
    targetResource = group.resources.find(resource => resource.id === selectedResourceId.value);
    if (targetResource) break;
  }

  if (!targetResource) {
    selectedResourceId.value = '';
    return;
  }

  // 如果新增后会导致每个 tab 宽度低于最小值，则提示并返回
  if (!resourceTabs.value.some(tab => tab.id === targetResource.id) && willExceedMinWidth(1)) {
    showTabLimitMessage();
    selectedResourceId.value = '';
    return;
  }

  // 切换到该资源（无论是否已存在于 tabs）
  handleDebuggingCacheData(targetResource);

  // 如果未在 tabs 中，则添加
  if (!resourceTabs.value.some(tab => tab.id === targetResource.id)) {
    resourceTabs.value.push(targetResource);
  }

  // 清空选择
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

const formatPayload = () => {
  const payload = requestPayloadRef.value?.getData();
  if (!payload) return false;
  const { headers = [] } = payload;
  const { path = [], query = [] } = payload.params ?? {};
  const { raw = '' } = payload.body ?? {};

  const stageId = stage.value;
  const resourceId = curResource.value?.id;
  const method = curResource.value?.method;
  if (stageId === undefined || !resourceId || !method) {
    return false;
  }

  const { userAuthType } = formData.value;
  const userAuthValue = (formData.value.userAuthValue || '').trim();
  const useCookiesAuth = (userAuthType || 'use_cookies') === 'use_cookies';
  const data = {
    stage_id: stageId,
    resource_id: resourceId,
    method,
    query_params: kvRowsToObject(query),
    path_params: kvRowsToObject(path),
    headers: kvRowsToObject(headers),
    body: raw,
    // 资源未开启用户认证时，不携带 Cookie 认证信息
    use_user_from_cookies: Boolean(curResource.value?.verified_user_required) && useCookiesAuth,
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

const handleSend = async (e: Event, name?: string) => {
  e?.stopPropagation();
  const isValidate = await requestPayloadRef.value?.validate();
  if (!isValidate) return;
  const data = formatPayload();
  if (!data) return;

  try {
    isLoading.value = true;
    const res = await createApiTest(apigwId.value, data);

    if (name === curResource.value?.name) {
      response.value = res;
      handleResponseUnfold();
    }
    else if (name) {
      const cache = resourceDebuggingStore.getResourceSettings(name);
      if (cache && JSON.stringify(cache) !== '{}') {
        cache.response = res;
        resourceDebuggingStore.setResourceSettings(name, cache);
      }
    }
  }
  catch (e) {
    console.log(e);
  }
  finally {
    isLoading.value = false;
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
  window.open(routeData.href, '_blank');
};

const handleRetry = (row: IRequestRecordRow) => {
  const { resource_name } = row;

  if (resource_name === curResource.value?.name) {
    return;
  }

  for (const key of Object.keys(resourceGroup.value)) {
    const cur = resourceGroup.value[key];
    const match = cur?.resources?.find((item) => {
      return item.name === resource_name;
    });
    if (match) {
      // 如果当前已达到最大 tab 数，且当前资源未打开，则提示并退出
      if (!resourceTabs.value.some(tab => tab.id === match.id) && willExceedMinWidth(1)) {
        showTabLimitMessage();
        break;
      }

      activeName.value = [key];
      curResource.value = match;
      curComponentName.value = curResource.value?.name ?? '';
      isLoading.value = false;

      // 如果未在 tabs 中，则添加
      if (!resourceTabs.value.some(tab => tab.id === match.id)) {
        resourceTabs.value.push(match);
      }
      break;
    }
  }

  const {
    path_params,
    query_params,
    headers,
    body,
  } = row.request;
  const pathList = objectToKvRows(path_params);
  const queryList = objectToKvRows(query_params);
  const headersList = objectToKvRows(headers);

  payloadType.pathPayload = pathList;
  payloadType.queryPayload = queryList;
  payloadType.headersPayload = headersList;
  payloadType.rawPayload = JSON.parse(body || '{}');

  payloadType.priorityPath = [];
  payloadType.fromDataPayload = [];

  responseContentRef.value?.setInit();
  response.value = {};
};

const init = async () => {
  await getApigwDetail();
  getApigwStages();
};

init();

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
