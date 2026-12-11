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
  <div
    v-if="!isImportResultVisible"
    class="import-wrapper"
  >
    <header class="steps-indicator-wrap">
      <main class="steps-indicator">
        <BkSteps
          :steps="[
            { title: t('校验文件') },
            { title: t('资源信息确认') },
          ]"
          :cur-step="curView === 'import' ? 1 : 2"
          theme="primary"
        />
      </main>
    </header>
    <!--  导入前视图，代码编辑器在此页  -->
    <div
      v-if="curView === 'import'"
      class="import-container"
    >
      <div class="import-header flex">
        <div class="flex items-center">
          <BkUpload
            theme="button"
            :custom-request="handleReq"
            class="upload-cls"
            accept=".yaml,.json,.yml"
            :size="uploadMaxSize"
            @error="handleUploadError"
          >
            <div>
              <AgIcon
                class="icon"
                name="upload"
              />
              {{ t('上传文件') }}
            </div>
          </BkUpload>
          <span class="desc">{{ t('支持 Swagger 2.0 和 OpenAPI 3.0 规范的文件，文件格式支持 JSON、YAML') }}</span>
          <span class="desc">
            <BkLink
              theme="primary"
              :href="envStore.env.DOC_LINKS.SWAGGER"
              target="_blank"
              class="text-12px"
            >
              <span class="flex items-center">
                <Share
                  width="12px"
                  height="12px"
                  fill="#3A84FF"
                  class="mr-4px"
                />{{ t('使用指引') }}
              </span>
            </BkLink>
          </span>
        </div>
        <div class="flex items-center">
          <BkForm class="flex">
            <BkFormItem
              class="mb-0!"
              :label-width="20"
            >
              <BkCheckbox
                v-model="docConfig.showDoc"
                size="small"
              >
                {{ t('生成资源文档') }}
              </BkCheckbox>
            </BkFormItem>
            <BkFormItem
              v-if="docConfig.showDoc"
              class="mb-0!"
              :label="t('文档语言')"
              required
              :label-width="120"
            >
              <BkRadioGroup
                v-model="docConfig.language"
                size="small"
              >
                <BkRadio label="zh">
                  {{ t('中文文档') }}
                </BkRadio>
                <BkRadio label="en">
                  {{ t('英文文档') }}
                </BkRadio>
              </BkRadioGroup>
            </BkFormItem>
          </BkForm>
        </div>
        <div class="flex items-center ml-auto">
          <BkButton
            theme="primary"
            text
            class="text-12px!"
            @click="handleShowExample"
          >
            {{ t('模板示例') }}
          </BkButton>
        </div>
      </div>
      <!-- 代码编辑器 -->
      <div
        ref="editorWrapRef"
        class="monaco-editor"
        :class="{ 'hide-collapse-btn': visibleErrorReasons.length < 1 }"
      >
        <BkResizeLayout
          ref="resizeLayoutRef"
          placement="bottom"
          collapsible
          :border="false"
          :max="resizeLayoutAsideMax"
          :min="resizeLayoutAsideMin"
          class="h-full!"
          :is-collapsed="isErrorConsoleCollapsed"
          @collapse-change="updateIsEditorMsgCollapsed"
        >
          <template #main>
            <div class="editor-layout-main">
              <!--  顶部编辑器工具栏 -->
              <header class="editor-toolbar">
                <span
                  class="p-10px pl-25px color-#ccc"
                >{{ t('代码编辑器') }}</span>
                <aside class="tool-items">
                  <section
                    class="tool-item"
                    :class="{ 'active': isFindPanelVisible }"
                    @click="toggleFindToolClick"
                  >
                    <AgIcon
                      name="search"
                      size="16"
                    />
                  </section>
                  <section
                    class="tool-item"
                    @click="handleFontSizeClick"
                  >
                    <AgIcon
                      name="font"
                      size="16"
                    />
                  </section>
                  <section
                    class="tool-item"
                    @click="handleFullScreenClick"
                  >
                    <AgIcon
                      name="gongneng-quanping2"
                      size="16"
                    />
                  </section>
                </aside>
              </header>
              <main
                class="editor-main-content"
                :class="{ 'show-valid-msg': isValidBannerVisible }"
              >
                <!--  编辑器本体  -->
                <EditorMonaco
                  ref="resourceEditorRef"
                  v-model="editorText"
                  @find-state-changed="(isVisible: any) => {
                    isFindPanelVisible = isVisible;
                  }"
                />
                <!--  右侧的代码 error, warning 计数器  -->
                <aside class="editor-side-bar">
                  <main class="editor-error-counters">
                    <div
                      v-bk-tooltips="{ content: `Error: ${msgAsErrorNum}`, placement: 'left' }"
                      class="error-count-item"
                      :class="{ 'active': activeCodeMsgType === 'Error' }"
                      @click="() => handleErrorCountClick('Error')"
                    >
                      <AgIcon
                        name="exclamation-circle-fill"
                        size="12"
                        class="icon mb-0! color-#EA3636"
                      />
                      <span class="num color-#EA3636">{{ msgAsErrorNum }}</span>
                    </div>
                  </main>
                  <footer class="editor-error-shifts">
                    <div
                      class="shift-btn prev"
                      @click="() => setEditorCursor('top')"
                    >
                      <CollapseLeft
                        width="18px"
                        height="18px"
                        fill="#C4C6CC"
                      />
                    </div>
                    <div
                      class="shift-btn next"
                      @click="() => setEditorCursor('bottom')"
                    >
                      <CollapseLeft
                        width="18px"
                        height="18px"
                        fill="#C4C6CC"
                      />
                    </div>
                  </footer>
                </aside>
              </main>
              <!--  底部“语法校验”按钮栏  -->
              <footer class="editor-footer-bar">
                <article
                  v-if="isValidBannerVisible"
                  class="validation-message"
                >
                  <Success
                    class="color-#34b97b"
                    width="14px"
                    height="14px"
                  />
                  <span class="msg-part msg-body">{{ t('校验通过') }}</span>
                </article>
                <article
                  v-else
                  class="editor-footer-validate-btn"
                >
                  <BkButton
                    theme="primary"
                    size="small"
                    :loading="isDataLoading"
                    :disabled="isDataLoading"
                    @click="() => handleCheckData({ changeView: false })"
                  >
                    <PlayShape />
                    {{ t('语法校验') }}
                  </BkButton>
                </article>
              </footer>
            </div>
          </template>
          <!--  底部错误信息展示  -->
          <template #aside>
            <div
              class="editor-messages-wrapper"
              :class="{ 'has-error-msg': visibleErrorReasons.length > 0 }"
            >
              <article
                v-for="(reason, index) in visibleErrorReasons"
                :key="index"
                class="editor-message"
                :class="{ 'active': activeVisibleErrorMsgIndex === index }"
                @click="() => handleErrorMsgClick(reason, index)"
              >
                <span class="msg-part msg-icon">
                  <AgIcon
                    name="exclamation-circle-fill"
                    size="12"
                    class="color-#B34747"
                  />
                </span>
                <span class="msg-part msg-host" />
                <span class="msg-part msg-body">{{ reason.message }}</span>
                <span class="msg-part msg-error-code">{{ reason.json_path }}</span>
                <span
                  v-if="reason.position"
                  class="msg-part msgPos"
                >
                  {{ `(${reason.position.lineNumber}, ${reason.position.column})` }}
                </span>
              </article>
            </div>
          </template>
        </BkResizeLayout>
      </div>
      <TmplExampleSideslider
        :is-show="isShowExample"
        @on-hidden="handleHiddenExample"
      />
    </div>
    <!--  导入后视图  -->
    <div
      v-else
      class="imported-resources-wrap"
    >
      <header class="res-counter-banner">
        <main>
          <AgIcon
            name="info"
            size="16"
            class="mr-5px color-#3A84FF"
          />
          <span>{{ t('共') }}<span class="font-bold px-5px">{{ tableData.length }}</span>{{ t('个资源，新增') }}<span
            class="font-bold color-#34d97b px-5px"
          >{{ resourcesToAdd.length }}</span>{{ t('个，更新') }}<span
            class="font-bold color-#ffb400 px-5px"
          >{{ resourcesToUpdate.length }}</span>{{ t('个，配置未变化') }}<span
            class="font-bold color-#63656e px-5px"
          >{{ tableDataUnchanged.length }}</span>{{ t('个，取消导入') }}<span class="font-bold color-#ff5656 px-5px">{{
            tableDataUnchecked.length
          }}</span>{{ t('个') }}</span>
        </main>
        <aside>
          <BkButton
            text
            theme="primary"
            @click="handleRecoverAllRes"
          >
            <AgIcon
              name="undo-2"
              size="16"
              class="mr-4px color-#3A84FF"
            />
            {{ t('恢复取消导入的资源') }}
          </BkButton>
        </aside>
      </header>
      <section class="res-content-wrap">
        <BkCollapse
          v-model="panelNamesList"
          class="collapse-cls"
          use-card-theme
        >
          <!--  新增的资源  -->
          <BkCollapsePanel name="add">
            <template #header>
              <div
                ref="panelHeadAddRef"
                class="panel-header"
              >
                <main class="flex items-center">
                  <AngleUpFill
                    :class="[panelNamesList.includes('add') ? 'panel-header-show' : 'panel-header-hide']"
                  />
                  <div class="title">
                    {{ t('新增的资源（共') }}
                    <span class="color-#34b97b">{{ resourcesToAdd.length }}</span>
                    {{ t('个）') }}
                  </div>
                </main>
                <aside @click.stop.prevent>
                  <BkInput
                    v-model="filterInputAddClone"
                    clearable
                    :placeholder="t('请输入资源名称/路径，按Enter搜索')"
                    class="w-578px!"
                    @enter="() => filterData('add')"
                    @clear="() => filterData('add')"
                  >
                    <template #prefix>
                      <aside
                        class="flex items-center ml-10px"
                        @click="() => filterData('add')"
                      >
                        <AgIcon name="search" />
                      </aside>
                    </template>
                  </BkInput>
                </aside>
              </div>
            </template>
            <template #content>
              <div class="pb-24px">
                <!--  新增资源 table  -->
                <TableResToAction
                  v-model:temp-auth-config="tempAuthConfig"
                  v-model:temp-public-config="tempPublicConfig"
                  action="add"
                  :table-data="tableDataToAdd"
                  :keyword="filterInputAdd"
                  :doc-config="docConfig"
                  :is-ai-gateway="isAIGateway"
                  @show-row-doc="handleShowResourceDoc"
                  @show-row-plugin="handleShowPluginsSlider"
                  @show-row-edit="handleEdit"
                  @toggle-row-unchecked="toggleRowUnchecked"
                  @confirm-auth-config="handleConfirmAuthConfigPopConfirm"
                  @confirm-pub-config="handleConfirmPublicConfigPopConfirm"
                  @confirm-doc-config="handleConfirmDocConfigPopConfirm"
                  @clear-filter="clearFilterInput"
                />
              </div>
            </template>
          </BkCollapsePanel>
          <!--  更新的资源  -->
          <BkCollapsePanel name="update">
            <template #header>
              <div
                ref="panelHeadUpdateRef"
                class="panel-header"
              >
                <main class="flex items-center">
                  <AngleUpFill
                    :class="[panelNamesList.includes('update') ? 'panel-header-show' : 'panel-header-hide']"
                  />
                  <div class="title">
                    {{ t('更新的资源（共') }}
                    <span class="color-#ffb400">{{ resourcesToUpdate.length }}</span>
                    {{ t('个）') }}
                  </div>
                </main>
                <aside @click.stop.prevent>
                  <BkInput
                    v-model="filterInputUpdateClone"
                    clearable
                    :placeholder="t('请输入资源名称/路径，按Enter搜索')"
                    class="w-578px!"
                    @enter="() => filterData('update')"
                    @clear="() => filterData('update')"
                  >
                    <template #prefix>
                      <aside
                        class="flex items-center ml-10px"
                        @click="() => filterData('update')"
                      >
                        <AgIcon name="search" />
                      </aside>
                    </template>
                  </BkInput>
                </aside>
              </div>
            </template>
            <template #content>
              <div class="pb-24px">
                <!--  更新资源 table  -->
                <TableResToAction
                  v-model:temp-auth-config="tempAuthConfig"
                  v-model:temp-public-config="tempPublicConfig"
                  action="update"
                  :table-data="tableDataToUpdate"
                  :keyword="filterInputUpdate"
                  :is-ai-gateway="isAIGateway"
                  @show-row-doc="handleShowResourceDoc"
                  @show-row-plugin="handleShowPluginsSlider"
                  @show-row-edit="handleEdit"
                  @toggle-row-unchecked="toggleRowUnchecked"
                  @confirm-auth-config="handleConfirmAuthConfigPopConfirm"
                  @confirm-pub-config="handleConfirmPublicConfigPopConfirm"
                  @clear-filter="clearFilterInput"
                />
              </div>
            </template>
          </BkCollapsePanel>
          <!--  配置未变化的资源仅展示，不参与导入  -->
          <BkCollapsePanel
            name="unchanged"
            class="unchanged-resources-panel"
          >
            <template #header>
              <div
                ref="panelHeadUnchangedRef"
                class="panel-header"
              >
                <main class="flex items-center">
                  <AngleUpFill
                    :class="[panelNamesList.includes('unchanged') ? 'panel-header-show' : 'panel-header-hide']"
                  />
                  <div class="title">
                    {{ t('配置未变化（共') }}
                    <span class="color-#63656e">{{ tableDataUnchanged.length }}</span>
                    {{ t('个）') }}
                  </div>
                </main>
              </div>
            </template>
            <template #content>
              <div class="pb-24px">
                <TableResToUncheck
                  :table-data="tableDataUnchanged"
                  :is-ai-gateway="isAIGateway"
                  :show-doc="docConfig.showDoc"
                  readonly
                />
              </div>
            </template>
          </BkCollapsePanel>
          <!--  不导入的资源  -->
          <BkCollapsePanel name="uncheck">
            <template #header>
              <div
                ref="panelHeadUncheckRef"
                class="panel-header"
              >
                <main class="flex items-center">
                  <AngleUpFill
                    :class="[panelNamesList.includes('uncheck') ? 'panel-header-show' : 'panel-header-hide']"
                  />
                  <div class="title">
                    {{ t('不导入的资源（共') }}
                    <span class="color-#ff5656">{{ tableDataUnchecked.length }}</span>
                    {{ t('个）') }}
                  </div>
                </main>
              </div>
            </template>
            <template #content>
              <div class="pb-24px">
                <TableResToUncheck
                  :table-data="tableDataUnchecked"
                  :is-ai-gateway="isAIGateway"
                  @show-row-doc="handleShowResourceDoc"
                  @show-row-plugin="handleShowPluginsSlider"
                  @toggle-row-unchecked="toggleRowUnchecked"
                />
              </div>
            </template>
          </BkCollapsePanel>
        </BkCollapse>
      </section>
    </div>
    <footer class="page-actions-wrap">
      <main class="page-actions">
        <BkButton
          v-bk-tooltips="{
            content: isCodeModified ? t('请先进行语法检测') : t('请先修复报错信息后再导入'),
            disabled: isCodeValid && !isCodeModified,
          }"
          :theme="curView === 'import' ? 'primary' : ''"
          :loading="isDataLoading"
          :disabled="curView === 'import' && !isCodeValid"
          @click="handleCheckData"
        >
          {{ curView === 'import' ? t('下一步') : t('上一步') }}
        </BkButton>
        <span
          v-if="curView === 'resources'"
          v-bk-tooltips="{
            content: t('请确认导入的资源'),
            disabled: (resourcesToAdd.length < 1) && (resourcesToUpdate.length < 1),
          }"
        >
          <BkButton
            theme="primary"
            type="button"
            :disabled="(resourcesToAdd.length < 1) && (resourcesToUpdate.length < 1)"
            :loading="isImportLoading"
            @click="showImportConfirmDialog"
          >
            {{ t('确定导入') }}
          </BkButton>
        </span>
        <BkButton @click="goBack">
          {{ t('取消') }}
        </BkButton>
      </main>
    </footer>
    <!--  编辑资源侧栏  -->
    <EditImportResourceSideSlider
      :resource="editingResource"
      :is-slider-show="isSliderShow"
      @on-hidden="handleEditSliderHidden"
      @submit="handleEditSubmit"
    />
    <!--  导入确认弹窗  -->
    <BkDialog
      v-model:is-show="isImportConfirmDialogVisible"
      class="custom-main-dialog"
      width="400"
      mask-close
    >
      <div class="dialog-content">
        <div class="dialog-title">
          {{ t('确认导入资源？') }}
        </div>
        <div class="dialog-main">
          <header class="apigateway-name">
            {{ t('网关：') }}<span class="text">{{ gatewayStore.currentGateway!.name }}</span>
          </header>
          <main class="import-tips">
            {{ t('将新增') }}
            <span class="font-bold color-#34b97b">{{ resourcesToAdd.length }}</span>
            {{ t('条资源，更新覆盖') }}
            <span class="font-bold color-#ffb400-c">{{ resourcesToUpdate.length }}</span>
            {{ t('条资源') }}
          </main>
        </div>
        <div class="dialog-footer">
          <BkButton
            theme="primary"
            @click="handleImportResource"
          >
            {{ t('确定导入') }}
          </BkButton>
          <BkButton
            class="ml-10px"
            @click="isImportConfirmDialogVisible = false"
          >
            {{ t('取消') }}
          </BkButton>
        </div>
      </div>
    </BkDialog>
    <!-- 文档侧边栏 -->
    <ResourceDocSlider
      v-model="isResourceDocSliderVisible"
      :resource="(editingResource as any)"
      :show-footer="false"
      :show-create-btn="false"
      :is-preview="!editingResource.id"
      :preview-lang="docConfig.language"
    />
    <!--  查看插件侧边栏  -->
    <PluginPreviewSideSlider
      :plugins="(editingResource.plugin_configs as any)"
      :is-slider-show="isPluginsSliderShow"
      @on-hidden="isPluginsSliderShow = false"
    />
  </div>
  <!--  导入结果展示页  -->
  <div
    v-else
    class="import-result-wrapper"
  >
    <!--  导入中  -->
    <article
      v-if="isImportLoading"
      class="content-wrap loading"
    >
      <main class="content-main">
        <BkLoading
          mode="spin"
          theme="primary"
          loading
        >
          <div class="w-full h-48px" />
        </BkLoading>
        <section class="title">
          {{ t('正在导入') }}
          <span class="font-bold">{{ resourcesToAdd.length + resourcesToUpdate.length }}</span>
          {{ t('个资源，请稍等...') }}
        </section>
      </main>
      <footer class="content-footer">
        <span>{{ t('新增了') }}
          <span
            class="font-bold color-#34d97b px-5px"
          >{{ resourcesToAdd.length }}</span>{{ t('个，更新') }}
          <span
            class="font-bold color-#ffb400 px-5px"
          >{{ resourcesToUpdate.length }}</span>{{ t('个资源') }}
        </span>
      </footer>
    </article>
    <!--  导入成功  -->
    <article
      v-else-if="isImportSucceeded"
      class="content-wrap success"
    >
      <main class="content-main">
        <Success
          width="64px"
          height="64px"
          fill="#2DCB56"
        />
        <section class="title">
          {{ t('成功导入') }}
          <span class="font-bold">{{ resourcesToAdd.length + resourcesToUpdate.length }}</span>
          {{ t('个资源') }}
        </section>
      </main>
      <footer class="content-footer">
        <span>{{ t('新增了') }}
          <span
            class="font-bold color-#34d97b px-5px"
          >{{ resourcesToAdd.length }}</span>{{ t('个，更新') }}
          <span
            class="font-bold color-#ffb400 px-5px"
          >{{ resourcesToUpdate.length }}</span>{{ t('个资源，为了后续导入方便，请及时下载最新的资源文件') }}
        </span>
        <span
          class="download-btn"
          @click="isDownloadDialogShow = true"
        ><AgIcon
          name="download"
          class="btn-icon"
        />{{
          t('下载资源文件')
        }}</span>
        <span>{{ t('（包含所有资源）') }}</span>
      </footer>
      <section class="actions">
        <BkButton
          theme="primary"
          @click="goBack"
        >
          {{
            t('返回查看')
          }}
        </BkButton>
        <!--        <BkButton @click="goBack()"> -->
        <!--          {{ -->
        <!--            t('继续导入') -->
        <!--          }} -->
        <!--        </BkButton> -->
      </section>
    </article>
    <!--  导入失败  -->
    <article
      v-else
      class="content-wrap fail"
    >
      <main class="content-main">
        <Close
          width="64px"
          height="64px"
          fill="#EA3636"
        />
        <section class="title">
          {{ t('资源导入失败') }}
        </section>
      </main>
      <section class="actions">
        <BkButton
          theme="primary"
          @click="handleImportResource"
        >
          {{
            t('失败重试')
          }}
        </BkButton>
        <BkButton @click="handleReturnClick">
          {{
            t('返回修改配置')
          }}
        </BkButton>
      </section>
      <section
        v-if="importErrorMsg"
        class="error-msg"
      >
        <BkAlert
          theme="error"
          :title="importErrorMsg"
          closable
          class="w-800px"
        />
      </section>
    </article>
    <!--  下载 dialog  -->
    <DownloadDialog v-model="isDownloadDialogShow" />
  </div>
