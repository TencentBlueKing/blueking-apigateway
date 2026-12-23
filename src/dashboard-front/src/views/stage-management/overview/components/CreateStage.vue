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
  <div>
    <BkSideslider
      v-model:is-show="isShow"
      render-directive="if"
      quick-close
      :width="960"
      ext-cls="stage-sideslider"
      transfer
      @animation-end="handleAnimationEnd"
      @hidden="emit('hidden')"
    >
      <template #header>
        <div class="custom-side-header">
          <div class="title">
            {{ title }}
          </div>
          <template v-if="!isAdd">
            <span />
            <div class="subtitle">
              {{ curStageData.name }}
            </div>
          </template>
        </div>
      </template>
      <template #default>
        <BkLoading :loading="isDialogLoading">
          <!-- 新增/编辑态 -->
          <div
            v-if="actionType !== 'check'"
            class="sideslider-content"
          >
            <BkCollapse
              v-model="activeKey"
              class="service-collapse"
            >
              <BkCollapsePanel name="base-info">
                <template #header>
                  <div class="panel-header">
                    <AgIcon
                      name="down-shape"
                      :class="[activeKey?.includes('base-info') ? 'panel-header-show' : 'panel-header-hide']"
                    />
                    <div class="title">
                      {{ t('基础信息') }}
                    </div>
                  </div>
                </template>
                <template #content>
                  <div class="content">
                    <BkForm
                      ref="baseInfoRef"
                      :label-width="180"
                      :model="curStageData"
                      form-type="vertical"
                    >
                      <BkFormItem
                        :label="t('环境名称')"
                        required
                        property="name"
                        :rules="rules.name"
                      >
                        <BkInput
                          v-model="curStageData.name"
                          :placeholder="t('请输入 2-20 字符的字母、数字、连字符(-)、下划线(_)，以字母开头')"
                          :disabled="!isAdd"
                        />
                        <p class="color-#979ba5 line-height-20px text-12px mt-2px">
                          {{ t('环境唯一标识，创建后不可修改。创建网关成功后可新增环境') }}
                        </p>
                      </BkFormItem>
                      <BkFormItem label="">
                        <div class="address">
                          <label>{{ t('访问地址') }}：</label>
                          <!-- 网关名/环境名 -->
                          <span>{{ stageAddress || '--' }}</span>
                          <AgCopyButton :source="stageAddress" />
                        </div>
                      </BkFormItem>
                      <BkFormItem
                        :label="t('描述')"
                        class="mb-32px"
                      >
                        <BkInput
                          v-model="curStageData.description"
                          :placeholder="t('请输入描述')"
                        />
                      </BkFormItem>
                    </BkForm>
                  </div>
                </template>
              </BkCollapsePanel>

              <!-- Standard 后端服务 -->
              <BkCollapsePanel name="stage-config">
                <template #header>
                  <div class="panel-header">
                    <AgIcon
                      name="down-shape"
                      :class="[activeKey?.includes('stage-config') ? 'panel-header-show' : 'panel-header-hide']"
                    />
                    <div class="title">
                      {{ t('环境的后端服务配置') }}
                    </div>
                  </div>
                </template>
                <template #content>
                  <div class="stage">
                    <BkCollapse
                      v-model="activeIndex"
                      :list="curStageData.backends"
                      header-icon="right-shape"
                    >
                      <template #title="backend">
                        <span class="stage-name">
                          {{ backend.name }}
                        </span>
                      </template>
                      <template #content="backend">
                        <BkForm
                          :ref="setBackendConfigRef"
                          :label-width="180"
                          :model="backend"
                          form-type="vertical"
                        >
                          <BkFormItem
                            required
                            :label="t('负载均衡类型')"
                            class="mt-20px relative"
                            property="config.loadbalance"
                          >
                            <BkSelect
                              v-model="backend.config.loadbalance"
                              :clearable="false"
                              :placeholder="t('负载均衡类型')"
                              @change="(value: string) => handleLoadBalanceChange(value, backend.id)"
                            >
                              <BkOption
                                v-for="option in loadbalanceList"
                                :id="option.id"
                                :key="option.id"
                                :name="option.name"
                              />
                            </BkSelect>
                            <BkLink
                              class="absolute right-0 top--30px"
                              theme="primary"
                              :href="envStore.env.DOC_LINKS.LOADBALANCE"
                              target="_blank"
                              @click.prevent="openExternalLink(envStore.env.DOC_LINKS.LOADBALANCE)"
                            >
                              <AgIcon
                                name="jump"
                                size="12"
                                class="mr-4px"
                              />
                              <span class="text-12px">{{ t('帮助文档') }}</span>
                            </BkLink>
                          </BkFormItem>

                          <!-- hash_on -->
                          <BkFormItem
                            v-if="backend.config.loadbalance === 'chash'"
                            :label="t('哈希位置')"
                            property="config.hash_on"
                            required
                          >
                            <BkSelect
                              v-model="backend.config.hash_on"
                              :clearable="false"
                              :filterable="false"
                              @change="(value: string) => handleHashOnChange(value, backend.id)"
                            >
                              <BkOption
                                v-for="type in hashOnOptions"
                                :id="type.id"
                                :key="type.id"
                                :name="type.name"
                              />
                            </BkSelect>
                          </BkFormItem>

                          <KeyFormItem
                            v-if="backend.config.loadbalance === 'chash'"
                            :stage-config="backend"
                            label="Key"
                            property="config.key"
                            required
                            config-field="config"
                            @change="handleHashOnKeyChange"
                          />

                          <BkFormItem
                            v-for="(hostItem, index) of backend.config.hosts"
                            :key="index"
                            :label="t('后端服务地址')"
                            required
                            :property="`config.hosts.${index}.host`"
                            :rules="rules.host"
                            class="backend-form-item"
                            :class="[{ 'form-item-compact': index !== 0 }]"
                          >
                            <div class="host-item">
                              <BkInput
                                :key="backend.config.loadbalance"
                                v-model="hostItem.host"
                                :placeholder="t('格式: host:port')"
                              >
                                <template #prefix>
                                  <BkSelect
                                    v-model="hostItem.scheme"
                                    class="scheme-select"
                                    :clearable="false"
                                  >
                                    <BkOption
                                      v-for="(item, index1) in schemeList"
                                      :key="index1"
                                      :value="item.value"
                                      :label="item.value"
                                    />
                                  </BkSelect>
                                  <div class="slash">
                                    ://
                                  </div>
                                </template>
                                <template
                                  v-if="backend.config.loadbalance === 'weighted-roundrobin'"
                                  #suffix
                                >
                                  <BkFormItem
                                    :rules="rules.weight"
                                    :property="`config.hosts.${index}.weight`"
                                    label=""
                                    class="weight-input"
                                  >
                                    <BkInput
                                      v-model="hostItem.weight"
                                      class="input-suffix-slot"
                                      :class="[{ 'is-error': hostItem.isRoles }]"
                                      :placeholder="t('权重')"
                                      type="number"
                                      :min="1"
                                      :max="10000"
                                    />
                                  </BkFormItem>
                                </template>
                              </BkInput>

                              <AgIcon
                                name="plus-circle-shape"
                                class="ml-13px"
                                @click="() => handleAddServiceAddress(backend.name)"
                              />
                              <AgIcon
                                name="minus-circle-shape"
                                class="ml-10px"
                                :class="{ disabled: backend.config.hosts.length < 2 }"
                                @click="
                                  backend.config.hosts.length < 2 ?
                                    '' :
                                    handleDeleteServiceAddress(backend.name, index)"
                              />
                            </div>
                          </BkFormItem>

                          <BkFormItem
                            :label="t('超时时间')"
                            required
                            property="config.timeout"
                            class="timeout-form-item"
                            :rules="rules.timeout"
                            error-display-type="normal"
                          >
                            <BkInput
                              v-model="backend.config.timeout"
                              type="number"
                              :min="1"
                              :max="300"
                            >
                              <template #suffix>
                                <div
                                  class="input-group-unit"
                                  :class="locale === 'en' ? 'long' : ''"
                                >
                                  {{ t('秒') }}
                                </div>
                              </template>
                            </BkInput>
                            <p
                              class="timeout-tip"
                              :class="locale === 'en' ? 'long' : ''"
                            >
                              {{ t('最大 300 秒') }}
                            </p>
                          </BkFormItem>

                          <HealthChecks
                            v-if="featureFlagStore.flags.ENABLE_HEALTH_CHECK"
                            :ref="(el) => setHealthChecksRef(el, backend)"
                            :disabled="backend.config.hosts.length < 2"
                            :checks="backend.config.checks"
                          />
                        </BkForm>
                      </template>
                    </BkCollapse>
                  </div>
                </template>
              </BkCollapsePanel>

              <!-- AI 模型服务 -->
              <div
                v-if="gatewayStore.isAIGateway && curStageData.aiBackends?.length"
                class="pt-24px"
              >
                <BkCollapsePanel name="ai-backend-config">
                  <template #header>
                    <div class="panel-header">
                      <AgIcon
                        name="down-shape"
                        :class="[activeKey?.includes('ai-backend-config') ? 'panel-header-show' : 'panel-header-hide']"
                      />
                      <div class="title">
                        {{ t('环境的模型服务配置') }}
                      </div>
                    </div>
                  </template>
                  <template #content>
                    <BkAlert
                      class="mt-8px mx-0 mb-12px"
                      theme="info"
                    >
                      <template #icon>
                        <div class="flex items-center mr-8px">
                          <AgIcon
                            color="#3a84ff"
                            name="info"
                            size="16"
                          />
                        </div>
                      </template>
                      <template #title>
                        <div>{{ t('每个环境（Stage）单独配置，可添加多个实例做负载均衡与故障切换') }}</div>
                      </template>
                    </BkAlert>
                    <BkCollapse
                      v-model="activeAIBackendIds"
                      class="ai-backend-list"
                    >
                      <BkCollapsePanel
                        v-for="(backend, index) in curStageData.aiBackends"
                        :key="backend.id"
                        :name="backend.id"
                      >
                        <template #header>
                          <div class="ai-backend-header">
                            <AgIcon
                              name="down-shape"
                              class="ai-backend-toggle"
                              :class="activeAIBackendIds.includes(backend.id)
                                ? 'panel-header-show'
                                : 'panel-header-hide'"
                            />
                            <span class="flex-1 font-bold">{{ backend.name }}</span>
                            <BkTag :theme="getAIBackendConfigStatusMeta(backend.config).theme">
                              {{ getAIBackendConfigStatusMeta(backend.config).text }}
                            </BkTag>
                          </div>
                        </template>
                        <template #content>
                          <div class="ai-backend-content">
                            <AIBackendInstancesForm
                              :ref="(el) => setAIBackendFormRef(el, index)"
                              v-model="backend.config"
                              :apigw-id="gatewayId"
                              :backend-id="backend.id"
                              :stage-id="stageId"
                            />
                          </div>
                        </template>
                      </BkCollapsePanel>
                    </BkCollapse>
                  </template>
                </BkCollapsePanel>
              </div>
            </BkCollapse>
          </div>

          <!-- 只读态 -->
          <div
            v-else
            class="sideslider-content check-mode"
          >
            <div class="title">
              {{ t('基本信息') }}
            </div>
            <BkContainer
              class="ag-kv-box"
              :col="14"
            >
              <BkRow>
                <BkCol :span="2">
                  <label class="ag-key">{{ t('环境名称') }}: </label>
                </BkCol>
                <BkCol :span="12">
                  <div class="ag-value">
                    {{ curStageData.name }}
                  </div>
                </BkCol>
              </BkRow>

              <BkRow>
                <BkCol
                  :span="2"
                  class="mt-8px"
                >
                  <label class="ag-key">{{ t('访问地址') }}:</label>
                </BkCol>
                <BkCol :span="12">
                  <div class="ag-value address">
                    <span>{{ stageAddress || '--' }}</span>
                    <AgCopyButton :source="stageAddress" />
                  </div>
                </BkCol>
              </BkRow>
            </BkContainer>

            <template
              v-for="backend in curStageData.backends"
              :key="backend.name"
            >
              <div
                class="title truncate w-full"
                :class="{ highlighted: backend.name === selectedBackendName }"
              >
                <span>{{ `${t('后端服务')}:` }}</span>
                <span class="ml-8px">{{ backend.name }}</span>
              </div>
              <BkContainer
                class="ag-kv-box"
                :class="{ highlighted: backend.name === selectedBackendName }"
                :col="14"
              >
                <template v-if="backend.config.hosts?.length > 1">
                  <BkRow>
                    <BkCol :span="2">
                      <label class="ag-key">{{ t('负载均衡类型') }}:</label>
                    </BkCol>
                    <BkCol :span="8">
                      <div class="ag-value">
                        {{ getLoadBalanceText(backend.config.loadbalance) }}
                      </div>
                    </BkCol>
                  </BkRow>
                  <BkRow>
                    <BkCol :span="2">
                      <label class="ag-key">{{ t('哈希位置') }}:</label>
                    </BkCol>
                    <BkCol :span="8">
                      <div class="ag-value">
                        {{ backend.config.hash_on || '--' }}
                      </div>
                    </BkCol>
                  </BkRow>
                  <BkRow>
                    <BkCol :span="2">
                      <label class="ag-key">Key:</label>
                    </BkCol>
                    <BkCol :span="8">
                      <div class="ag-value">
                        {{ backend.config.key || '--' }}
                      </div>
                    </BkCol>
                  </BkRow>
                </template>
                <template
                  v-for="host in backend.config.hosts"
                  :key="host.host"
                >
                  <BkRow>
                    <BkCol :span="2">
                      <label class="ag-key">{{ t('后端服务地址') }}:</label>
                    </BkCol>
                    <BkCol :span="12">
                      <div class="ag-value">
                        {{ `${host.scheme}://${host.host}` }}
                      </div>
                    </BkCol>
                  </BkRow>
                  <BkRow v-if="backend.config.loadbalance === 'weighted-roundrobin'">
                    <BkCol :span="2">
                      <label class="ag-key">{{ t('权重') }}:</label>
                    </BkCol>
                    <BkCol :span="12">
                      <div class="ag-value">
                        {{ host.weight }}
                      </div>
                    </BkCol>
                  </BkRow>
                </template>
                <BkRow>
                  <BkCol :span="2">
                    <label class="ag-key">{{ t('超时时间') }}:</label>
                  </BkCol>
                  <BkCol :span="12">
                    <div class="ag-value">
                      {{ t('{count}秒', { count: backend.config.timeout }) }}
                    </div>
                  </BkCol>
                </BkRow>

                <template v-if="backend.config.checks && Object.keys(backend.config.checks || {}).length">
                  <template v-if="backend.config.checks.active">
                    <BkRow>
                      <BkCol :span="2" />
                      <BkCol
                        :span="12"
                        :offset="2"
                      >
                        <div class="ag-value font-bold">
                          {{ `${t('健康检查')} - ${t('主动检查')}` }}
                        </div>
                      </BkCol>
                    </BkRow>

                    <BkRow>
                      <BkCol :span="2">
                        <label class="ag-key">{{ t('类型') }}:</label>
                      </BkCol>
                      <BkCol :span="12">
                        <div class="ag-value">
                          {{ backend.config.checks.active.type }}
                        </div>
                      </BkCol>
                    </BkRow>
                    <BkRow v-if="backend.config.checks.active.type === 'https'">
                      <BkCol :span="2">
                        <label class="ag-key">{{ t('是否检查证书') }}:</label>
                      </BkCol>
                      <BkCol :span="12">
                        <div class="ag-value">
                          {{ backend.config.checks.active.https_verify_certificate ? t('是') : t('否') }}
                        </div>
                      </BkCol>
                    </BkRow>
                    <BkRow>
                      <BkCol :span="2">
                        <label class="ag-key">{{ t('超时时间(s)') }}:</label>
                      </BkCol>
                      <BkCol :span="12">
                        <div class="ag-value">
                          {{ backend.config.checks.active.timeout }}
                        </div>
                      </BkCol>
                    </BkRow>
                    <BkRow>
                      <BkCol :span="2">
                        <label class="ag-key">{{ t('并行数量') }}:</label>
                      </BkCol>
                      <BkCol :span="12">
                        <div class="ag-value">
                          {{ backend.config.checks.active.concurrency }}
                        </div>
                      </BkCol>
                    </BkRow>
                    <BkRow v-if="backend.config.checks.active.type !== 'tcp'">
                      <BkCol :span="2">
                        <label class="ag-key">{{ t('健康检查.请求路径') }}:</label>
                      </BkCol>
                      <BkCol :span="12">
                        <div class="ag-value">
                          {{ backend.config.checks.active.http_path }}
                        </div>
                      </BkCol>
                    </BkRow>

                    <template v-if="backend.config.checks.active.healthy">
                      <BkRow>
                        <BkCol :span="2" />
                        <BkCol
                          :span="12"
                          :offset="2"
                        >
                          <div class="ag-value font-bold">
                            {{ t('健康状态') }}
                          </div>
                        </BkCol>
                      </BkRow>

                      <BkRow>
                        <BkCol :span="2">
                          <label class="ag-key">{{ t('间隔时间(s)') }}:</label>
                        </BkCol>
                        <BkCol :span="12">
                          <div class="ag-value">
                            {{ backend.config.checks.active.healthy.interval }}
                          </div>
                        </BkCol>
                      </BkRow>
                      <BkRow v-if="backend.config.checks.active.type !== 'tcp'">
                        <BkCol :span="2">
                          <label class="ag-key">{{ t('状态码') }}:</label>
                        </BkCol>
                        <BkCol :span="12">
                          <div class="ag-value">
                            {{ backend.config.checks.active.healthy.http_statuses }}
                          </div>
                        </BkCol>
                      </BkRow>
                      <BkRow>
                        <BkCol :span="2">
                          <label class="ag-key">{{ t('成功次数') }}:</label>
                        </BkCol>
                        <BkCol :span="12">
                          <div class="ag-value">
                            {{ backend.config.checks.active.healthy.successes }}
                          </div>
                        </BkCol>
                      </BkRow>
                    </template>

                    <template v-if="backend.config.checks.active.unhealthy">
                      <BkRow>
                        <BkCol :span="2" />
                        <BkCol
                          :span="12"
                          :offset="2"
                        >
                          <div class="ag-value font-bold">
                            {{ t('不健康状态') }}
                          </div>
                        </BkCol>
                      </BkRow>

                      <BkRow>
                        <BkCol :span="2">
                          <label class="ag-key">{{ t('间隔时间(s)') }}:</label>
                        </BkCol>
                        <BkCol :span="12">
                          <div class="ag-value">
                            {{ backend.config.checks.active.unhealthy.interval }}
                          </div>
                        </BkCol>
                      </BkRow>
                      <BkRow v-if="backend.config.checks.active.type !== 'tcp'">
                        <BkCol :span="2">
                          <label class="ag-key">{{ t('状态码') }}:</label>
                        </BkCol>
                        <BkCol :span="12">
                          <div class="ag-value">
                            {{ backend.config.checks.active.unhealthy.http_statuses }}
                          </div>
                        </BkCol>
                      </BkRow>
                      <BkRow>
                        <BkCol :span="2">
                          <label class="ag-key">{{ t('失败次数') }}:</label>
                        </BkCol>
                        <BkCol :span="12">
                          <div class="ag-value">
                            {{
                              backend.config.checks.active.type === 'tcp'
                                ? backend.config.checks.active.unhealthy.tcp_failures
                                : backend.config.checks.active.unhealthy.http_failures
                            }}
                          </div>
                        </BkCol>
                      </BkRow>
                      <BkRow>
                        <BkCol :span="2">
                          <label class="ag-key">{{ t('超时时间(s)') }}:</label>
                        </BkCol>
                        <BkCol :span="12">
                          <div class="ag-value">
                            {{ backend.config.checks.active.unhealthy.timeouts }}
                          </div>
                        </BkCol>
                      </BkRow>
                    </template>

                    <template v-if="backend.config.checks.passive">
                      <BkRow>
                        <BkCol :span="2" />
                        <BkCol
                          :span="12"
                          :offset="2"
                        >
                          <div class="ag-value font-bold">
                            {{ `${t('健康检查')} - ${t('被动检查')}` }}
                          </div>
                        </BkCol>
                      </BkRow>

                      <BkRow>
                        <BkCol :span="2">
                          <label class="ag-key">{{ t('类型') }}:</label>
                        </BkCol>
                        <BkCol :span="12">
                          <div class="ag-value">
                            {{ backend.config.checks.passive.type }}
                          </div>
                        </BkCol>
                      </BkRow>

                      <BkRow>
                        <BkCol :span="2" />
                        <BkCol
                          :span="12"
                          :offset="2"
                        >
                          <div class="ag-value font-bold">
                            {{ t('健康状态') }}
                          </div>
                        </BkCol>
                      </BkRow>

                      <template v-if="backend.config.checks.passive.healthy">
                        <BkRow v-if="backend.config.checks.passive.type !== 'tcp'">
                          <BkCol :span="2">
                            <label class="ag-key">{{ t('状态码') }}:</label>
                          </BkCol>
                          <BkCol :span="12">
                            <div class="ag-value">
                              {{ backend.config.checks.passive.healthy.http_statuses }}
                            </div>
                          </BkCol>
                        </BkRow>
                        <BkRow>
                          <BkCol :span="2">
                            <label class="ag-key">{{ t('成功次数') }}:</label>
                          </BkCol>
                          <BkCol :span="12">
                            <div class="ag-value">
                              {{ backend.config.checks.passive.healthy.successes }}
                            </div>
                          </BkCol>
                        </BkRow>
                      </template>

                      <template v-if="backend.config.checks.passive.unhealthy">
                        <BkRow>
                          <BkCol :span="2" />
                          <BkCol
                            :span="12"
                            :offset="2"
                          >
                            <div class="ag-value font-bold">
                              {{ t('不健康状态') }}
                            </div>
                          </BkCol>
                        </BkRow>

                        <BkRow v-if="backend.config.checks.passive.type !== 'tcp'">
                          <BkCol :span="2">
                            <label class="ag-key">{{ t('状态码') }}:</label>
                          </BkCol>
                          <BkCol :span="12">
                            <div class="ag-value">
                              {{ backend.config.checks.passive.unhealthy.http_statuses }}
                            </div>
                          </BkCol>
                        </BkRow>
                        <BkRow>
                          <BkCol :span="2">
                            <label class="ag-key">{{ t('失败次数') }}:</label>
                          </BkCol>
                          <BkCol :span="12">
                            <div class="ag-value">
                              {{
                                backend.config.checks.passive.type === 'tcp'
                                  ? backend.config.checks.passive.unhealthy.tcp_failures
                                  : backend.config.checks.passive.unhealthy.http_failures
                              }}
                            </div>
                          </BkCol>
                        </BkRow>
                        <BkRow>
                          <BkCol :span="2">
                            <label class="ag-key">{{ t('超时时间(s)') }}:</label>
                          </BkCol>
                          <BkCol :span="12">
                            <div class="ag-value">
                              {{ backend.config.checks.passive.unhealthy.timeouts }}
                            </div>
                          </BkCol>
                        </BkRow>
                      </template>
                    </template>
                  </template>
                </template>
              </BkContainer>
            </template>

            <template
              v-for="modelServices of curStageData.aiBackends"
              :key="modelServices.name"
            >
              <div
                class="title truncate w-full"
                :class="{ highlighted: modelServices.name === selectedBackendName }"
              >
                <span>{{ `${t('模型服务')}:` }}</span>
                <span class="ml-8px">{{ modelServices.name }}</span>
              </div>
              <BkContainer
                class="ag-kv-box"
                :class="{ highlighted: modelServices.name === selectedBackendName }"
                :col="14"
              >
                <BkRow
                  v-for="(instance, instanceIndex) in modelServices.config.instances"
                  :key="instance.uid"
                >
                  <BkCol :span="2">
                    <label class="ag-key">{{ getAIBackendInstanceLabel(modelServices.config, instanceIndex) }}:</label>
                  </BkCol>
                  <BkCol :span="12">
                    <div class="ag-value">
                      {{ formatAIBackendInstanceSummary(instance) }}
                    </div>
                  </BkCol>
                </BkRow>
                <BkRow v-if="shouldShowAIBackendBalancer(modelServices.config)">
                  <BkCol :span="2">
                    <label class="ag-key">{{ t('负载均衡算法') }}:</label>
                  </BkCol>
                  <BkCol :span="12">
                    <div class="ag-value">
                      {{ AI_BACKEND_BALANCER_TEXT[modelServices.config.balancerAlgorithm] }}
                    </div>
                  </BkCol>
                </BkRow>
                <BkRow v-if="shouldShowAIBackendFallback(modelServices.config)">
                  <BkCol :span="2">
                    <label class="ag-key">{{ t('故障切换条件') }}:</label>
                  </BkCol>
                  <BkCol :span="12">
                    <div class="ag-value">
                      {{ modelServices.config.fallbackStrategy.map(item => AI_BACKEND_FALLBACK_TEXT[item]).join('、')
                        || t('不重试') }}
                    </div>
                  </BkCol>
                </BkRow>
                <BkRow>
                  <BkCol :span="2">
                    <label class="ag-key">{{ t('超时时间') }}:</label>
                  </BkCol>
                  <BkCol :span="12">
                    <div class="ag-value">
                      {{ t('{count}秒', { count: modelServices.config.timeout }) }}
                    </div>
                  </BkCol>
                </BkRow>
              </BkContainer>
            </template>
          </div>

          <div
            v-if="actionType !== 'check'"
            class="footer-btn-wrapper"
          >
            <BkButton
              theme="primary"
              class="w-90px"
              @click="handleConfirm"
            >
              {{ t('确定') }}
            </BkButton>
            <BkButton
              class="w-90px ml-8px"
              @click="handleCancel"
            >
              {{ t('取消') }}
            </BkButton>
          </div>

          <div
            v-show="isAdsorb"
            class="fixed-footer-btn-wrapper"
          >
            <BkButton
              theme="primary"
              class="w-88px"
              @click="handleConfirm"
            >
              {{ t('确定') }}
            </BkButton>
            <BkButton
              class="w-88px ml-8px"
              @click="handleCancel"
            >
              {{ t('取消') }}
            </BkButton>
          </div>
        </BkLoading>
      </template>
    </BkSideslider>
  </div>
