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
  <div class="import-docs-container p-20px">
    <BkForm
      v-if="curView === 'import'"
      :label-width="100"
    >
      <BkFormItem
        :label="t('文档类型')"
        :label-width="120"
      >
        <BkButtonGroup>
          <BkRadioGroup v-model="docType">
            <BkButton
              class="h-auto! text-left"
              :selected="docType === 'archive'"
            >
              <BkRadio
                label="archive"
                class="w-240px py-5px px-0"
              >
                <div class="pl-20px">
                  <div
                    class="text-12px font-bold"
                    :class="{ 'color-#3A84FF': docType === 'archive' }"
                  >
                    {{ t('压缩包') }}
                  </div>
                  <div
                    class="text-12px pt-5px"
                    :class="{ 'color-#3A84FF': docType === 'archive' }"
                  >
                    {{ t('支持 tgz, zip 压缩格式') }}
                  </div>
                </div>
              </BkRadio>
            </BkButton>
            <BkButton
              class="h-auto! text-left"
              :selected="docType === 'swagger'"
            >
              <BkRadio
                label="swagger"
                class="w-240px py-5px px-0"
              >
                <div class="pl-20px">
                  <div
                    class="text-12px font-bold"
                    :class="{ 'color-#3A84FF': docType === 'swagger' }"
                  >
                    Swagger
                  </div>
                  <div
                    class="text-12px pt-5px"
                    :class="{ 'color-#3A84FF': docType === 'swagger' }"
                  >
                    {{ t('支持 json, yaml 格式') }}
                  </div>
                </div>
              </BkRadio>
            </BkButton>
          </BkRadioGroup>
        </BkButtonGroup>
      </BkFormItem>
      <BkFormItem
        v-if="docType === 'swagger'"
        :label="t('文档语言')"
        :label-width="120"
      >
        <BkRadioGroup v-model="language">
          <BkRadio label="zh">
            {{ t('中文文档') }}
          </BkRadio>
          <BkRadio label="en">
            {{ t('英文文档') }}
          </BkRadio>
        </BkRadioGroup>
      </BkFormItem>
      <BkFormItem
        :label="t('上传文件')"
        :label-width="120"
      >
        <div
          v-if="docType === 'swagger'"
          class="flex items-center justify-between"
        >
          <BkUpload
            theme="button"
            :custom-request="handleReq"
            class="upload-cls"
            :accept="IMPORT_TEXT_FILE_ACCEPT"
            :multiple="false"
            :size="uploadMaxSize"
            @error="handleUploadError"
          >
            <template #default>
              <div>
                <AgIcon
                  name="add-small"
                  class="icon"
                />
                {{ t('导入 Swagger 文件') }}
              </div>
            </template>
          </BkUpload>
          <div class="flex items-center">
            <BkButton
              theme="primary"
              text
              @click="handleShowExample"
            >
              {{ t('模板示例') }}
            </BkButton>
            <BkLink
              theme="primary"
              class="pl-10px"
              :href="envStore.env.DOC_LINKS.SWAGGER"
              target="_blank"
            >
              <AgIcon name="info" />
              {{ t('Swagger 说明文档') }}
            </BkLink>
          </div>
        </div>
        <BkUpload
          v-else
          theme="button"
          :custom-request="handleArchiveUpload"
          class="upload-cls"
          :size="uploadMaxSize"
          @success="handleArchiveUploadSuccess"
          @error="handleUploadError"
        >
          <template #default>
            <div>
              <AgIcon
                name="add-small"
                class="icon"
              />
              {{ t('导入文档压缩包') }}
            </div>
          </template>
        </BkUpload>
      </BkFormItem>

      <BkFormItem :label-width="120">
        <div
          v-if="docType === 'swagger'"
          class="monaco-editor-wrapper"
        >
          <AgCodeEditor
            ref="resourceEditorRef"
            v-model="editorText"
          />
        </div>
      </BkFormItem>
    </BkForm>

    <section v-else>
      <div class="flex justify-between">
        <div>
          {{ t('请确认以下资源变更，资源配置：') }}
          <span>{{ t('新建') }}
            <span class="font-bold color-#2dcb56 px-5px">
              {{ createNum }}
            </span>{{ t('条') }}
          </span>
          <span>{{ t('覆盖') }}
            <span class="font-bold color-#ea3636 px-5px">{{ updateNum }}</span>
            {{ t('条') }}
          </span>
          <!-- <span v-if="showDoc">
            ，{{ t('资源文档：') }}
            <span class="add-info">{{ t('新建') }}<span class="font-bold color-#2dcb56 px-5px">1</span>{{ t('条') }}</span>
            <span class="add-info">{{ t('覆盖') }}<span class="font-bold color-#ea3636 px-5px">1</span>{{ t('条') }}</span>
            </span> -->
        </div>
      </div>
      <BkTable
        :data="tableData"
        show-overflow-tooltip
        :checked="checkData"
        :is-row-select-enable="isRowSelectEnable"
        :row-class="getRowClass"
        @selection-change="handleSelectionChange"
      >
        <BkTableColumn
          width="80"
          type="selection"
          align="center"
          :explain="selectionExplain"
        />
        <BkTableColumn
          v-if="docType === 'archive'"
          :label="t('文件名称')"
          prop="filename"
        />
        <BkTableColumn
          :label="t('请求方法')"
        >
          <template #default="{ data }">
            <span v-if="data?.method">{{ data?.method }}</span>
            <span v-else>--</span>
          </template>
        </BkTableColumn>
        <BkTableColumn
          :label="t('请求路径')"
        >
          <template #default="{ data }">
            <span v-if="data?.path">{{ data?.path }}</span>
            <span v-else>--</span>
          </template>
        </BkTableColumn>
        <BkTableColumn
          :label="t('描述')"
          prop="description"
        >
          <template #default="{ data }">
            <span v-if="data?.description">{{ data?.description }}</span>
            <span v-else>--</span>
          </template>
        </BkTableColumn>
        <BkTableColumn
          :label="t('资源操作类型')"
          prop="path"
        >
          <template #default="{ data }">
            <!--  若是没匹配到资源，给出提示  -->
            <!-- 若导入的是 zip -->
            <template v-if="docType === 'archive'">
              <span
                v-if="!data?.resource"
                class="color-#ff9c01"
              >{{ t('未匹配到资源') }}</span>
              <template v-else>
                <span
                  v-if="!!data?.resource_doc"
                  class="color-#ea3636"
                >{{ t('覆盖') }}</span>
                <span
                  v-else
                  class="color-#2dcb56"
                >{{ t('新建') }}</span>
              </template>
            </template>
            <!-- 若导入方式是自行编辑的 yaml -->
            <template v-else>
              <span
                v-if="!data?.id"
                class="color-#ff9c01"
              >{{ t('未匹配到资源') }}</span>
              <template v-else>
                <span
                  v-if="hasExistedDoc(data)"
                  class="color-#ea3636"
                >{{ t('覆盖') }}</span>
                <span
                  v-else
                  class="color-#2dcb56"
                >{{ t('新建') }}</span>
              </template>
            </template>
          </template>
        </BkTableColumn>
      </BkTable>
    </section>

    <div
      v-if="docType === 'swagger' || curView === 'resources'"
      class="mt-15px"
      :class="curView === 'import' ? 'btn-container' : ''"
    >
      <BkButton
        class="mr-8px"
        :theme="curView === 'import' ? 'primary' : ''"
        :loading="isDataLoading"
        @click="handleCheckData"
      >
        {{ curView === 'import' ? t('下一步') : t('上一步') }}
      </BkButton>
      <span
        v-if="curView === 'resources'"
        v-bk-tooltips="{ content: t('请确认勾选资源'), disabled: selections.length }"
      >
        <BkButton
          class="mr-8px"
          theme="primary"
          type="button"
          :disabled="!selections.length"
          :loading="isImportLoading"
          @click="handleImportDoc"
        >
          {{ t('确定导入') }}
        </BkButton>
      </span>
      <BkButton @click="goBack">
        {{ t('取消') }}
      </BkButton>
    </div>

    <TmplExampleSideslider
      :is-show="isShowExample"
      @on-hidden="handleHiddenExample"
    />
  </div>