</template>

<script setup lang="tsx">
import { InfoBox, Message, ResizeLayout } from 'bkui-vue';

// 此组件使用 TSX，通过 import { useRouter } from 'vue-router' 引入的路由api无法正常工作
// 请改用下面的写法：
// 引入：
// import useTsxRouter from './hooks/useTsxRouter';
// 使用：
// const { useRouter, onBeforeRouteLeave } = useTsxRouter();
// const router = useRouter();

// import useTsxRouter from './hooks/useTsxRouter';
import EditorMonaco from '@/components/ag-editor/Index.vue';
import { RESOURCE_IMPORT_EXAMPLE } from '@/constants';
import { getStrFromFile, messageError } from '@/utils';
import { checkResourceImport, importResource } from '@/services/source/resource';
import type { IResourceImportCheckInputSLZ } from '@/services/types/body/post/gateways';
import TmplExampleSideslider from '../components/TmplExampleSideslider.vue';
import {
  AngleUpFill,
  Close,
  CollapseLeft,
  PlayShape,
  Share, Success,
} from 'bkui-vue/lib/icon';
import yaml from 'js-yaml';
import { JSONPath } from 'jsonpath-plus';
import { escapeRegExp, isObject } from 'lodash-es';
import type { IPosition } from 'monaco-editor';
import type { CodeErrorMsgType, ErrorReasonType } from '@/types/common';
import EditImportResourceSideSlider from './components/EditImportResourceSideSlider.vue';
import DownloadDialog from './components/DownloadDialog.vue';
import PluginPreviewSideSlider from './components/PluginPreviewSideSlider.vue';
import ResourceDocSlider from '../../components/ResourceDocSlider.vue';
import {
  type ActionType,
  type ILocalImportedResource,
  type ResourceChangeType,
} from '@/types/resource';
import TableResToAction from './components/TableResToAction.vue';
import TableResToUncheck from './components/TableResToUncheck.vue';
import { useParentElement } from '@vueuse/core';
import {
  useEnv,
  useGateway,
} from '@/stores';