</template>

<script setup lang="ts">
import type { ComponentPublicInstance } from 'vue';
import {
  createStage,
  getStageBackends,
  getStageDetail,
  updateStage,
} from '@/services/source/gateway/stage';
import { getBackendServiceList } from '@/services/source/gateway/backend';
import { Container as BkContainer, Form, Message } from 'bkui-vue';
import { cloneDeep } from 'lodash-es';
import { useEnv } from '@/stores/useEnv';
import { openExternalLink } from '@/utils/safe-open';
import { useFeatureFlag } from '@/stores/useFeatureFlag';
import { useGateway } from '@/stores/useGateway';
import KeyFormItem from '@/views/backend-services/components/KeyFormItem.vue';
import HealthChecks from '@/views/backend-services/components/health-checks/Index.vue';
import type { IExtractApiReturn } from '@/services/types/utils';
import AIBackendInstancesForm from '@/views/model-services/components/AIBackendInstancesForm.vue';
import {
  AI_BACKEND_BALANCER_TEXT,
  AI_BACKEND_FALLBACK_TEXT,
  type IAIBackendConfigFormData,
  type IAIBackendConfigFormMethod,
  type IStageAIBackendConfigOutput,
  buildStageAIBackendConfig,
  createDefaultAIBackendConfigFormData,
  createEditAIBackendConfigFormData,
  getAIBackendConfigStatusMeta,
  getAIBackendInstanceLabel,
  isAIBackendConfigTestPassed,
  shouldShowAIBackendBalancer,
  shouldShowAIBackendFallback,
} from '@/views/model-services/utils/ai-backend-config.ts';