</template>

<script setup lang="ts">
import { Message } from 'bkui-vue';
import AgCodeEditor from '@/components/base/ag-code-editor/Index.vue';
import { checkResourceImport } from '@/services/source/gateway/resource';
import {
  importDocsByArchive,
  importDocsBySwagger,
  parseDocArchive,
} from '@/services/source/gateway/resource-doc';
import { RESOURCE_IMPORT_EXAMPLE } from '@/constants';
import { useSelection } from './use-selection-data';
import TmplExampleSideslider from '../components/TmplExampleSideslider.vue';
import {
  IMPORT_TEXT_FILE_ACCEPT,
  getImportTextFileErrorMessage,
  readImportTextFile,
} from '../import-file';
import type { UploadRequestOptions } from 'bkui-vue/lib/upload/upload.type';
import type { IDocArchiveParseOutput } from '@/services/types/gateway/resource-doc.ts';
import { useEnv } from '@/stores/useEnv';

interface IImportDocRow {
  id?: number | null
  name?: string
  filename?: string
  language?: 'zh' | 'en' | string
  method?: string
  path?: string
  description?: string | null
  resource?: IDocArchiveParseOutput['resource']
  resource_doc?: IDocArchiveParseOutput['resource_doc']
  doc?: {
    id?: number
    language?: 'zh' | 'en'
  }[] | {
    language?: 'zh' | 'en'
  } | null
  [key: string]: unknown
}