type CodeErrorResponse = {
  code: string
  data: {
    json_path: string
    message: string
  }[]
  details: any[]
  message: string
};

export interface IDocConfig {
  showDoc: boolean
  language: 'zh' | 'en'
}

interface IProps { gatewayId?: number }

const { gatewayId = 0 } = defineProps<IProps>();

// const { useRouter, onBeforeRouteLeave } = useTsxRouter();
const { t } = useI18n();
const router = useRouter();
const envStore = useEnv();
const gatewayStore = useGateway();

const editorText = ref<string>(RESOURCE_IMPORT_EXAMPLE.content);
const resourceEditorRef = ref<InstanceType<typeof EditorMonaco>>(); // 实例化
const docConfig = ref<IDocConfig>({
  showDoc: true,
  language: 'zh',
});
const isDataLoading = ref(false);
// 代码校验是否通过
const isCodeValid = ref(false);
// 代码校验后是否修改过代码
const isCodeModified = ref(true);
const isImportLoading = ref(false);
// 是否展示导入结果页（loading、success、fail）
const isImportResultVisible = ref(false);
// 导入是否成功
const isImportSucceeded = ref(false);
const curView = ref<'import' | 'resources'>('import'); // 当前页面
const tableData = ref<ILocalImportedResource[]>([]);
// 变更类型仅用于当前页分区，不附加到后续预览、编辑或提交的资源数据中。
const resourceChangeTypes = ref<Record<number, ResourceChangeType>>({});