type IStageBackend = IExtractApiReturn<typeof getStageBackends>[number];
type IStandardStageBackendConfig = Extract<IStageBackend['config'], { hosts: unknown }>;
type IAIBackendInstance = IAIBackendConfigFormData['instances'][number];

interface IStandardStageBackend {
  id: number
  name: string
  kind: 'standard'
  config: IStandardStageBackendConfig
}

interface IAIStageBackend {
  id: number
  name: string
  kind: 'ai'
  config: IAIBackendConfigFormData
}

interface ICurStageData {
  name: string
  description: string
  backends: IStandardStageBackend[]
  aiBackends: IAIStageBackend[]
}

interface IProps {
  stageId?: number
}

const { stageId = 0 } = defineProps<IProps>();

const emit = defineEmits<{
  hidden: [void]
  done: [void]
}>();

const BkRow = BkContainer.Row;
const BkCol = BkContainer.Col;

const { t, locale } = useI18n();
const route = useRoute();
const envStore = useEnv();
const gatewayStore = useGateway();
const featureFlagStore = useFeatureFlag();

// 格式化模型服务实例的摘要展示文案
const formatAIBackendInstanceSummary = (instance: IAIBackendInstance) => [
  instance.name.trim(),
  instance.provider,
  `${instance.endpointScheme}://${instance.endpoint}`,
  instance.model || '--',
].filter(Boolean).join(' | ');