interface IArchiveUploadResponse {
  code: number
  data: IDocArchiveParseOutput[]
}

interface IProps { gatewayId?: number }

const { gatewayId = 0 } = defineProps<IProps>();

const { t } = useI18n();
const router = useRouter();
const envStore = useEnv();

// checkbox hooks
const {
  selections,
  handleSelectionChange,
} = useSelection<IImportDocRow>();

const docType = ref('archive');
const curView = ref('import'); // 当前页面
const tableData = ref<IImportDocRow[]>([]);
const checkData = ref<IImportDocRow[]>([]);
const language = ref<'zh' | 'en'>('zh');
const isDataLoading = ref(false);
const isImportLoading = ref(false);
const editorText = ref<string>(RESOURCE_IMPORT_EXAMPLE.content);
const zipFile = ref<File>();
const resourceEditorRef = useTemplateRef<InstanceType<typeof AgCodeEditor>>('resourceEditorRef'); // 实例化

// 上传文件大小限制，单位 mb
const uploadMaxSize = 10;
let fileReadSeq = 0;
let isUnmounted = false;

watch([docType, curView], () => {
  fileReadSeq += 1;
});

onBeforeUnmount(() => {
  isUnmounted = true;
  fileReadSeq += 1;
});

// 资源新建条数
const createNum = computed(() => {
  const results = deDuplication(selections.value.filter(item => !item.id), 'name');
  return results.length;
});

// 资源覆盖条数
const updateNum = computed(() => {
  const results = deDuplication(selections.value.filter(item => item.id), 'name');
  return results.length;
});

// 自定义上传方法
const handleReq = async ({ file }: UploadRequestOptions) => {
  const currentSeq = ++fileReadSeq;
  const result = await readImportTextFile(file);
  if (isUnmounted || currentSeq !== fileReadSeq) {
    return {
      code: 0,
      data: null,
    };
  }

  if (!result.ok) {
    const message = getImportTextFileErrorMessage(result.reason, t);
    Message({
      theme: 'error',
      message,
    });
    return {
      code: -1,
      message,
    };
  }

  // 读取文件内容并赋值给编辑器
  editorText.value = result.content;
  await nextTick();
  if (isUnmounted || currentSeq !== fileReadSeq) {
    return {
      code: 0,
      data: null,
    };
  }
  resourceEditorRef.value?.setValue(result.content);
  return {
    code: 0,
    data: null,
  };
};

// 通过统一请求层上传，每次请求时读取最新的 CSRF Token
const handleArchiveUpload = async ({ file }: UploadRequestOptions): Promise<IArchiveUploadResponse> => {
  const data = await parseDocArchive(gatewayId, { file });
  return {
    code: 0,
    data,
  };
};

// 仅在解析成功后保存原始文件并展示预览
const handleArchiveUploadSuccess = (response: IArchiveUploadResponse, file: File) => {
  zipFile.value = file;
  const data = response.data.map(e => ({
    ...e,
    ...e.resource,
    ...e.resource_doc,
  }));
  tableData.value = data;
  checkData.value = data.filter(e => !!e.resource); // 有资源文档的才默认选中
  curView.value = 'resources';
  nextTick(() => {
    selections.value = JSON.parse(JSON.stringify(checkData.value));
  });
};