// 选中的代码错误提示 Tab，默认展示 all 即全部类型的错误提示
const activeCodeMsgType = ref<CodeErrorMsgType>('All');
// 记录代码错误消息
const errorReasons = ref<ErrorReasonType[]>([]);
const isFindPanelVisible = ref(false);
// 资源确认页的 collapse 面板列表
const panelNamesList = ref(['add', 'update', 'unchanged', 'uncheck']);
// 资源确认页的 collapse 面板标题，稍后添加样式要用
const panelHeadAddRef = ref<HTMLDivElement | null>(null);
const panelHeadUpdateRef = ref<HTMLDivElement | null>(null);
const panelHeadUnchangedRef = ref<HTMLDivElement | null>(null);
const panelHeadUncheckRef = ref<HTMLDivElement | null>(null);

const isImportConfirmDialogVisible = ref(false);
const isResourceDocSliderVisible = ref(false);
const isValidBannerVisible = ref(false);

const editingResource = ref<ILocalImportedResource>({
  name: '',
  description: '',
  label_ids: [],
  labels: [],
  auth_config: {
    auth_verified_required: true,
    app_verified_required: true,
    resource_perm_required: true,
  },
  is_public: true,
  allow_apply_permission: true,
  _localId: -1,
  _unchecked: false,
});
const isSliderShow = ref(false);
const isPluginsSliderShow = ref(false);

// 编辑器所在的 resize-layout
const resizeLayoutRef = ref<InstanceType<typeof ResizeLayout> | null>(null);
// 错误内容信息面板是否折叠
const isErrorConsoleCollapsed = ref(true);
// resizeLayout 拉伸区高度范围
const resizeLayoutAsideMax = ref(100);
const resizeLayoutAsideMin = ref(50);

// 导入失败消息
const importErrorMsg = ref('');
// 导入成功后的下载资源 dialog 是否可视
const isDownloadDialogShow = ref(false);

const filterInputAdd = ref('');
const filterInputAddClone = ref('');
const filterInputUpdate = ref('');
const filterInputUpdateClone = ref('');

const isAIGateway = computed(() => gatewayStore.isAIGateway);

// 提交与统计使用完整的待导入集合，不受表格搜索条件影响。
const resourcesToImport = computed(() => tableData.value.filter(data =>
  !data._unchecked && resourceChangeTypes.value[data._localId] !== 'unchanged'));

const resourcesToAdd = computed(() => resourcesToImport.value.filter(data =>
  resourceChangeTypes.value[data._localId] === 'add'));

const resourcesToUpdate = computed(() => resourcesToImport.value.filter(data =>
  resourceChangeTypes.value[data._localId] === 'update'));

// 展示在“新增的资源”一栏的资源
const tableDataToAdd = computed(() => {
  return resourcesToAdd.value.filter((data) => {
    return data.name?.includes(filterInputAdd.value) || data.path?.includes(filterInputAdd.value);
  });
});

// 展示在“更新的资源”一栏的资源
const tableDataToUpdate = computed(() => {
  return resourcesToUpdate.value.filter((data) => {
    return data.name?.includes(filterInputUpdate.value) || data.path?.includes(filterInputUpdate.value);
  });
});

const tableDataUnchanged = computed(() => tableData.value.filter(data =>
  resourceChangeTypes.value[data._localId] === 'unchanged'));

// 被取消导入的资源
const tableDataUnchecked = computed(() => {
  return tableData.value.filter(data => data._unchecked && resourceChangeTypes.value[data._localId] !== 'unchanged');
});

// 可视的错误消息，实际要渲染到编辑器视图的数据
const visibleErrorReasons = computed(() => {
  if (activeCodeMsgType.value === 'All') return errorReasons.value;

  if (activeCodeMsgType.value === 'Error') {
    return errorReasons.value.filter((r: any) => r.level === 'Error');
  }

  if (activeCodeMsgType.value === 'Warning') {
    return errorReasons.value.filter((r: any) => r.level === 'Warning');
  }
  return [];
});

const msgAsErrorNum = computed(() => {
  return errorReasons.value.filter((r: any) => r.level === 'Error').length;
});

// const msgAsWarningNum = computed(() => {
//   return errorReasons.value.filter(r => r.level === 'Warning').length;
// });

// 上传文件大小限制，单位 mb
const uploadMaxSize = 10;

// 代码有变化时重置校验状态
watch(editorText, () => {
  isCodeValid.value = false;
  isCodeModified.value = true;
  isValidBannerVisible.value = false;
  activeVisibleErrorMsgIndex.value = -1;
});

// 返回编辑器页时自动折叠错误消息
watch(curView, async (newCurView: any, oldCurView: any) => {
  if (newCurView === 'import' && oldCurView === 'resources') {
    await nextTick(() => {
      isErrorConsoleCollapsed.value = true;
      isEditorMsgCollapsed = true;
    });
  }
  else if (newCurView === 'resources' && oldCurView === 'import') {
    // 从编辑器页进入资源结果确认页时会走到这里
    // 给 collapse 表头添加固定样式
    await nextTick(() => {
      [
        useParentElement(panelHeadAddRef),
        useParentElement(panelHeadUpdateRef),
        useParentElement(panelHeadUnchangedRef),
        useParentElement(panelHeadUncheckRef),
      ].forEach((parentEl) => {
        parentEl.value?.classList.add('panel-head-sticky-top');
      });
    });
  }
});

watch(filterInputAddClone, () => {
  if (filterInputAddClone.value === '') {
    filterInputAdd.value = '';
  }
});

watch(filterInputUpdateClone, () => {
  if (filterInputUpdateClone.value === '') {
    filterInputUpdate.value = '';
  }
});