const isShow = ref(false);
const isAdsorb = ref(false);
const activeKey = ref(['base-info', 'stage-config', 'ai-backend-config']);
const activeIndex = ref<number[]>([]);
const activeAIBackendIds = ref<number[]>([]);
const actionType = ref('add');
// 需要高亮的后端服务名称
const selectedBackendName = ref('');

const curStageData = ref<ICurStageData>({
  name: '',
  description: '',
  backends: [],
  aiBackends: [],
});

// 侧边loading
const isDialogLoading = ref(true);

// 获取对应Ref
const baseInfoRef = useTemplateRef('baseInfoRef');

// 默认为新建
const isAdd = ref(true);

// 负载均衡类型
const loadbalanceList = [
  {
    id: 'roundrobin',
    name: t('轮询（Round-Robin）'),
  },
  {
    id: 'weighted-roundrobin',
    name: t('加权轮询（Weighted Round-Robin）'),
  },
  {
    id: 'chash',
    name: t('一致性哈希（CHash）'),
  },
  {
    id: 'ewma',
    name: t('指数加权移动平均法（EWMA）'),
  },
  {
    id: 'least_conn',
    name: t('最小连接数（least_conn）'),
  },
];

const hashOnOptions = [
  {
    id: 'vars',
    name: 'vars',
  },
  {
    id: 'header',
    name: 'header',
  },
  {
    id: 'cookie',
    name: 'cookie',
  },
];