const handleUploadError = (_1: unknown, _2: unknown, error?: { message?: string }) => {
  if (error?.message === 'invalid file size') {
    Message({
      theme: 'error',
      message: t('文件大小超过{size}MB', { size: uploadMaxSize }),
    });
  }
};

// 下一步需要检查数据
const handleCheckData = async () => {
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
    const params = {
      content: editorText.value,
      doc_language: language.value,
    };
    const res = await checkResourceImport(gatewayId, params);
    tableData.value = res as unknown as IImportDocRow[];
    curView.value = 'resources';
    checkData.value = tableData.value;
    nextTick(() => {
      selections.value = JSON.parse(JSON.stringify(tableData.value));
    });
    // resetSelections();
  }
  finally {
    isDataLoading.value = false;
  }
};

// 确认导入
const handleImportDoc = async () => {
  try {
    isImportLoading.value = true;
    // swagger需要的参数
    const resourceDocs = selections.value.map((e) => {
      const docLang = e.doc && !Array.isArray(e.doc) ? e.doc.language : undefined;
      return {
        language: (e.language || docLang) as 'zh' | 'en' | undefined,
        resource_name: e.resource?.name || e.name || '',
      };
    });
    if (docType.value === 'archive') {
      if (!zipFile.value) return;
      await importDocsByArchive(gatewayId, {
        file: zipFile.value,
        selected_resource_docs: resourceDocs,
      });
    }
    else {
      await importDocsBySwagger(gatewayId, {
        swagger: editorText.value,
        selected_resource_docs: resourceDocs,
        language: language.value,
      });
    }
    const message = docType.value === 'archive' ? '资源文档' : '资源';
    Message({
      theme: 'success',
      message: t(`${message}导入成功`),
    });
    goBack();
  }
  catch {
    // 请求失败由统一请求层提示。
  }
  finally {
    isImportLoading.value = false;
  }
};

// 没有资源不能导入
const isRowSelectEnable = (data: { row?: IImportDocRow }) => {
  // console.log('row', data);
  if (docType.value === 'swagger') return true; // 如果是swagger 则可以选择
  return !!data?.row?.resource;
};

// 获取 checkbox 悬浮时的文本
const getColExplainContent = (row: IImportDocRow) => {
  if (docType.value !== 'swagger' && !row?.resource) {
    return t('文件名需要跟资源名称完全一致才能导入，请检查文件名');
  }
  return t('已匹配到资源');
};

const selectionExplain = {
  content: (_col: unknown, row: IImportDocRow) => getColExplainContent(row),
};

// 为不能选中的行添加类名
const getRowClass = (data: IImportDocRow) => {
  if (docType.value !== 'swagger' && !data?.resource) return 'row-disabled';
};

// 取消返回到资源列表
const goBack = () => {
  router.push({ name: 'ResourceSetting' });
};

const deDuplication = <T extends Record<string, unknown>>(data: T[], k: keyof T): T[] => {
  const map = new Map<unknown, T>();
  for (const item of data) {
    if (!map.has(item[k])) {
      map.set(item[k], item);
    }
  }
  return [...map.values()];
};

const isShowExample = ref(false);
const handleShowExample = () => {
  isShowExample.value = true;
};

const handleHiddenExample = () => {
  isShowExample.value = false;
};

const hasExistedDoc = (data?: {
  doc?: {
    id: number
    language: string
  }[]
}) => {
  if (!data?.doc?.length) {
    return false;
  }

  return data.doc.find(item => item.language === language.value)?.id;
};

</script>

<style scoped lang="scss">
.import-docs-container {
  .is-selected {
    position: relative;
    z-index: 1;
    color: var(--ag-color-primary) !important;
    background-color: #f6f9ff;
    border-color: var(--ag-color-primary);
  }

  .monaco-editor-wrapper {
    width: 100%;
    height: calc(100vh - 400px);
  }

  .btn-container {
    margin-left: 120px;
  }

  :deep(.upload-cls) {
    .bk-upload-list {
      display: none !important;
    }
  }

  /* 不能被选中的表格行的样式 */
  :deep(.row-disabled) {
    td {
      background-color: var(--ag-bg-subtle);
    }
  }
}
</style>