// 进入页面默认折叠编辑器错误消息栏
onMounted(() => {
  // 设置拉伸区高度范围
  const editorViewportHeight = resizeLayoutRef.value?.$el.clientHeight - 92;
  resizeLayoutAsideMax.value = Math.floor(editorViewportHeight * 0.8);
  resizeLayoutAsideMin.value = Math.ceil(editorViewportHeight * 0.2);
  // 更改编辑器主题和行号左边的提示列(glyph margin)
  resourceEditorRef.value?.setTheme('import-theme');
  resourceEditorRef.value?.updateOptions({ glyphMargin: true });
});

// 监听路由离开，提示用户是否要在导入中离开
onBeforeRouteLeave((to, from, next) => {
  // 如果正在导入中...
  if (isImportResultVisible.value && isImportLoading.value) {
    InfoBox({
      title: t('确认离开当前页？'),
      subTitle: t('离开将会导致未保存信息丢失'),
      confirmText: t('离开'),
      cancelText: t('取消'),
      onConfirm() {
        next();
      },
      onClose() {
        return false;
      },
    });
  }
  else next();
});

// 设置editor的内容
const setEditValue = () => {
  nextTick(() => {
    resourceEditorRef.value?.setValue(editorText.value);
  });
};

// 自定义上传方法
const handleReq = (res: any) => {
  const { file } = res;
  const reg = '.*\\.(json|yaml|yml)';
  if (!file.name.match(reg)) {
    Message({
      theme: 'error',
      message: t('仅支持 json, yaml 格式'),
    });
    return;
  }
  // 读取文件内容并赋值给编辑器
  getStrFromFile(file)
    .then((res: any) => {
      editorText.value = res;
      setEditValue();
    })
    .then(() => {
      handleCheckData({ changeView: false });
    });
};

const handleUploadError = (_1: any, _2: any, error: { message: string }) => {
  if (error.message === 'invalid file size') {
    messageError(t('文件大小超过{size}MB', { size: uploadMaxSize }));
  }
};

// 下一步需要检查数据
const handleCheckData = async ({ changeView }: { changeView: boolean }) => {
  const _changeView = changeView ?? true;
  // 上一步按钮功能
  if (curView.value === 'resources') {
    curView.value = 'import';
    return;
  }
  if (!editorText.value) {
    Message({
      theme: 'error',
      message: t('请输入Swagger内容'),
    });
  }
  try {
    isDataLoading.value = true;
    // 清空编辑器高亮样式和所有下划波浪线
    resourceEditorRef.value?.clearDecorations();
    resourceEditorRef.value?.clearMarkers();
    errorReasons.value = [];
    // 重置可视错误消息类型
    activeCodeMsgType.value = 'All';
    const params: IResourceImportCheckInputSLZ = {
      content: editorText.value,
      allow_overwrite: true,
    };
    if (_changeView) {
      params.include_change_type = true;
    }
    // 如果勾选了资源文档
    if (docConfig.value.showDoc) {
      params.doc_language = docConfig.value.language;
    }
    // 配置是否显示错误 Message，只校验代码时不显示，改为展示在编辑器的错误消息栏中
    const interceptorConfig = _changeView ? {} : { catchError: true };
    const res = await checkResourceImport(gatewayId, params, interceptorConfig);
    resourceChangeTypes.value = {};
    tableData.value = res.map(({ change_type, ...data }, index) => {
      resourceChangeTypes.value[index] = change_type ?? (data.id === null ? 'add' : 'update');
      return {
        ...data,
        _unchecked: false, // 标记是否不导入
        _localId: index, // 给一个本地id以识别修改了哪一条数据
      };
    });
    isCodeValid.value = true;
    isValidBannerVisible.value = true;
    // 折叠错误消息栏
    if (!isEditorMsgCollapsed) {
      await nextTick(() => {
        isErrorConsoleCollapsed.value = true;
      });
    }
    // 判断是否跳转，默认为是
    if (_changeView) {
      curView.value = 'resources';
    }
  }
  catch (err: unknown) { // 校验失败会走到这里
    console.log(err);
    isCodeValid.value = false;
    isValidBannerVisible.value = false;
    const error = (err as any).error as CodeErrorResponse;
    // 如果是内容错误
    if (error?.code === 'INVALID' && error?.message === 'validate fail') {
      const editorJsonObj = yaml.load(editorText.value, { json: true }) as object;
      const errData: {
        json_path: string
        message: string
      }[] = error.data ?? [];
      errorReasons.value = errData.map((err): ErrorReasonType => {
        if (err.json_path !== '$' && err.json_path !== '') {
          // 从 jsonpath 提取路径组成数组，去掉开头的 $
          let paths = JSONPath.toPathArray(err.json_path)
            .slice(1);
          // 找到 jsonpath 指向的值
          let pathValue = JSONPath(err.json_path, editorJsonObj, undefined, undefined)[0] ?? null;
          // 当获取 json_path 指向的值失败时，检查是不是因为 json_path 中有大写的 http method
          if (pathValue === null) {
            const httpMethods = ['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS', 'HEAD'];
            // 把 json_path 中的大写 method 规范化为小写的
            if (paths.some(item => httpMethods.includes(item))) {
              paths = paths.map(item => (httpMethods.includes(item) ? item.toLowerCase() : item));
              pathValue = JSONPath(`$.${paths.join('.')}`, editorJsonObj, undefined, undefined)[0] ?? null;
            }
          }
          // 提取后端错误消息中第一个用引号包起来的字符串，它常常就是代码错误所在
          const quotedValue = getFirstQuotedValue(err.message);
          const stringToFind = '';
          // jsonpath 指向的键名
          const lastPath = paths[paths.length - 1];
          // 记录正则匹配到的起始位置，从 0 开始，没有匹配项时为 -1
          let offset = -1;
          // 用于搜索的正则
          let regex: RegExp | null = null;
          // 匹配项在 editor 中的 Position
          let position: IPosition | null = null;
          // 生成用于搜索 jsonpath 所在行的正则
          // 判断 jsonpath 指向的是否为数组成员，是的话传入倒数第二个 path
          const isInteger = Number.isInteger(Number(lastPath)) && lastPath.trim() !== '';
          const objKey = isInteger ? paths[paths.length - 2] : lastPath;

          try {
            regex = getRegexFromObj({
              objKey,
              objValue: pathValue,
            });

            offset = resourceEditorRef.value?.getValue()
              ?.search(regex) ?? -1;
          }
          catch {
            return {
              json_path: err.json_path,
              message: err.message ?? t('未知错误'),
              level: 'Error',
            };
          }
          // 用 editor 的 api 找到 Position
          if (offset > -1) {
            position = resourceEditorRef.value?.getModel()
              ?.getPositionAt(offset) ?? null;
          }
          return {
            paths,
            quotedValue,
            pathValue,
            stringToFind,
            offset,
            regex,
            position,
            json_path: err.json_path,
            message: err.message,
            isDecorated: false,
            level: 'Error',
          } as any;
        }
        return {
          json_path: err.json_path,
          message: err.message ?? t('未知错误'),
          level: 'Error',
        };
      });
    }
    else {
      // 其他错误会走到这里，包括格式错误等等
      errorReasons.value.push({
        message: error?.message ?? t('未知错误'),
        level: 'Error',
      });
    }
    // console.log('errorReasons:');
    // console.log(errorReasons.value);
    // 更新编辑器高亮样式和下划波浪线
    updateEditorDecorations();
    updateEditorMarkers();
    // 展开错误消息栏
    if (isErrorConsoleCollapsed.value) {
      await nextTick(() => {
        isErrorConsoleCollapsed.value = false;
      });
    }
  }
  finally {
    isDataLoading.value = false;
    isCodeModified.value = false;
    activeVisibleErrorMsgIndex.value = -1;
  }
};

// 唤出确认导入Dialog
const showImportConfirmDialog = () => {
  if (!resourcesToImport.value.length) {
    return;
  }
  isImportConfirmDialogVisible.value = true;
};