// scheme 类型
const schemeList = [{ value: 'http' }, { value: 'https' }];

// slider 标题
const titleTextMap: { [key: string]: string } = {
  add: t('新建环境'),
  edit: t('编辑环境'),
  check: t('查看环境'),
};

// 正则校验
const rules = {
  name: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'blur',
    },
    {
      validator(value: string) {
        const reg = /^[a-zA-Z][a-zA-Z0-9_-]{1,19}$/;
        return reg.test(value);
      },
      message: t('请输入 2-20 字符的字母、数字、连字符(-)、下划线(_)，以字母开头'),
      trigger: 'change',
    },
  ],

  host: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'blur',
    },
    {
      validator(value: string) {
        const reg = /^(?=^.{3,255}$)[a-zA-Z0-9][-a-zA-Z0-9]{0,62}(\.[a-zA-Z0-9][-a-zA-Z0-9]{0,62})*(:\d+)?$|^\[([0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}\](:\d+)?$/;
        return reg.test(value);
      },
      message: t('请输入合法Host，如：http://example.com'),
      trigger: 'blur',
    },
  ],

  weight: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'blur',
    },
  ],

  timeout: [
    {
      required: true,
      message: t('必填项'),
      trigger: 'blur',
    },
    {
      validator: (val: number) => !(val < 0 || val > 300),
      message: t('超时时间不能小于1且不能大于300'),
      trigger: 'change',
    },
  ],
};

const backendConfigFormRefs: InstanceType<typeof Form>[] = [];
const aiBackendFormRefs = ref<Array<IAIBackendConfigFormMethod | null>>([]);
const healthCheckRefMap: Record<number, InstanceType<typeof HealthChecks>> = {};

