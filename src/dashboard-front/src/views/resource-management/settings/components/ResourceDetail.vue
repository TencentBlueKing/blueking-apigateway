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
  <div class="detail-container">
    <div class="detail-container-content">
      <div class="mb-30px">
        <div class="title">
          {{ t('基本信息') }}
        </div>
        <div class="label-content-grid">
          <div
            v-if="isAIGateway"
            class="label-content-group"
          >
            <div class="label">
              {{ t('资源类型') }}
            </div>
            <div class="content">
              <div class="value-container">
                <BkTag
                  class="value-cls "
                  :class="[{
                    'color-#63656e!': formData.kind !== 'ai',
                    'color-#3a84ff!': formData.kind === 'ai'
                  }]"
                  :theme="formData.kind === 'ai' ? 'info' : 'default'"
                >
                  {{ formData.kind === 'ai' ? t('模型代理 API') : t('普通 API') }}
                </BkTag>
              </div>
            </div>
          </div>
          <div class="label-content-group">
            <div class="label">
              {{ t('名称') }}
            </div>
            <div class="content">
              <div
                v-if="!nameEdit"
                class="value-container"
              >
                <span class="value-cls">{{ formData.name }}</span>
                <span class="operate-btn">
                  <AgIcon
                    name="edit-line"
                    @click="toggleEdit"
                  />
                  <AgIcon
                    name="copy-info"
                    @click="() => copy(formData.name)"
                  />
                </span>
              </div>

              <div
                v-else
                class="edit-name"
              >
                <BkInput
                  ref="nameInputRef"
                  v-model="formData.name"
                  size="small"
                  :placeholder="t('名称由字母、数字、下划线（_）组成，首字符必须是字母，长度小于256个字符')"
                  @blur="() => handleNameBlur(formData.name)"
                  @enter="handleEditEnter"
                />
              </div>
            </div>
          </div>
          <div
            class="label-content-group"
            :class="{ wide: isAIGateway }"
          >
            <div class="label">
              {{ t('描述') }}
            </div>
            <div class="content">
              <div
                v-if="!descEdit"
                class="value-container flex items-center"
              >
                <div
                  v-bk-tooltips="{
                    content: formData.description ?? '',
                    disabled: !formData.description || formData.description.length <= 50,
                  }"
                  class="value-cls"
                >
                  {{ truncatedDesc }}
                </div>
                <span class="operate-btn">
                  <AgIcon
                    name="edit-line"
                    @click="descEdit = true"
                  />
                  <AgIcon
                    name="copy-info"
                    @click="() => copy(formData.description)"
                  />
                </span>
              </div>

              <div
                v-else
                class="edit-name"
              >
                <BkInput
                  v-model="formData.description"
                  size="small"
                  :placeholder="t('请输入描述')"
                  @blur="handleEditSave"
                />
              </div>
            </div>
          </div>
          <div class="label-content-group wide auth-info">
            <div class="label">
              {{ t('标签') }}
            </div>
            <div class="content pt-8px!">
              <div
                v-if="!labelsEdit"
                class="value-container"
              >
                <span class="value-cls">
                  <template v-if="formData.labels?.length">
                    <BkTag
                      v-for="item in formData.labels"
                      :key="item.id"
                      class="mt-4px mr-4px"
                    >
                      {{ item.name }}
                    </BkTag>
                  </template>
                  <span v-else>--</span>
                </span>
                <span class="operate-btn">
                  <AgIcon
                    name="edit-line"
                    @click="labelsEdit = true"
                  />
                  <AgIcon
                    name="copy-info"
                    @click="() => copy(formData?.labels?.map(item => item.name)?.join(','))"
                  />
                </span>
              </div>

              <div
                v-else
                class="edit-name"
              >
                <section class="w-full">
                  <SelectCheckBox
                    :width="700"
                    :cur-select-label-ids="formData.label_ids"
                    :resource-id="resourceId"
                    :labels-data="labelsData"
                    @close="labelsEdit = false"
                    @updated="handleUpdateLabelSuccess"
                    @added="initLabels"
                  />
                </section>
              </div>
            </div>
          </div>
          <div class="label-content-group wide">
            <div class="label">
              {{ t('已使用的环境') }}
            </div>
            <div class="content">
              <span>{{ formData.released_stages?.join(', ') || '--' }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="mb-30px">
        <div class="title">
          {{ t('认证方式') }}
        </div>
        <div class="label-content-grid">
          <div class="label-content-group wide">
            <div class="label">
              {{ gatewayStore.isResourceAuthV2 ? t('认证类型') : t('认证方式') }}
            </div>
            <div class="content">
              <BkTag
                v-if="isAuthEmpty"
                size="small"
                theme="warning"
              >
                {{ authTypeLabel }}
              </BkTag>
              <span v-else>{{ authTypeLabel }}</span>
            </div>
          </div>
          <div
            v-if="authConfig?.auth_verified_required"
            class="label-content-group wide"
          >
            <div class="label">
              {{ gatewayStore.isResourceAuthV2 ? t('用户认证方式') : t('个人令牌') }}
            </div>
            <div class="content">
              <span v-if="!gatewayStore.isResourceAuthV2">
                {{ authConfig?.oauth2_personal_client_enabled ? t('开启') : t('关闭') }}
              </span>
              <template v-else-if="userAuthMethods.length">
                <BkTag
                  v-for="method in userAuthMethods"
                  :key="method"
                  size="small"
                  class="mr-4px"
                >
                  {{ method }}
                </BkTag>
              </template>
              <span v-else>--</span>
            </div>
          </div>
          <div
            v-if="canConfigureResourcePerm(authConfig)"
            class="label-content-group wide"
          >
            <div class="label">
              {{ t('校验应用权限') }}
            </div>
            <div class="content">
              <BkTag
                size="small"
                :theme="authConfig?.resource_perm_required ? 'info' : 'default'"
              >
                {{ authConfig?.resource_perm_required ? t('开启') : t('关闭') }}
              </BkTag>
            </div>
          </div>
          <div class="label-content-group wide auth-info">
            <div class="label">
              {{ t('是否公开') }}
            </div>
            <div class="content">
              <BkTag
                size="small"
                :theme="formData.is_public ? 'success' : 'default'"
              >
                {{ formData.is_public ? t('公开') : t('不公开') }}
              </BkTag>
            </div>
          </div>
          <div
            v-if="canAllowApplyPermission(formData.is_public, formData.auth_config)"
            class="label-content-group wide auth-info"
          >
            <div class="label">
              {{ t('允许申请权限') }}
            </div>
            <div class="content">
              <BkTag
                size="small"
                :theme="formData.allow_apply_permission ? 'info' : 'default'"
              >
                {{ formData.allow_apply_permission ? t('开启') : t('关闭') }}
              </BkTag>
            </div>
          </div>
        </div>
      </div>

      <div class="mb-30px">
        <div class="title">
          {{ t('请求配置') }}
        </div>
        <div class="label-content-grid">
          <div class="label-content-group">
            <div class="label">
              {{ t('请求方法') }}
            </div>
            <div class="content">
              <div
                v-if="!frontMethodEdit"
                class="value-container"
              >
                <BkTag :theme="getMethodTheme(formData?.method)">
                  {{ formData?.method }}
                </BkTag>
                <span
                  v-if="formData.kind !== 'ai'"
                  class="operate-btn"
                >
                  <AgIcon
                    name="edit-line"
                    @click="frontMethodEdit = true"
                  />
                </span>
              </div>

              <div
                v-else
                class="edit-name"
              >
                <BkSelect
                  v-model="formData.method"
                  :input-search="false"
                  :clearable="false"
                  class="method"
                  @change="handleEditSave"
                >
                  <BkOption
                    v-for="item in HTTP_METHODS"
                    :key="item.id"
                    :value="item.id"
                    :label="item.name"
                  />
                </BkSelect>
              </div>
            </div>
          </div>
          <div
            v-if="formData.kind !== 'ai'"
            class="label-content-group"
          >
            <div class="label">
              {{ t('启用 WebSocket') }}
            </div>
            <div class="content">
              <div
                v-if="!frontWsEdit"
                class="value-container"
              >
                <span>{{ formData?.enable_websocket ? t('是') : t('否') }}</span>
                <span class="operate-btn">
                  <AgIcon
                    name="edit-line"
                    @click="frontWsEdit = true"
                  />
                </span>
              </div>

              <div
                v-else
                class="edit-name mt-8px"
              >
                <BkSwitcher
                  v-model="formData.enable_websocket"
                  theme="primary"
                  size="small"
                  class="method"
                  @change="handleEditSave"
                />
              </div>
            </div>
          </div>
          <div
            class="label-content-group"
            :class="{ 'wide': formData.kind !== 'ai' }"
          >
            <div class="label">
              {{ t('请求路径') }}
            </div>
            <div class="content">
              <div
                v-if="!frontPathEdit"
                class="value-container"
              >
                <span class="value-cls">{{ formData.path }}</span>
                <span class="operate-btn">
                  <AgIcon
                    name="edit-line"
                    @click="frontPathEdit = true"
                  />
                  <AgIcon
                    name="copy-info"
                    @click="() => copy(formData.path)"
                  />
                </span>
              </div>

              <div
                v-else
                class="edit-name"
              >
                <BkPopover
                  disable-outside-click
                  trigger="click"
                  :is-show="frontPathEdit"
                  :component-event-delay="300"
                  :offset="16"
                  placement="bottom"
                  theme="light"
                  width="490"
                >
                  <span class="value-cls">{{ formData.path }}</span>
                  <template #content>
                    <div class="p-4px">
                      <BkForm
                        :model="formData"
                        form-type="vertical"
                      >
                        <BkFormItem
                          :label="t('请求路径')"
                          class="mt-8px!"
                        >
                          <BkInput
                            v-model="formData.path_copy"
                            :placeholder="t('斜线(/)开头的合法URL路径，不包含http(s)开头的域名')"
                            class="mb-12px"
                          />
                          <BkCheckbox
                            v-model="formData.match_subpath_copy"
                            class="lh-20px"
                          >
                            {{ t('匹配所有子路径') }}
                          </BkCheckbox>
                        </BkFormItem>
                        <BkFormItem class="text-right mb-0">
                          <BkButton
                            theme="primary"
                            native-type="button"
                            @click="frontPathSubmit"
                          >
                            {{ t('确定') }}
                          </BkButton>
                          <BkButton
                            class="ml-8px"
                            @click="frontPathEdit = false"
                          >
                            {{ t('取消') }}
                          </BkButton>
                        </BkFormItem>
                      </BkForm>
                    </div>
                  </template>
                </BkPopover>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div>
        <div
          v-if="formData.kind === 'ai'"
          class="mb-30px"
        >
          <div class="title">
            {{ t('模型服务配置') }}
          </div>
          <div class="label-content-grid">
            <div class="label-content-group service">
              <div class="label">
                {{ t('模型服务') }}
              </div>
              <div class="content">
                <div class="h-42px w-full pl-16px flex items-center border-b-1px border-b-solid border-b-#dcdee5">
                  <div
                    v-if="!backServicesEdit"
                    class="value-container"
                  >
                    <BkButton
                      text
                      class="color-#1768ef!"
                      @click="() => handleServiceNameClick(servicesData)"
                    >
                      {{ servicesData.name }}
                    </BkButton>
                    <span class="operate-btn">
                      <AgIcon
                        name="edit-line"
                        @click="backServicesEdit = true"
                      />
                    </span>
                  </div>
                  <div
                    v-else
                    class="edit-name"
                  >
                    <BkSelect
                      v-model="formData.backend.id"
                      :input-search="false"
                      :clearable="false"
                      class="service"
                      @change="() => getServiceData(true)"
                    >
                      <BkOption
                        v-for="item in backendsList"
                        :key="item.id"
                        :value="item.id"
                        :label="item.name"
                      />
                    </BkSelect>
                  </div>
                </div>

                <div class="p-16px">
                  <BkTable
                    v-if="formData.id"
                    :data="servicesData.config"
                    :border="['outer']"
                    show-overflow-tooltip
                    @row-mouse-enter="backServicesEdit ? handleMouseEnter : ''"
                    @row-mouse-leave="backServicesEdit ? handleMouseLeave : ''"
                  >
                    <BkTableColumn
                      :label="t('环境名称')"
                      width="30%"
                      :resizable="false"
                    >
                      <template #default="{ data }">
                        {{ data?.stage?.name || '--' }}
                      </template>
                    </BkTableColumn>
                    <BkTableColumn
                      :label="t('名称')"
                      width="43%"
                      :resizable="false"
                      :show-overflow-tooltip="false"
                    >
                      <template #default="{ data }">
                        <AIInstanceNameList :config="data" />
                      </template>
                    </BkTableColumn>
                    <BkTableColumn
                      :label="t('超时时间')"
                      prop="timeout"
                      width="27%"
                      :resizable="false"
                    >
                      <template #default="{ data }">
                        <span>{{ data?.timeout || '0' }}s</span>
                      </template>
                    </BkTableColumn>
                  </BkTable>
                </div>
              </div>
            </div>
          </div>
        </div>
        <template v-else>
          <div
            class="mb-30px"
          >
            <div class="title">
              {{ t('请求参数') }}
            </div>
            <div>
              <RequestParams
                v-if="formData.openapi_schema?.parameters || formData.openapi_schema?.requestBody"
                :detail="formData"
                readonly
              />
              <span
                v-else
                class="text-12px"
              >{{ t('该资源无请求参数') }}</span>
            </div>
          </div>

          <div class="mb-30px">
            <div class="title">
              {{ t('后端配置') }}
            </div>
            <div class="label-content-grid">
              <div class="label-content-group service">
                <div class="label">
                  {{ t('服务') }}
                </div>
                <div class="content">
                  <div class="h-42px w-full pl-16px flex items-center border-b-1px border-b-solid border-b-#DCDEE5">
                    <div
                      v-if="!backServicesEdit"
                      class="value-container"
                    >
                      <BkButton
                        text
                        class="color-#1768ef!"
                        @click="() => handleServiceNameClick(servicesData)"
                      >
                        {{ servicesData.name }}
                      </BkButton>
                      <span class="operate-btn">
                        <AgIcon
                          name="edit-line"
                          @click="backServicesEdit = true"
                        />
                      </span>
                    </div>
                    <div
                      v-else
                      class="edit-name"
                    >
                      <BkSelect
                        v-model="formData.backend.id"
                        :input-search="false"
                        :clearable="false"
                        class="service"
                        @change="() => getServiceData(true)"
                      >
                        <BkOption
                          v-for="item in backendsList"
                          :key="item.id"
                          :value="item.id"
                          :label="item.name"
                        />
                      </BkSelect>
                    </div>
                  </div>

                  <div class="p-16px">
                    <BkTable
                      v-if="formData.id"
                      :data="servicesData.config"
                      :border="['outer']"
                      @row-mouse-enter="backServicesEdit ? handleMouseEnter : ''"
                      @row-mouse-leave="backServicesEdit ? handleMouseLeave : ''"
                    >
                      <BkTableColumn
                        :label="t('环境名称')"
                        :resizable="false"
                      >
                        <template #default="{ data }">
                          {{ data?.stage?.name }}
                        </template>
                      </BkTableColumn>
                      <BkTableColumn
                        :label="t('后端服务地址')"
                        :resizable="false"
                      >
                        <template #default="{ data }">
                          <div v-if="data?.hosts?.length">
                            <div
                              v-for="host in data.hosts"
                              :key="host.host"
                              class="lh-22px"
                            >
                              {{ host.scheme }}://{{ host.host }}
                            </div>
                          </div>
                          <span v-else>--</span>
                        </template>
                      </BkTableColumn>
                      <BkTableColumn
                        v-if="!backServicesEdit"
                        :label="t('超时时间')"
                        prop="timeout"
                        :resizable="false"
                      >
                        <template #default="{ data }">
                          <span>{{ data?.timeout || '0' }}s</span>
                        </template>
                      </BkTableColumn>
                      <BkTableColumn
                        v-else
                        :label="renderTimeOutLabel"
                        prop="timeout"
                        :resizable="false"
                      >
                        <template #default="{ data }">
                          <span>{{ data?.timeout || '0' }}s</span>
                          <BkTag
                            v-if="data?.isCustom"
                            theme="warning"
                          >
                            {{ t('自定义') }}
                          </BkTag>
                        </template>
                      </BkTableColumn>
                    </BkTable>
                  </div>
                </div>
              </div>
              <div class="label-content-group">
                <div class="label">
                  {{ t('请求方法') }}
                </div>
                <div class="content">
                  <div
                    v-if="!backMethodEdit"
                    class="value-container"
                  >
                    <BkTag :theme="getMethodTheme(formData.backend?.config?.method)">
                      {{ formData.backend?.config?.method }}
                    </BkTag>
                    <span class="operate-btn">
                      <AgIcon
                        name="edit-line"
                        @click="backMethodEdit = true"
                      />
                    </span>
                  </div>

                  <div
                    v-else
                    class="edit-name"
                  >
                    <BkSelect
                      v-model="formData.backend.config.method"
                      :input-search="false"
                      :clearable="false"
                      class="method"
                      @change="handleEditSave"
                    >
                      <BkOption
                        v-for="item in HTTP_METHODS"
                        :key="item.id"
                        :value="item.id"
                        :label="item.name"
                      />
                    </BkSelect>
                  </div>
                </div>
              </div>
              <div class="label-content-group">
                <div class="label">
                  {{ t('请求路径') }}
                </div>
                <div class="content">
                  <div
                    v-if="!backPathEdit"
                    class="value-container"
                  >
                    <span class="value-cls">{{ formData.backend?.config?.path }}</span>
                    <span class="operate-btn">
                      <AgIcon
                        name="edit-line"
                        @click="backPathEdit = true"
                      />
                      <AgIcon
                        name="copy-info"
                        @click="() => copy(formData.backend?.config?.path)"
                      />
                    </span>
                  </div>

                  <div
                    v-else
                    class="edit-name"
                  >
                    <BkPopover
                      disable-outside-click
                      trigger="click"
                      :is-show="backPathEdit"
                      :component-event-delay="300"
                      :offset="16"
                      placement="bottom"
                      theme="light"
                      width="740"
                    >
                      <span class="value-cls">{{ formData.backend?.config?.path_copy }}</span>
                      <template #content>
                        <div class="p-4px">
                          <BkForm
                            :model="formData"
                            form-type="vertical"
                          >
                            <BkFormItem
                              :label="t('请求路径')"
                              class="mb-8px"
                            >
                              <div class="flex items-center">
                                <BkInput
                                  v-model="formData.backend.config.path_copy"
                                  :placeholder="t('斜线(/)开头的合法URL路径，不包含http(s)开头的域名')"
                                  clearable
                                />
                                <BkButton
                                  theme="primary"
                                  outline
                                  class="ml-10px"
                                  :disabled="!formData.backend.id || !formData.backend?.config?.path"
                                  @click="handleCheckPath"
                                >
                                  {{ t('校验并查看地址') }}
                                </BkButton>
                              </div>
                              <BkCheckbox
                                v-model="formData.backend.config.match_subpath"
                                disabled
                              >
                                {{ t('追加匹配的子路径') }}
                              </BkCheckbox>
                              <div class="text-12px! color-#979ba5!">
                                {{ t("后端接口地址的 Path，不包含域名或 IP，支持路径变量、环境变量，变量包含在\{\}中") }}
                              </div>
                              <div v-if="servicesCheckData?.length">
                                <BkAlert
                                  theme="success"
                                  class="w-70%! max-w-700px! mt-10px!"
                                  :title="t('路径校验通过，路径合法，请求将被转发到以下地址')"
                                />
                                <BkTable
                                  class="w-70%! max-w-700px! mt-10px"
                                  :data="servicesCheckData"
                                  :border="['outer']"
                                >
                                  <BkTableColumn
                                    :label="t('环境名称')"
                                  >
                                    <template #default="{ data }">
                                      {{ data?.stage?.name }}
                                    </template>
                                  </BkTableColumn>
                                  <BkTableColumn
                                    :label="t('请求类型')"
                                  >
                                    <template #default="{ data }">
                                      {{ formData.backend.config.method || data?.stage?.name }}
                                    </template>
                                  </BkTableColumn>
                                  <BkTableColumn
                                    :label="t('请求地址')"
                                  >
                                    <template #default="{ data }">
                                      {{ data?.backend_urls[0] }}
                                    </template>
                                  </BkTableColumn>
                                </BkTable>
                              </div>
                            </BkFormItem>
                            <BkFormItem class="mb-0 text-right">
                              <BkButton
                                theme="primary"
                                native-type="button"
                                @click="backPathSubmit"
                              >
                                {{ t('确定') }}
                              </BkButton>
                              <BkButton
                                class="ml-8px"
                                @click="backPathCancel"
                              >
                                {{ t('取消') }}
                              </BkButton>
                            </BkFormItem>
                          </BkForm>
                        </div>
                      </template>
                    </BkPopover>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div class="mb-30px">
            <div class="title">
              {{ t('响应参数') }}
            </div>
            <div>
              <ResponseParams
                v-if="Object.keys(formData.openapi_schema?.responses || {}).length"
                :detail="formData"
                readonly
              />
              <div
                v-else
                class="text-12px"
              >
                {{ t('该资源无响应参数') }}
              </div>
            </div>
          </div>
        </template>
      </div>
    </div>

    <div class="footer-btn-wrapper">
      <BkButton
        theme="primary"
        class="min-w-88px"
        @click="handleEditClick"
      >
        {{ t('编辑') }}
      </BkButton>
      <BkButton
        class="min-w-88px ml-8px"
        @click="deleteConfirm.isShow = true"
      >
        {{ t('删除') }}
      </BkButton>
    </div>
    <!-- 资源删除确认 -->
    <DeleteResourceConfirmDialog
      v-model:is-show="deleteConfirm.isShow"
      mode="single"
      :resources="deleteResourcesToConfirm"
      :gateway-id="gatewayId"
      :confirm-loading="deleteLoading"
      @confirm="handleDeleteResource"
    />
  </div>
</template>

<script setup lang="tsx">
import {
  backendsPathCheck,
  deleteResources,
  getResourceDetail,
  updateResources,
} from '@/services/source/gateway/resource';
import { getBackendServiceDetail, getBackendServiceList } from '@/services/source/gateway/backend';
import { getLabelList } from '@/services/source/gateway/label';
import DeleteResourceConfirmDialog from '@/views/resource-management/settings/components/DeleteResourceConfirmDialog.vue';
import AIInstanceNameList from '@/views/model-services/components/AIInstanceNameList.vue';
import type { IExtractApiReturn } from '@/services/types/utils.ts';
import type {
  IBackendListOutput,
  IBackendRetrieveOutput,
  IGatewaysBackendsListQuery,
} from '@/services/types/gateway/backend.ts';
import type {
  IResourceInputSLZ,
  IResourceRetrieveOutput,
} from '@/services/types/gateway/resource.ts';
import type { IDocsOpenAPISchema } from '@/services/types/docs/gateway.ts';
import { Input as BkInput, PopConfirm as BkPopConfirm, Message } from 'bkui-vue';
import { copy } from '@/utils';
import {
  canAllowApplyPermission,
  canConfigureResourcePerm,
  getAuthTypeLabel,
  getUserAuthMethodLabels,
  isAuthConfigEmpty,
  parseResourceAuthConfig,
} from '@/utils/auth-config';
import { getMethodTheme } from '@/enums';
import { HTTP_METHODS } from '@/constants';
import { cloneDeep } from 'lodash-es';
import RequestParams from '../../components/request-params/Index.vue';
import ResponseParams from '../../components/response-params/Index.vue';
import { useGateway } from '@/stores';
import SelectCheckBox from './SelectCheckBox.vue';

type IGatewayLabelItem = IExtractApiReturn<typeof getLabelList>[number];
type IBackendPathCheckItem = IExtractApiReturn<typeof backendsPathCheck>[number];
type IServiceConfigItem = IBackendRetrieveOutput['configs'][number] & {
  isEditTime?: boolean
  isCustom?: boolean
  isTime?: boolean
};

interface IResourceDetailBackendConfig {
  path: string
  path_copy?: string
  method: string
  match_subpath?: boolean
  timeout?: number
  [key: string]: unknown
}

interface IResourceDetailForm extends Omit<IResourceRetrieveOutput, 'backend' | 'schema' | 'kind' | 'description'> {
  kind?: 'standard' | 'ai'
  description: string
  label_ids: number[]
  path_copy: string
  match_subpath_copy: boolean
  backend: {
    id: number
    config: IResourceDetailBackendConfig
  }
  schema?: IDocsOpenAPISchema
  openapi_schema?: IDocsOpenAPISchema
}

interface IProps {
  resourceId?: number
  gatewayId?: number
  curResource?: {
    kind?: 'standard' | 'ai'
    [key: string]: unknown
  } | {
    kind?: 'standard' | 'ai'
  }
}

const {
  resourceId = 0,
  gatewayId = 0,
  curResource = {},
} = defineProps<IProps>();

const emit = defineEmits<{
  'done': [value: boolean]
  'deleted-success': [void]
  'updated': [void]
}>();

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const gatewayStore = useGateway();

const labelsData = ref<IGatewayLabelItem[]>([]);
const nameEdit = ref(false);
const descEdit = ref(false);
const labelsEdit = ref(false);
const frontMethodEdit = ref(false);
const frontPathEdit = ref(false);
const frontWsEdit = ref(false); // 是否启用websocket的编辑态
const backMethodEdit = ref(false);
const backServicesEdit = ref(false);
const backPathEdit = ref(false);
const nameInputRef = useTemplateRef<{
  focus?: () => void
  blur?: () => void
}>('nameInputRef');
// 服务列表下拉框数据
const backendsList = ref<IBackendListOutput[]>([]);
const popoverConfirmRef = ref<InstanceType<typeof BkPopConfirm>>();
const timeOutInputRef = ref<InstanceType<typeof BkInput> & { focus: () => void }>();
const isShowPopConfirm = ref(false);
const isTimeEmpty = ref(false);
const timeOutValue = ref('');

// 校验列表
const servicesCheckData = ref<IBackendPathCheckItem[]>([]);

const formData = ref<IResourceDetailForm>({
  id: 0,
  name: '',
  is_deprecated: false,
  deprecated_note: '',
  description: '',
  description_en: '',
  kind: 'standard',
  method: '',
  path: '',
  match_subpath: false,
  enable_websocket: false,
  is_public: false,
  allow_apply_permission: false,
  auth_config: {
    auth_verified_required: false,
    app_verified_required: false,
    resource_perm_required: false,
  },
  backend: {
    id: 0,
    config: {
      path: '',
      path_copy: '',
      method: '',
      match_subpath: false,
      timeout: 0,
    },
  },
  labels: [],
  label_ids: [],
  path_copy: '',
  match_subpath_copy: false,
  released_stages: [],
});

// 删除确认弹窗数据
const deleteConfirm = reactive({ isShow: false });
const deleteLoading = ref(false);
const deleteResourcesToConfirm = computed(() => [{
  id: formData.value.id,
  name: formData.value.name,
}]);

// 服务table
const servicesData = ref<{
  name: string
  config: IServiceConfigItem[]
}>({
  name: '',
  config: [],
});

const truncatedDesc = computed(() => {
  if (!formData.value.description) {
    return '--';
  }
  if (formData.value.description.length > 50) {
    return `${formData.value.description.substring(0, 50)}...`;
  }
  return formData.value.description;
});

const isAIGateway = computed(() => gatewayStore?.currentGateway?.kind === 2);
const authConfig = computed(() => parseResourceAuthConfig(formData.value.auth_config));
const authTypeLabel = computed(() => getAuthTypeLabel(authConfig.value, t, gatewayStore.isResourceAuthV2));
const isAuthEmpty = computed(() => isAuthConfigEmpty(authConfig.value));
const userAuthMethods = computed(() => getUserAuthMethodLabels(authConfig.value, t));

// 资源详情
const getResourceDetails = async () => {
  const res = await getResourceDetail(gatewayId, resourceId);
  const rawConfig = res.backend.config as Partial<IResourceDetailBackendConfig>;
  formData.value = {
    ...res,
    description: res.description ?? '',
    label_ids: res?.labels?.map(item => item.id) ?? [],
    path_copy: res?.path ?? '',
    match_subpath_copy: res?.match_subpath ?? false,
    backend: {
      id: res.backend.id,
      config: {
        path: '',
        method: '',
        ...rawConfig,
        path_copy: rawConfig.path ?? '',
      },
    },
  };

  nextTick(() => {
    formData.value.label_ids = res?.labels?.map(item => item.id);

    formData.value.path_copy = res?.path;
    formData.value.match_subpath_copy = res?.match_subpath;

    formData.value.backend.config.path_copy = formData.value.backend.config.path;

    formData.value.openapi_schema = cloneDeep(res.schema);
    delete formData.value.schema;
  });

  getServiceData();
};

watch(
  () => resourceId,
  () => {
    if (resourceId) {
      getResourceDetails();
    }
  },
  { immediate: true },
);

const handleEditClick = () => {
  const { id, kind } = formData.value;
  router.push({
    name: 'ResourceEdit',
    params: { resourceId: `${id}` },
    query: {
      ...route.query,
      kind,
    },
  });
};

const initLabels = async () => {
  labelsData.value = await getLabelList(gatewayId);
};
initLabels();

// 更新成功
const handleUpdateLabelSuccess = () => {
  getResourceDetails();
  initLabels();
  labelsEdit.value = false;
};

// 选择服务获取服务详情数据
const getServiceData = async (update?: boolean) => {
  const isModelProxy = formData.value.kind === 'ai';
  let res;
  try {
    res = await getBackendServiceDetail(gatewayId, formData.value.backend.id);
  }
  catch {
    // 详情读取失败（如模型服务凭据无法解密）时清空表格，避免展示上一个服务的配置；错误由全局提示展示
    servicesData.value.config = [];
    servicesConfigsStorage.value = [];
    emit('done', false);
    return;
  }

  const resourceDetailTimeout = formData.value?.backend?.config?.timeout;
  // 模型代理资源没有资源级超时，直接展示模型服务各环境的超时
  if (!isModelProxy && resourceDetailTimeout !== 0 && resourceDetailTimeout !== undefined) {
    res.configs.forEach((item) => {
      item.timeout = resourceDetailTimeout;
    });
  }
  servicesData.value.config = res.configs;
  servicesData.value.name = res.name;

  servicesConfigsStorage.value = cloneDeep(res.configs || []);
  emit('done', false);

  if (update) {
    handleEditSave();
  }
};

// 获取服务列表数据
const getBackendsList = async () => {
  const params: IGatewaysBackendsListQuery = {};
  if (isAIGateway.value) {
    params.kind = curResource.kind;
  }
  const res = await getBackendServiceList(gatewayId, params);
  backendsList.value = res.results;
};
getBackendsList();

const handleMouseEnter = (e: Event, row: Record<string, number | string | boolean>) => {
  setTimeout(() => {
    row.isTime = true;
  }, 100);
};

const handleMouseLeave = (e: Event, row: Record<string, number | string | boolean>) => {
  setTimeout(() => {
    row.isTime = false;
  }, 100);
};

// 服务详情缓存数据
const servicesConfigsStorage = ref<IServiceConfigItem[]>([]);

const handleClickOutSide = (e: MouseEvent) => {
  setTimeout(() => {
    const target = e?.target as HTMLElement | null;
    const isInsidePopover = !!target?.closest?.('.back-config-timeout-popover');
    if (isShowPopConfirm.value && !isInsidePopover) {
      handleCancelTime();
    }
  });
};

const handleShowPopover = () => {
  isShowPopConfirm.value = true;
  isTimeEmpty.value = false;
  setTimeout(() => {
    timeOutInputRef.value?.focus?.();
  }, 200);
  servicesData.value.config.forEach((item) => {
    item.isEditTime = false;
  });
};
const handleCancelTime = () => {
  isTimeEmpty.value = false;
  isShowPopConfirm.value = false;
  timeOutValue.value = '';
};
const handleTimeOutTotal = (value: IServiceConfigItem[]) => {
  formData.value.backend.config.timeout = Number(value[0].timeout);
};
const handleRefreshTime = () => {
  servicesData.value.config = cloneDeep(servicesConfigsStorage.value);
  handleTimeOutTotal(servicesData.value.config);
};
const handleTimeOutInput = (value: string) => {
  value = value.replace(/\D/g, '');
  if (Number(value) > 300) {
    value = '300';
  }
  timeOutValue.value = value.replace(/\D/g, '');
  isTimeEmpty.value = !value;
};
const handleConfirmTime = () => {
  if (!timeOutValue.value) {
    isTimeEmpty.value = true;
    return;
  }
  servicesData.value.config.forEach((item) => {
    item.isCustom = true;
    item.timeout = Number(timeOutValue.value);
  });
  handleTimeOutTotal(servicesData.value.config);
  isShowPopConfirm.value = false;
  timeOutValue.value = '';
  handleEditSave();
};

const renderTimeOutLabel = () => {
  return (
    <div>
      <div class="back-config-timeout">
        <span>{t('超时时间')}</span>
        <BkPopConfirm
          width="280"
          trigger={'manual' as unknown as 'click'}
          ref={popoverConfirmRef}
          title={t('批量修改超时时间')}
          extCls="back-config-timeout-popover"
          is-show={isShowPopConfirm.value}
          // @ts-expect-error content 接受 JSX 元素
          content={(
            <div class="back-config-timeout-wrapper">
              <div class="back-config-timeout-content">
                <div class="back-config-timeout-input">
                  <BkInput
                    ref={timeOutInputRef}
                    v-model={timeOutValue.value}
                    maxlength={3}
                    overMaxLengthLimit={true}
                    class={isTimeEmpty.value ? 'time-empty-error' : ''}
                    placeholder={t('请输入超时时间')}
                    onInput={(value: string) => {
                      handleTimeOutInput(value);
                    }}
                    // nativeOnKeypress={(value: string) => {
                    //   value = value.replace(/\d/g, '');
                    // }}
                    suffix="s"
                    onEnter={() => handleConfirmTime()}
                  />
                </div>
                <div class="back-config-timeout-tip">{t('最大 300s')}</div>
              </div>
              {
                isTimeEmpty.value
                  ? (
                    <div class="time-empty-error">
                      {t('超时时间不能为空')}
                      {isTimeEmpty.value}
                    </div>
                  )
                  : ''
              }
            </div>
          )}
          onConfirm={() => handleConfirmTime()}
          onCancel={() => handleCancelTime()}
        >
          <i
            class="apigateway-icon icon-ag-bulk-edit edit-action"
            v-bk-tooltips={{
              content: (
                <div>
                  {t('自定义超时时间')}
                </div>
              ),
            }}
            onClick={() => handleShowPopover()}
            v-clickOutSide={(e: MouseEvent) => handleClickOutSide(e)}
          />
        </BkPopConfirm>
        <i
          class="apigateway-icon icon-ag-undo-2 refresh-icon"
          v-bk-tooltips={{
            content: (
              <div>{t('恢复初始值')}</div>
            ),
          }}
          onClick={() => handleRefreshTime()}
        />
      </div>
    </div>
  );
};

// 校验路径
const handleCheckPath = async () => {
  const params = {
    path: formData.value.path,
    backend_id: formData.value.backend.id,
    backend_path: formData.value.backend.config.path_copy ?? '',
  };
  servicesCheckData.value = await backendsPathCheck(gatewayId, params);
};

// 修改资源
const handleEditSave = async () => {
  const params: Record<string, unknown> = {
    ...formData.value,
    backend: {
      ...formData.value.backend,
      config: { ...formData.value.backend.config },
    },
  };
  // AI网关模型代理不需要这些表单项
  if (formData.value.kind === 'ai') {
    delete params.enable_websocket;
    delete params.match_subpath;
    delete params.openapi_schema;
    (params.backend as { config: Record<string, unknown> }).config = {};
  }

  if (!isAIGateway.value) {
    delete params.kind;
  }
  await updateResources(gatewayId, resourceId, params as unknown as IResourceInputSLZ);
  Message({
    message: t('更新成功'),
    theme: 'success',
  });
  nameEdit.value = false;
  descEdit.value = false;
  labelsEdit.value = false;
  frontMethodEdit.value = false;
  frontPathEdit.value = false;
  frontWsEdit.value = false;
  backMethodEdit.value = false;
  backServicesEdit.value = false;
  backPathEdit.value = false;
  emit('updated');
  getResourceDetails();
};

const handleNameBlur = (name: string) => {
  if (!name) {
    Message({
      message: t('请填写名称'),
      theme: 'warning',
    });
  }
  else if (!/^[a-zA-Z][a-zA-Z0-9_]{0,255}$|^$/.test(name)) {
    Message({
      message: t('名称由字母、数字、下划线（_）组成，首字符必须是字母，长度小于256个字符'),
      theme: 'warning',
    });
  }
  else {
    handleEditSave();
  }
};

const handleEditEnter = () => {
  nextTick(() => {
    nameInputRef.value?.blur?.();
  });
};

const toggleEdit = () => {
  nameEdit.value = true;
  nextTick(() => {
    nameInputRef.value?.focus?.();
  });
};

// 前端请求路径修改
const frontPathSubmit = () => {
  formData.value.path = formData.value.path_copy;
  formData.value.match_subpath = formData.value.match_subpath_copy;

  handleEditSave();
};

// 后端请求路径修改
const backPathSubmit = () => {
  formData.value.backend.config.path = formData.value.backend.config.path_copy ?? '';
  handleEditSave();
};

const backPathCancel = () => {
  formData.value.backend.config.path_copy = formData.value.backend.config.path;
  servicesCheckData.value = [];
  backPathEdit.value = false;
};

// 删除资源
const handleDeleteResource = async () => {
  try {
    deleteLoading.value = true;
    await deleteResources(gatewayId, formData.value.id);
    deleteConfirm.isShow = false;
    Message({
      message: t('删除成功'),
      theme: 'success',
    });
    emit('deleted-success');
  }
  finally {
    deleteLoading.value = false;
  }
};

const handleServiceNameClick = (service: { name: string }) => {
  if (!service?.name) {
    return;
  }
  router.push({
    name: 'BackendService',
    query: { name: service.name },
  });
};
</script>

<style lang="scss" scoped>
.detail-container {
  display: flex;
  flex-direction: column;

  .detail-container-content {
    flex: 1;
    min-height: 0;
    padding: 0 14px 16px;
    overflow-y: auto;

    .title {
      margin-bottom: 12px;
      font-size: 14px;
      font-weight: 700;
      color: #313238;
    }

    .label-content-grid {
      display: grid;
      font-size: 12px;
      border: 1px solid #DCDEE5;
      border-bottom: none;
      border-left: none;
      grid-template-columns: repeat(2, 1fr);

      .label-content-group {
        display: flex;
        width: 100%;
        height: 42px;
        align-items: center;
        border-bottom: 1px solid #DCDEE5;

        &.wide {
          grid-column: 1 / 3;
        }

        &.auth-info {
          height: auto;
          align-items: stretch;

          .content {
            width: 100%;
            height: auto;
            padding: 12px 16px;
            align-items: flex-start;
          }

        }

        &.service {
          grid-column: 1 / 3;
          height: auto;

          .content {
            padding-left: 0;
            flex-direction: column;
            align-items: flex-start;
          }
        }

        .label {
          display: flex;
          width: 170px;
          height: 100%;
          padding-left: 16px;
          color:#4D4F56;
          background-color: #fafbfd;
          border-right: 1px solid #DCDEE5;
          border-left: 1px solid #DCDEE5;
          align-items: center;
          flex-shrink: 0;
        }

        .content {
          display: flex;
          height: 100%;
          padding-left: 16px;
          align-items: center;

          .value-container {

            .value-cls {
              color: #313238;
              cursor: pointer;
            }

            .operate-btn {
              display: none;
            }

            &:hover {

              .value-cls {
                color: #1768ef;
              }

              .operate-btn {
                display: inline-block;
              }
            }
          }

        }
      }
    }

    .apigateway-icon {
      padding: 2px;
      font-size: 14px;
      color: #3a84ff;
      cursor: pointer;
    }

    .edit-name {
      display: flex;
      align-items: center;

      .edit-name-icon {
        padding: 2px;
        margin-left: 4px;
        font-size: 16px;
        color: #3a84ff;
        cursor: pointer;
      }
    }

    :deep(.back-config-timeout) {
      display: inline-block;

      .edit-action,
      .refresh-icon {
        margin-left: 8px;
        font-size: 16px;
        color: #3A84FF;
        vertical-align: middle;
        cursor: pointer;
      }
    }
  }

  .footer-btn-wrapper {
    display: flex;
    align-items: center;
    flex-shrink: 0;
    height: 52px;
    padding-left: 24px;
    background-color: #fff;

    // 抵消 bkui .bk-tab-content 的 10px 内边距，使顶部分隔线贯通到详情面板左右边界
    margin-inline: -10px;
    box-shadow: 0 -1px 0 0 #dcdee5;
  }
}

.auth-config {
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.auth-block {
  padding: 16px;
  background: #f5f7fa;
  border-radius: 2px;
}

.auth-view-row {
  display: flex;
  gap: 4px;
  align-items: center;

  :deep(.bk-tag) {
    margin: 0;
  }
}

.auth-view-label {
  font-size: 12px;
  line-height: 20px;
  color: #313238;
}

.auth-child-label {
  font-size: 12px;
  line-height: 20px;
  color: #63656e;
}

.auth-hint {
  margin: 4px 0 0;
  font-size: 12px;
  line-height: 18px;
  color: #979ba5;
}

.auth-child {
  padding: 0 0 0 8px;
  margin-top: 16px;
  border-left: 4px solid #dcdee5;

  &.is-disabled .auth-view-row,
  &.is-disabled .auth-child-row {
    opacity: 50%;
  }
}

.auth-child-row {
  display: flex;
  gap: 16px;
  align-items: center;
}

.auth-edit-popover {
  padding: 4px;
}

.auth-edit-actions {
  margin-top: 8px;
  text-align: right;
}
</style>