// 确认导入
const handleImportResource = async () => {
  isImportConfirmDialogVisible.value = false;
  if (!resourcesToImport.value.length) {
    return;
  }
  try {
    isImportLoading.value = true;
    isImportResultVisible.value = true;
    const import_resources = resourcesToImport.value
      .map((e: any) => {
        // eslint-disable-next-line @typescript-eslint/no-unused-vars
        const { _unchecked, _localId, backend, ...restOfResource } = e; // 去掉_unchecked 和 _localId 属性，不要发到后端
        return {
          ...restOfResource,
          backend_config: backend.config ? { ...backend.config } : null,
          backend_name: backend.name,
        };
      });
    const params = { import_resources };
    // 如果勾选了资源文档，传入 doc_language
    if (docConfig.value.showDoc) {
      Object.assign(params, { doc_language: docConfig.value.language });
    }
    await importResource(gatewayId, params);
    isImportSucceeded.value = true;
  }
  catch (err: unknown) {
    const error = err as { message: string };
    importErrorMsg.value = error?.message ? `${t('失败原因：')}${error.message}` : '';
    isImportSucceeded.value = false;
  }
  finally {
    isImportLoading.value = false;
  }
};

// 取消返回到资源列表
const goBack = () => {
  router.push({ name: 'ResourceSetting' });
};

const isShowExample = ref(false);
const handleShowExample = () => {
  isShowExample.value = true;
};

const handleHiddenExample = () => {
  isShowExample.value = false;
};

const handleEditSliderHidden = () => {
  isSliderShow.value = false;
};

// 确认修改配置后
const handleEditSubmit = (newResource: ILocalImportedResource) => {
  const pos = tableData.value.findIndex((data: any) => data._localId === newResource._localId);
  if (pos > -1) tableData.value[pos] = {
    ...tableData.value[pos],
    ...newResource,
  };
  // console.log('newResource:');
  // console.log(newResource);
  // console.log('pos');
  // console.log(pos);
  // console.log('tableData.value:');
  // console.log(tableData.value);
};

// 点击修改配置时，会唤出 SideSlider
const handleEdit = (resourceRow: ILocalImportedResource) => {
  const _editingResource = tableData.value.find((data: any) => data._localId === resourceRow._localId);
  if (_editingResource) {
    editingResource.value = {
      ...editingResource.value,
      ..._editingResource,
    };
  }
  isSliderShow.value = true;
};

// 点击查看文档时，会唤出 SideSlider
const handleShowResourceDoc = (resourceRow: ILocalImportedResource) => {
  const _editingResource = tableData.value.find((data: any) => data._localId === resourceRow._localId);
  if (_editingResource) editingResource.value = {
    ...editingResource.value,
    ..._editingResource,
  };
  isResourceDocSliderVisible.value = true;
};

// 点击插件数时，会唤出 PluginsSlider
const handleShowPluginsSlider = (resourceRow: ILocalImportedResource) => {
  if (!resourceRow.plugin_configs || resourceRow.plugin_configs?.length < 1) return;
  const _editingResource = tableData.value.find((data: any) => data._localId === resourceRow._localId);
  if (_editingResource) editingResource.value = {
    ...editingResource.value,
    ..._editingResource,
  };
  isPluginsSliderShow.value = true;
};

// 触发编辑器高亮
const updateEditorDecorations = () => {
  resourceEditorRef.value?.clearDecorations();
  resourceEditorRef.value?.genLineDecorations(visibleErrorReasons.value.map((r: any) => ({
    position: r.position,
    level: r.level,
  })));
  resourceEditorRef.value?.setDecorations();
};

// 触发编辑器添加下划波浪线
const updateEditorMarkers = () => {
  resourceEditorRef.value?.clearMarkers();
  resourceEditorRef.value?.genMarkers(errorReasons.value.map((r: any) => ({
    position: r.position,
    message: r.message,
  })));
  resourceEditorRef.value?.setMarkers();
};

// 处理代码错误消息点击事件，应跳转到编辑器对应行
const handleErrorMsgClick = (reason: ErrorReasonType, index: number) => {
  if (reason.position) {
    resourceEditorRef.value?.setCursorPos(reason.position);
  }
  activeVisibleErrorMsgIndex.value = index;
};

const activeVisibleErrorMsgIndex = ref(-1);

const setEditorCursor = (pos: 'top' | 'bottom') => {
  if (pos === 'top') {
    resourceEditorRef.value?.setCursorPos({ lineNumber: 1 });
  }
  else {
    resourceEditorRef.value?.setCursorPos({ toBottom: true });
  }
};

const MAX_LOCATOR_REGEX_DEPTH = 3;
const MAX_LOCATOR_REGEX_TOKENS = 6;
const MAX_LOCATOR_REGEX_LENGTH = 512;
const MAX_LOCATOR_VALUE_LENGTH = 128;
// 使用有界量词且不包含 {} []，避免与空对象/空数组 token 重叠引发指数级回溯
const LOCATOR_TOKEN_SEPARATOR = '[-|,\'"\\s\\n\\r]{0,32}?';

// 转义正则元字符并保留连续空白的宽松匹配，首尾去空白避免与外层分隔符形成相邻量词
const escapeLiteralWithWhitespace = (value: unknown): string => {
  if (value === null || value === undefined) {
    return '';
  }
  const trimmed = String(value).trim().slice(0, MAX_LOCATOR_VALUE_LENGTH);
  if (!trimmed) {
    return '';
  }
  return trimmed
    .split(/\s+/)
    .map(segment => escapeRegExp(segment))
    .join('\\s{1,16}');
};

// 按顺序提取有限数量的已转义定位片段，避免嵌套结构或相邻量词引发 ReDoS
const collectLocatorTokens = (
  value: unknown,
  tokens: string[],
  depth = 0,
): void => {
  if (depth > MAX_LOCATOR_REGEX_DEPTH || tokens.length >= MAX_LOCATOR_REGEX_TOKENS) {
    return;
  }

  if (isObject(value)) {
    if (Array.isArray(value)) {
      if (value.length < 1) {
        tokens.push('\\[\\]');
        return;
      }
      for (const el of value) {
        if (tokens.length >= MAX_LOCATOR_REGEX_TOKENS) {
          break;
        }
        collectLocatorTokens(el, tokens, depth + 1);
      }
      return;
    }

    const entries = Object.entries(value);
    if (entries.length < 1) {
      tokens.push('\\{\\}');
      return;
    }
    for (const [key, val] of entries) {
      if (tokens.length >= MAX_LOCATOR_REGEX_TOKENS) {
        break;
      }
      const normalizedKey = removeStarting$(key);
      if (normalizedKey) {
        tokens.push(`${escapeRegExp(normalizedKey)}['"/\\s]{0,16}?:`);
      }
      collectLocatorTokens(val, tokens, depth + 1);
    }
    return;
  }

  const escapedValue = escapeLiteralWithWhitespace(value);
  if (escapedValue) {
    tokens.push(escapedValue);
  }
};

// 把 jsonpath 指向的对象转换成安全正则（所有外部键值均经 escapeRegExp 转义）
const getRegexFromObj = ({ objKey, objValue }: {
  objKey: string
  objValue: any
}): RegExp => {
  const normalizedKey = removeStarting$(objKey);
  if (!normalizedKey) {
    throw new Error('empty locator key');
  }

  const tokens = [`${escapeRegExp(normalizedKey)}['"/\\s]{0,16}?:`];
  collectLocatorTokens(objValue, tokens);

  let exp = tokens[0];
  for (let i = 1; i < tokens.length; i++) {
    const nextExp = `${exp}${LOCATOR_TOKEN_SEPARATOR}${tokens[i]}`;
    if (nextExp.length > MAX_LOCATOR_REGEX_LENGTH) {
      break;
    }
    exp = nextExp;
  }

  return new RegExp(exp, 'gm');
};