// 网关id
const gatewayId = computed(() => Number(route.params.id));

const title = computed(() => {
  return titleTextMap[actionType.value] ?? t('环境');
});

// 访问地址
const stageAddress = computed(() => {
  const keys: Record<string, string> = {
    api_name: gatewayStore.currentGateway?.name ?? '',
    stage_name: curStageData.value.name,
    resource_path: '',
  };

  let url = envStore.env.BK_API_RESOURCE_URL_TMPL;
  for (const name of Object.keys(keys)) {
    url = url?.replace(`{${name}}`, () => keys[name]);
  }
  return url;
});

watch(
  isShow,
  (v: boolean) => {
    if (v) {
      setTimeout(() => {
        controlToggle();
        observerBtnScroll();
      }, 200);
    }
    else {
      destroyEvent();
    }
  },
);

// 默认值
const defaultConfig = (): IStandardStageBackendConfig => {
  return {
    type: 'node',
    timeout: 30,
    loadbalance: 'weighted-roundrobin',
    hosts: [
      {
        scheme: 'http',
        host: '',
        weight: 100,
      },
    ],
  };
};

const setBackendConfigRef = (el: InstanceType<typeof Form>) => {
  if (el !== null) {
    backendConfigFormRefs.push(el);
  }
};

const setAIBackendFormRef = (el: Element | ComponentPublicInstance | null, index: number) => {
  if (el) {
    aiBackendFormRefs.value[index] = el as unknown as IAIBackendConfigFormMethod;
  }
};
const setHealthChecksRef = (el: Element | ComponentPublicInstance | null, backend: { id: number }) => {
  if (el && backend.id) {
    healthCheckRefMap[backend.id] = el as unknown as InstanceType<typeof HealthChecks>;
  }
};

const setStageBackendList = (backendList: IStageBackend[]) => {
  curStageData.value.backends = backendList
    .filter(backend => backend.kind === 'standard')
    .map(backend => ({
      id: backend.id,
      name: backend.name,
      kind: 'standard',
      config: backend.config as IStandardStageBackendConfig,
    }));
  curStageData.value.aiBackends = backendList
    .filter(backend => backend.kind === 'ai')
    .map(backend => ({
      id: backend.id,
      name: backend.name,
      kind: 'ai',
      config: createEditAIBackendConfigFormData(backend.config as IStageAIBackendConfigOutput),
    }));
  activeIndex.value = curStageData.value.backends.map((_, index) => index);
  activeAIBackendIds.value = curStageData.value.aiBackends.map(backend => backend.id);
};

// 新建初始化（新建）
const addInit = async () => {
  isDialogLoading.value = true;
  try {
    const [standardResult, aiResult] = await Promise.all([
      getBackendServiceList(gatewayId.value, {
        kind: 'standard',
        limit: 10000,
      }),
      getBackendServiceList(gatewayId.value, {
        kind: 'ai',
        limit: 10000,
      }),
    ]);
    curStageData.value.backends = standardResult.results.map(item => ({
      id: item.id,
      name: item.name,
      kind: 'standard',
      config: defaultConfig(),
    }));
    curStageData.value.aiBackends = aiResult.results.map(item => ({
      id: item.id,
      name: item.name,
      kind: 'ai',
      config: createDefaultAIBackendConfigFormData(),
    }));
    activeIndex.value = curStageData.value.backends.map((_, index) => index);
    activeAIBackendIds.value = curStageData.value.aiBackends.map(backend => backend.id);
  }
  finally {
    isDialogLoading.value = false;
  }
};

// 查看态初始化
const checkInit = async () => {
  isDialogLoading.value = true;
  try {
    const [data, backendList] = await Promise.all([
      getStageDetail(gatewayId.value, stageId),
      getStageBackends(gatewayId.value, stageId),
    ]);
    curStageData.value.name = data.name;
    curStageData.value.description = data.description || '';
    setStageBackendList(backendList);
  }
  finally {
    isDialogLoading.value = false;
  }
};

// 获取环境详情（编辑）
const getStageDetailFun = async () => {
  const data = await getStageDetail(gatewayId.value, stageId);
  curStageData.value.name = data.name;
  curStageData.value.description = data.description || '';
};

// 获取环境后端服务详情（编辑）
const getStageBackendList = async () => {
  isDialogLoading.value = true;
  try {
    const backendList = await getStageBackends(gatewayId.value, stageId);
    setStageBackendList(backendList);
  }
  finally {
    isDialogLoading.value = false;
  }
};

// 关闭侧边栏回调
const handleCloseSideSlider = () => {
  curStageData.value = {
    name: '',
    description: '',
    backends: [],
    aiBackends: [],
  };
  activeKey.value = ['base-info', 'stage-config', 'ai-backend-config'];
  activeIndex.value = [];
  activeAIBackendIds.value = [];
  backendConfigFormRefs.length = 0;
  aiBackendFormRefs.value = [];
  Object.keys(healthCheckRefMap).forEach((backendId) => {
    delete healthCheckRefMap[Number(backendId)];
  });
};

// 显示侧边栏
const handleShowSideslider = async (type: string, { backendName = '' } = {}) => {
  // 数据重置
  handleCloseSideSlider();
  actionType.value = type || 'add';
  // 新建环境获取当前网关下的所有后端服务进行配置
  if (type === 'add') {
    isAdd.value = true;
    await addInit();
  }
  else if (type === 'edit') {
    isAdd.value = false;
    // 编辑环境
    await Promise.all([
      getStageDetailFun(),
      // 获取对应环境下的后端服务列表
      getStageBackendList(),
    ]);
    // initSidebarFormData(curStageData.value);
  }
  else if (type === 'check') {
    isAdd.value = false;
    await checkInit();
    selectedBackendName.value = backendName;
  }
  isShow.value = true;
};

const handleLoadBalanceChange = (value: string, stageId: number) => {
  const stage = curStageData.value.backends.find((item: IStandardStageBackend) => item.id === stageId);
  if (stage) {
    if (value === 'chash') {
      stage.config.hash_on = 'vars';
      stage.config.key = 'remote_addr';
    }
    else {
      delete stage.config.hash_on;
      delete stage.config.key;
    }
  }
};

const handleHashOnChange = (value: string, stageId: number) => {
  const stage = curStageData.value.backends.find((item: IStandardStageBackend) => item.id === stageId);
  if (stage) {
    if (value === 'vars') {
      stage.config.key = 'remote_addr';
    }
    else {
      stage.config.key = '';
    }
  }
};

const handleHashOnKeyChange = (config: {
  id: number
  config?: { key?: string }
}) => {
  const stage = curStageData.value.backends.find((item: IStandardStageBackend) => item.id === config.id);
  if (stage && config.config) {
    stage.config.key = config.config.key;
  }
};

// 确定
const validateForms = async () => {
  try {
    await baseInfoRef.value.validate();
    for (const item of backendConfigFormRefs) {
      await item?.validate();
    }
  }
  catch {
    return false;
  }

  if (featureFlagStore.flags.ENABLE_HEALTH_CHECK) {
    for (let index = 0; index < curStageData.value.backends.length; index++) {
      const backend = curStageData.value.backends[index];
      const healthCheckRef = healthCheckRefMap[backend.id];
      if (healthCheckRef && !await healthCheckRef.validate()) {
        if (!activeKey.value.includes('stage-config')) {
          activeKey.value.push('stage-config');
        }
        if (!activeIndex.value.includes(index)) {
          activeIndex.value.push(index);
        }
        await nextTick();
        healthCheckRef.scrollIntoView();
        return false;
      }
    }
  }

  for (let index = 0; index < aiBackendFormRefs.value.length; index++) {
    const form = aiBackendFormRefs.value[index];
    if (form && !await form.validate()) {
      const backendId = curStageData.value.aiBackends[index]?.id;
      if (backendId && !activeAIBackendIds.value.includes(backendId)) {
        activeAIBackendIds.value.push(backendId);
      }
      return false;
    }
  }

  const untestedIndex = curStageData.value.aiBackends.findIndex((backend) => {
    return !isAIBackendConfigTestPassed(backend.config);
  });
  if (untestedIndex > -1) {
    const untestedBackend = curStageData.value.aiBackends[untestedIndex];
    if (!activeKey.value.includes('ai-backend-config')) {
      activeKey.value.push('ai-backend-config');
    }
    if (!activeAIBackendIds.value.includes(untestedBackend.id)) {
      activeAIBackendIds.value.push(untestedBackend.id);
    }
    aiBackendFormRefs.value[untestedIndex]?.expandUntested?.();
    Message({
      message: t('存在未通过连通测试的实例，请测试通过后再保存'),
      theme: 'warning',
    });
    return false;
  }
  return true;
};

const buildStageParams = () => {
  const standardBackends = cloneDeep(curStageData.value.backends);
  if (featureFlagStore.flags.ENABLE_HEALTH_CHECK && Object.keys(healthCheckRefMap).length) {
    Object.entries(healthCheckRefMap).forEach(([backendId, healthCheckRef]) => {
      const backend = standardBackends.find(item => item.id === Number(backendId));
      if (backend) {
        const checks = healthCheckRef.getValue();
        if (checks) {
          Object.assign(backend.config, { checks });
        }
      }
    });
  }

  return {
    name: curStageData.value.name,
    description: curStageData.value.description,
    backends: [
      ...standardBackends.map(backend => ({
        id: backend.id,
        config: backend.config,
      })),
      ...curStageData.value.aiBackends.map(backend => ({
        id: backend.id,
        config: buildStageAIBackendConfig(backend.config),
      })),
    ],
  };
};

const handleConfirm = async () => {
  if (!await validateForms()) {
    return;
  }
  if (isAdd.value) {
    await handleConfirmCreate();
  }
  else {
    await handleConfirmEdit();
  }
};

// 新建环境
const handleConfirmCreate = async () => {
  await createStage(gatewayId.value, buildStageParams());
  Message({
    message: t('创建成功'),
    theme: 'success',
  });
  emit('done');
  handleCloseSideSlider();
  isShow.value = false;
};

// 编辑环境
const handleConfirmEdit = async () => {
  await updateStage(gatewayId.value, stageId, buildStageParams());
  Message({
    message: t('更新成功'),
    theme: 'success',
  });
  emit('done');
  isShow.value = false;
};

const handleAnimationEnd = () => {
  handleCancel();
};

// 取消关闭侧边栏
const handleCancel = () => {
  isShow.value = false;
  // 数据重置
  handleCloseSideSlider();
};

// 添加服务地址
const handleAddServiceAddress = (name: string) => {
  curStageData.value.backends.forEach((v: IStandardStageBackend) => {
    if (v.name === name) {
      v.config.hosts.push({
        scheme: 'http',
        host: '',
        weight: 100,
      });
    }
  });
  controlToggle();
};

// 删除服务地址
const handleDeleteServiceAddress = (name: string, index: number) => {
  curStageData.value.backends.forEach((v: IStandardStageBackend) => {
    if (v.name === name) {
      v.config.hosts.splice(index, 1);
    }
  });
  controlToggle();
};

// 获取按钮底部距离
const getDistanceToBottom = (element: Element | null) => {
  const rect = element?.getBoundingClientRect();
  return Math.max(0, window?.innerHeight - (rect?.bottom ?? 0));
};

// 元素滚动判断元素是否吸顶
const controlToggle = () => {
  const el = document.querySelector('.footer-btn-wrapper');
  const bottomDistance = getDistanceToBottom(el);
  const maxDistance = 1000;
  // 是否吸附
  if (bottomDistance < 25 || bottomDistance > maxDistance) {
    isAdsorb.value = true;
    el?.classList.add('is-pinned');
  }
  else {
    isAdsorb.value = false;
    el?.classList?.remove('is-pinned');
  }
};

const getLoadBalanceText = (value: string) => {
  return loadbalanceList.find(item => item.id === value)?.name ?? '--';
};

const observerBtnScroll = () => {
  const container = document.querySelector('.bk-modal-content');
  container?.addEventListener('scroll', controlToggle);
};

const destroyEvent = () => {
  const container = document.querySelector('.bk-modal-content');
  container?.removeEventListener('scroll', controlToggle);
};

// 暴露属性
defineExpose({ handleShowSideslider });
</script>

<style lang="scss" scoped>
.stage-sideslider {
  :deep(.bk-sideslider-footer) {
    position: absolute;
    bottom: 0;
    box-shadow: 0 -1px 0 0 var(--ag-border-color);
  }

  :deep(.bk-modal-content) {
    overflow-y: auto;
    scrollbar-gutter: stable;

    .bk-form-label {
      line-height: 22px;
    }
  }
}