const removeStarting$ = (str: string): string => {
  if (str.startsWith('$')) {
    return str.substring(1);
  }
  return str;
};

// 获取字符串中第一个被 '' 包裹的值
const getFirstQuotedValue = (str: string) => {
  const match = str.match(/'([^']*)'/);
  return match ? match[1] : null;
};

// 处理右侧错误类型计数器点击事件
const handleErrorCountClick = (type: CodeErrorMsgType) => {
  // 重复点击同一个类型，则重置选中态
  activeCodeMsgType.value = (type === activeCodeMsgType.value) ? 'All' : type;
  activeVisibleErrorMsgIndex.value = -1;
  updateEditorDecorations();
  // 如果有错误消息，点击后可以展开/收起错误消息栏
  if (visibleErrorReasons.value.length > 0) {
    nextTick(() => {
      isErrorConsoleCollapsed.value = !isEditorMsgCollapsed;
    });
  }
};

// 切换搜索面板
const toggleFindToolClick = () => {
  if (isFindPanelVisible.value) {
    resourceEditorRef.value?.closeFindPanel();
  }
  else {
    resourceEditorRef.value?.showFindPanel();
  }
};

// 切换字号
const handleFontSizeClick = () => {
  resourceEditorRef.value?.switchFontSize();
};

// 切换资源是否导入
const toggleRowUnchecked = (row: ILocalImportedResource) => {
  if (resourceChangeTypes.value[row._localId] === 'unchanged') {
    return;
  }
  const data = tableData.value.find((d: any) => d._localId === row._localId);
  if (data) {
    data._unchecked = !data._unchecked;
  }
};

// 还原所有不导入的资源
const handleRecoverAllRes = () => {
  tableDataUnchecked.value.forEach(data => data._unchecked = false);
};

const tempAuthConfig = ref({
  app_verified_required: false,
  auth_verified_required: false,
  resource_perm_required: false,
});

// 批量修改认证方式确认后
const handleConfirmAuthConfigPopConfirm = (action: ActionType) => {
  if (tempAuthConfig.value.app_verified_required === false) tempAuthConfig.value.resource_perm_required = false;
  resourcesToImport.value
    .forEach((data) => {
      if (resourceChangeTypes.value[data._localId] === action) {
        data.auth_config = { ...tempAuthConfig.value };
      }
    });
};

const tempPublicConfig = ref({
  is_public: false,
  allow_apply_permission: false,
});

// 批量修改公开设置确认后
const handleConfirmPublicConfigPopConfirm = (action: ActionType) => {
  const isPublic = tempPublicConfig.value.is_public;
  const allowApplyPermission = tempPublicConfig.value.allow_apply_permission && isPublic;

  resourcesToImport.value
    .forEach((item) => {
      if (resourceChangeTypes.value[item._localId] === action) {
        item.is_public = isPublic;
        item.allow_apply_permission = allowApplyPermission;
      }
    });
};

const handleConfirmDocConfigPopConfirm = (config: IDocConfig) => {
  docConfig.value = { ...config };
};

const filterData = (action: ActionType) => {
  if (action === 'add') {
    filterInputAdd.value = filterInputAddClone.value;
  }

  if (action === 'update') {
    filterInputUpdate.value = filterInputUpdateClone.value;
  }
};

const clearFilterInput = (action: ActionType) => {
  if (action === 'add') {
    filterInputAddClone.value = '';
  }

  if (action === 'update') {
    filterInputUpdateClone.value = '';
  }
};

const editorWrapRef = ref<HTMLElement | null>(null);
// 编辑器全屏
const handleFullScreenClick = () => {
  if (editorWrapRef?.value?.requestFullscreen) {
    editorWrapRef.value.requestFullscreen();
  }
};

// 记录编辑器错误消息栏折叠状态
let isEditorMsgCollapsed = false;
const updateIsEditorMsgCollapsed = (collapsed: boolean) => {
  isEditorMsgCollapsed = collapsed;
};

const handleReturnClick = () => {
  isImportSucceeded.value = false;
  isImportResultVisible.value = false;
  isImportLoading.value = false;
};
</script>

<style scoped lang="scss">

.import-wrapper {
  position: relative;
  min-height: 100%;

  .steps-indicator-wrap,
  .page-actions-wrap {
    z-index: 100;
    display: flex;
    height: 52px;
    background: #FFF;
    align-items: center;
  }

  .steps-indicator-wrap {
    position: sticky;
    top: 0;
    justify-content: center;
    border-bottom: 1px solid #DCDEE5;

    .steps-indicator {
      width: 360px;
    }
  }

  .page-actions-wrap {
    position: sticky;
    right: 0;
    bottom: 0;
    left: 0;
    padding-left: 48px;
    border-top: 1px solid #DCDEE5;

    .page-actions {
      display: flex;
      align-items: center;
      gap: 8px;
    }
  }
}