.sideslider-content {
  padding: 20px 34px 32px 40px;

  .host-item {
    display: flex;
    align-items: center;

    i {
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-muted);
      cursor: pointer;

      &:hover {
        color: var(--ag-text-regular);
      }

      &.disabled {
        color: var(--ag-border-color);
        cursor: not-allowed;
      }
    }

    :deep(.bk-form-error) {
      position: relative;
    }
  }

  .address {
    height: 40px;
    padding: 0 12px;
    line-height: 40px;
    background-color: var(--ag-bg-page);

    label {
      height: 22px;
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      line-height: 22px;
      color: var(--ag-text-regular);
    }

    span {
      font-size: var(--ag-font-size-base);
      color: var(--ag-text-regular);
    }

    i {
      padding: 3px;
      margin-left: 4px;
      color: var(--ag-color-primary);
      cursor: pointer;
    }
  }

  /* .weights-input { */

  /*   :deep(.bk-input--number-control) { */

  /*     display: none; */

  /*   } */

  /* } */

  &.check-mode {
    .title {
      height: 40px;
      padding: 0 8px;
      font-size: var(--ag-font-size-xs);
      font-weight: 700;
      line-height: 40px;
      color: var(--ag-text-regular);
      border-bottom: 1px solid var(--ag-border-color);

      &.highlighted {
        color: var(--ag-text-secondary);
        background-color: #cddffe;
        border-bottom: none;
        box-shadow: inset 0 -1px 0 0 var(--ag-color-primary-border);
      }
    }

    .ag-kv-box {
      padding-top: 12px;
      padding-right: 24px;
      padding-left: 0 !important;
      margin-bottom: 24px;

      .bk-grid-row {
        padding-bottom: 12px;
        margin-bottom: 0;

        .bk-grid-col {
          padding-right: 16px !important;
          padding-left: 0 !important;
        }
      }

      .ag-key {
        font-size: var(--ag-font-size-xs);
        color: var(--ag-text-secondary);
        text-align: right;
      }

      .ag-value {
        font-size: var(--ag-font-size-xs);
        color: var(--ag-text-primary);
      }

      &.highlighted {
        background-color: var(--ag-color-primary-lighter);
      }
    }
  }
}

.weight-input {
  margin-bottom: 0;
  border-left: 1px solid var(--ag-border-color-strong) !important;
}

.input-suffix-slot {
  width: 80px;
  height: 28px;
  font-size: var(--ag-font-size-xs);
  line-height: 28px;
  color: var(--ag-text-regular);
  text-align: center;
  border: none;
  box-shadow: none !important;

  :deep(.bk-input--text) {
    border-radius: 0;
  }
}

.input-group-unit {
  width: 20px;
  color: var(--ag-text-regular);
  text-align: left;
  background: var(--ag-bg-page);

  &.long {
    width: 50px;
  }
}

.scheme-select {
  width: 120px;
  overflow: hidden;
  color: var(--ag-text-regular);

  :deep(.bk-input--default) {
    border: none;
    border-right: 1px solid var(--ag-border-color-strong);
  }
}

.slash {
  padding: 0 10px;
  color: var(--ag-text-regular);
  background: var(--ag-bg-subtle);
  border-right: 1px solid var(--ag-border-color-strong);
}

.timeout-form-item {
  position: relative;
  width: 240px;

  :deep(.bk-form-content) {
    .timeout-tip {
      position: absolute;
      top: 1px;
      right: -77px;
      margin-left: 13px;
      font-size: var(--ag-font-size-xs);
      color: var(--ag-text-regular);
      white-space: nowrap;

      &.long {
        right: -110px;
      }
    }
  }
}

.form-item-compact {
  :deep(.bk-form-label) {
    display: none;
  }
}

.backend-form-item {
  margin-bottom: 18px;

  :deep(.bk-form-error) {
    position: relative;
  }

  &:last-child {
    margin-bottom: 50px !important;
    background: var(--ag-color-primary);
  }
}

.footer-btn-wrapper {
  bottom: 0;
  height: 48px;
  padding-left: 40px;
}

.fixed-footer-btn-wrapper {
  position: fixed;
  right: 0;
  bottom: 0;
  z-index: 9;
  width: 100%;
  max-width: 960px;
  padding: 10px 0 10px 40px;
  background-color: var(--ag-bg-surface);
  box-shadow: 0 -1px 0 0 var(--ag-border-color);
  transition: var(--ag-transition-base);
}

.is-pinned {
  opacity: 0%;
}

.service-collapse {
  .panel-header {
    display: flex;
    align-items: center;
    margin-bottom: 16px;
    line-height: 22px;
    cursor: pointer;

    .title {
      margin-left: 8px;
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      color: var(--ag-text-primary);
    }

    .panel-header-show,
    .panel-header-hide {
      color: var(--ag-text-regular);
      transform: rotate(0deg);
      transition: var(--ag-transition-base);
    }

    .panel-header-hide {
      transform: rotate(-90deg);
    }
  }

  :deep(.bk-collapse-content) {
    padding: 0;
  }

  .stage {
    :deep(.bk-collapse-title) {
      margin-left: 24px;
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      color: var(--ag-text-regular);
    }

    :deep(.bk-collapse-item) {
      margin-bottom: 16px;
      background-color: var(--ag-bg-page);

      .bk-collapse-header {
        height: 40px;
        line-height: 40px;
        background-color: var(--ag-bg-hover);
        border-radius: var(--ag-radius-sm);
      }

      .bk-collapse-content {
        padding: 0 32px;
      }

      &:last-child {
        margin-bottom: 0;
      }
    }

    .stage-name {
      font-size: var(--ag-font-size-base);
      font-weight: 700;
      color: var(--ag-text-regular);
    }

    :deep(.bk-collapse-icon) {
      left: 17px;
      color: var(--ag-text-muted);

      svg {
        font-size: 13px;
      }
    }
  }

  .ai-backend-list {
    :deep(.bk-collapse-item) {
      margin-bottom: 24px;
      background: var(--ag-bg-page);

      .bk-collapse-header {
        height: 40px;
        line-height: 40px;
        background: var(--ag-bg-hover);
      }

      .bk-collapse-content {
        padding: 0 32px;
      }

      &:last-child {
        margin-bottom: 0;
      }
    }
  }

  .ai-backend-header {
    box-sizing: border-box;
    display: flex;
    align-items: center;
    width: 100%;
    height: 40px;
    padding: 0 16px;
    color: var(--ag-text-secondary);
    background: var(--ag-bg-muted);

    .ai-backend-toggle {
      margin-right: 8px;
      transition: transform var(--ag-transition-base);
    }

    .panel-header-show {
      transform: rotate(0deg);
    }

    .panel-header-hide {
      transform: rotate(-90deg);
    }
  }

  .ai-backend-content {
    padding: 20px 0 24px;
    background: var(--ag-bg-page);
  }
}
</style>