.import-container {
  padding: 20px 24px 18px;
  margin: 20px 24px;
  background-color: #FFF;
  box-shadow: 0 2px 4px 0 #1919290d;

  .import-header {

    .icon-ag-add-small {
      font-size: 16px;
    }

    .desc {
      margin-left: 12px;
      font-size: 12px;
      color: #979ba5;
    }
  }

  .monaco-editor {
    width: 100%;
    height: calc(100vh - 330px);
    margin-top: 10px;
    overflow: hidden;
    border-radius: 2px;

    .editor-layout-main {
      display: flex;
      height: 100%;
      flex-direction: column;

      .editor-toolbar {
        position: relative;
        z-index: 6;
        display: flex;
        height: 40px;
        background-color: #2e2e2e;
        box-shadow: 0 2px 4px 0 rgb(0 0 0 / 20%);
        justify-content: space-between;
        align-items: center;

        .tool-items {
          display: flex;
          height: 100%;
          padding-right: 16px;
          align-items: center;
          gap: 16px;

          .tool-item {
            display: flex;
            align-items: center;
            color: #999;
            cursor: pointer;

            &.active, &:hover {
              color: #ccc;
            }
          }
        }
      }

      .editor-main-content {
        display: flex;

        // 100% - 40px(.editor-toolbar高度) - 52px(.editor-footer-bar高度)
        height: calc(100% - 92px);

        .editor-side-bar {
          display: flex;
          width: 32px;
          height: 100%;
          background-color: #212121;
          flex-direction: column;
          align-items: center;
          justify-content: space-between;

          .editor-error-counters {
            display: flex;
            width: 32px;
            flex-direction: column;
            align-items: center;

            .error-count-item {
              display: flex;
              width: 100%;
              height: 34px;
              font-size: 12px;
              line-height: 12px;
              cursor: pointer;
              border-bottom: 1px solid #222;
              flex-direction: column;
              justify-content: center;
              align-items: center;

              &:last-child {
                border-bottom: none;
              }

              &:hover, &.active {
                background-color: #3e3e3e;
              }

              .icon {
                margin-bottom: 2px;
              }

              .num {
                font-size: 12px;
                line-height: 14px;
              }
            }
          }

          .editor-error-shifts {
            display: flex;
            width: 100%;
            flex-direction: column;
            align-items: center;
            gap: 8px;

            .shift-btn {
              display: flex;
              width: 24px;
              height: 24px;
              cursor: pointer;
              background: #4D4D4D;
              border-radius: 2px;
              justify-content: center;
              align-items: center;

              &:active {
                background: #666;
              }
            }

            .shift-btn.prev {
              transform: rotate(-90deg);
            }

            .shift-btn.next {
              transform: rotate(90deg);
            }
          }
        }
      }

      .editor-footer-bar {
        z-index: 1;
        background-color: #1a1a1a;
        box-shadow: 0 -2px 4px 0 #00000029;

        .editor-footer-validate-btn {
          display: flex;
          height: 52px;
          padding-left: 24px;
          align-items: center;
        }

        .validation-message {
          display: flex;
          height: 52px;
          padding-right: 24px;
          padding-left: 24px;
          font-size: 12px;
          color: #DCDEE5;
          background-color: #212121;
          border-left: 4px solid #34d97b;
          align-items: center;
          gap: 8px;
        }
      }
    }

    .editor-messages-wrapper {
      position: relative;
      height: 100%;
      padding-top: 16px;
      font-size: 12px;
      background-color: #212121;
      border-left: 4px solid #1a1a1a;

      &.has-error-msg {
        border-left: 4px solid #B34747;
      }

      .editor-message {
        display: flex;
        height: 20px;
        padding: 0 4px 0 12px;
        margin-bottom: 6px;
        cursor: pointer;
        align-items: center;
        gap: 4px;

        &.active,
        &:hover {
          background-color: #333;
        }

        .msg-body {
          color: #ccc;
        }
      }
    }

    // 变更代码编辑器伸缩线样式

    :deep(.bk-resize-layout-bottom > .bk-resize-layout-aside) {
      background: #212121;
      border-top: 1px solid black;
    }

    // ResizeLayout 的折叠按钮样式

    :deep(.bk-resize-layout > .bk-resize-layout-aside .bk-resize-collapse) {
      margin-bottom: 9px;
      margin-left: -16px;
      background: #313238;

      &:hover {
        background-color: #63656E;
      }
    }

    &.hide-collapse-btn {
      // 隐藏 ResizeLayout 的折叠按钮

      :deep(.bk-resize-layout > .bk-resize-layout-aside .bk-resize-collapse) {
        display: none !important;
      }
    }

    // ResizeLayout 的折叠区应允许滚动

    :deep(.bk-resize-layout>.bk-resize-layout-aside .bk-resize-layout-aside-content) {
      overflow-y: auto;
    }
  }

  :deep(.upload-cls) {

    .bk-upload-list {
      display: none !important;
    }
  }

  // 编辑器错误行高亮样式

  :deep(.line-highlight-error) {
    background-color: #382322;
    opacity: 70%;
  }

  // 行号左侧图标样式

  :deep(.apigateway-icon.icon-ag-exclamation-circle-fill.f14) {
    color: #b34747;
  }

  // 让错误消息台的滚动条模仿 monaco editor 风格

  /* 整个滚动条 */

  ::-webkit-scrollbar {
    width: 14px; /* 滚动条宽度 */
  }

  /* 滚动条轨道 */

  ::-webkit-scrollbar-track {
    background: #1e1e1e;
  }

  /* 滚动条滑块 */

  ::-webkit-scrollbar-thumb {
    background: #4f4f4f;
  }

  /* 鼠标悬停时的滚动条滑块 */

  ::-webkit-scrollbar-thumb:hover {
    background: #555;
  }

  /* 鼠标按住时的滚动条滑块 */

  ::-webkit-scrollbar-thumb:active {
    background: #5e5e5e;
  }
}

.imported-resources-wrap {
  margin: 20px 24px 0;

  // min-height: 768px;

  .res-counter-banner {
    display: flex;
    height: 40px;
    padding: 0 24px 0 12px;
    margin-bottom: 16px;
    background: #FFF;
    border-radius: 2px;
    box-shadow: 0 2px 4px 0 #1919290d;
    justify-content: space-between;
    align-items: center;
  }

  .res-content-wrap {
    height: calc(100vh - 285px);
    overflow-y: scroll;

    &::-webkit-scrollbar {
      width: 4px;
      height: 4px;
    }

    &::-webkit-scrollbar-thumb {
      background: #ddd;
      border-radius: 20px;
      box-shadow: inset 0 0 6px #cccccc4d;
    }

    :deep(.collapse-cls) {
      margin-bottom: 24px;

      .bk-collapse-item {
        margin-bottom: 16px;
        background: #fff;
        box-shadow: 0 2px 4px 0 #1919290d;
      }

      // 折叠让 .panel-header 粘滞固定到顶部

      .panel-head-sticky-top {
        position: sticky;
        top: 0;
        z-index: 3;
        background-color: #fff;
      }

      // 吸顶标题会遮住表格原有上边框，在标题下沿补画同一条线。

      .unchanged-resources-panel.bk-collapse-item-active > .panel-head-sticky-top::after {
        position: absolute;
        right: 24px;
        bottom: -1px;
        left: 24px;
        height: 1px;
        pointer-events: none;
        background-color: #dcdee5;
        content: '';
      }
    }

    :deep(.bk-collapse-content) {
      // 将表格固定列和表头的层级限制在内容区内，避免遮挡分区吸顶标题。
      isolation: isolate;
      padding-top: 0 !important;
      padding-bottom: 0 !important;
    }

    .panel-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 19px 24px;
      cursor: pointer;

      .title {
        margin-left: 8px;
        font-size: 14px;
        font-weight: 700;
        color: #313238;
      }

      .panel-header-show {
        transform: rotate(0deg);
        transition: .2s;
      }

      .panel-header-hide {
        transform: rotate(-90deg);
        transition: .2s;
      }
    }
  }
}

.import-result-wrapper {
  display: flex;
  height: 400px;
  margin: 20px 24px;
  background-color: #FFF;
  box-shadow: 0 2px 4px 0 #1919290d;
  justify-content: center;
  align-items: center;

  .content-wrap {
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;

    .content-main {
      display: flex;
      margin-bottom: 16px;
      flex-direction: column;
      align-items: center;
      gap: 40px;

      .title {
        font-size: 24px;
        line-height: 32px;
        color: #313238;
      }
    }

    .content-footer {
      color: #63656E;

      .download-btn {
        margin-left: 4px;
        color: #3A84F6;
        cursor: pointer;

        .btn-icon {
          font-size: 18px;
        }
      }
    }

    .actions {
      display: flex;
      margin-top: 28px;
      align-items: center;
      gap: 8px;
    }

    .error-msg {
      margin-top: 16px;
    }
  }
}

:deep(.bk-collapse-header) {
  display: flex;
  align-items: center;
}

:deep(.bk-collapse-header .bk-collapse-title) {
  flex-grow: 1;
  display: inline-flex;
  align-items: center;
}

:deep(.bk-collapse-content) {
  padding-right: 24px;
  padding-left: 24px;
}

:deep(.multi-edit-popconfirm-wrap .auth-config) {
  font-size: 12px;
}

.custom-main-dialog {

  :deep(.bk-dialog-title) {
    display: none;
  }

  :deep(.bk-modal-footer) {
    display: none;
  }

  .dialog-content {

    .publish-icon {
      margin-bottom: 18px;
      font-size: 42px;
      line-height: 32px;
      text-align: center;
    }

    .dialog-title {
      margin-bottom: 16px;
      font-size: 20px;
      color: #313238;
      text-align: center;
    }

    .dialog-main {

      .apigateway-name {
        margin-bottom: 16px;

        .text {
          font-weight: 700;
        }
      }

      .import-tips {
        padding: 12px 16px;
        margin-bottom: 25px;
        color: #63656E;
        background: #F5F6FA;
        border-radius: 2px;

        span {
          font-weight: 700;
        }
      }
    }

    .dialog-footer {
      text-align: center;
    }
  }
}

:deep(.import-container .import-header .bk-form .bk-checkbox-label) {
  font-size: 12px;
}

:deep(.import-container .import-header .bk-form .bk-form-label) {
  font-size: 12px;
}

:deep(.import-container .import-header .bk-form .bk-form-content) {
  height: 32px;
}
</style>
