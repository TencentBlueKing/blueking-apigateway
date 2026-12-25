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
  <div class="skill-files">
    <div
      v-if="loading"
      class="skill-files-loading"
    >
      {{ t('正在加载该版本的文件...') }}
    </div>
    <BkResizeLayout
      v-else
      placement="left"
      :border="false"
      :max="900"
      initial-divide="240px"
      class="skill-files-layout"
    >
      <template #aside>
        <nav class="file-tree">
          <div
            v-bk-tooltips="{
              content: skill.name,
              placement: 'top-start',
              disabled: !isRootNameOverflow,
            }"
            class="tree-row"
            @click="toggleDir(ROOT_PATH)"
          >
            <AgIcon
              :name="collapsedDirs.has(ROOT_PATH) ? 'right-shape' : 'down-shape'"
              size="12"
              class="tree-caret"
            />
            <span
              ref="rootNameRef"
              class="truncate"
              @mouseenter="updateRootNameOverflow"
            >
              {{ skill.name }}
            </span>
          </div>
          <template
            v-for="row in treeRows"
            :key="row.key"
          >
            <div
              v-if="row.type === 'dir'"
              v-bk-tooltips="{
                content: `${skill.name}/${row.path}`,
                placement: 'top-start',
              }"
              class="tree-row"
              :style="{ paddingLeft: `${8 + row.depth * 16}px` }"
              @click="toggleDir(row.path)"
            >
              <AgIcon
                :name="collapsedDirs.has(row.path) ? 'right-shape' : 'down-shape'"
                size="12"
                class="tree-caret"
              />
              <span class="truncate">{{ row.name }}</span>
            </div>
            <div
              v-else
              v-bk-tooltips="{
                content: `${skill.name}/${row.path}`,
                placement: 'top-start',
              }"
              class="tree-row"
              :class="{ active: row.path === selectedPath }"
              :style="{ paddingLeft: `${8 + row.depth * 16}px` }"
              @click="selectFile(row.path)"
            >
              <AgIcon
                name="file"
                size="14"
                class="tree-file-icon"
              />
              <span class="truncate">{{ row.name }}</span>
            </div>
          </template>
        </nav>
      </template>
      <template #main>
        <div class="skill-file-view">
          <div class="file-toolbar">
            <span class="path truncate">{{ skill.name }}/{{ selectedPath }}</span>
            <div
              v-if="isMarkdownFile"
              class="segmented"
            >
              <div
                class="segmented-item"
                :class="{ active: fileMode === 'preview' }"
                @click="fileMode = 'preview'"
              >
                {{ t('预览') }}
              </div>
              <div
                class="segmented-item"
                :class="{ active: fileMode === 'source' }"
                @click="fileMode = 'source'"
              >
                {{ t('源码') }}
              </div>
            </div>
            <BkButton
              class="min-w-64px"
              :class="{ 'ml-auto': !isMarkdownFile }"
              @click="copy(currentFileContent)"
            >
              {{ t('复制') }}
            </BkButton>
          </div>
          <div class="skill-file-body">
            <AgMarkdownViewer
              v-if="isMarkdownFile && fileMode === 'preview'"
              :markdown-html="currentFileHtml"
            />
            <AgCodeBlock
              v-else
              :code="currentFileContent"
              :language="sourceLanguage"
              theme="light"
              :show-copy="false"
            />
          </div>
        </div>
      </template>
    </BkResizeLayout>
  </div>
</template>

<script lang="ts" setup>
import type { IMarketSkillView } from '@/types/skill';
import { createMarkdownRenderer } from '@/utils/markdown';
import { copy } from '@/utils/copy';
import AgCodeBlock from '@/components/base/ag-code-block/Index.vue';
import AgMarkdownViewer from '@/components/base/ag-markdown-viewer/Index.vue';

interface IProps {
  skill: IMarketSkillView
  // 版本文件请求中：此时列表内容仍是上一个版本，需要整块替换为加载提示
  loading?: boolean
}

interface ITreeRow {
  key: string
  type: 'dir' | 'file'
  name: string
  path: string
  depth: number
}

interface ITreeNode {
  dirs: Map<string, ITreeNode>
  files: string[]
}

const {
  skill,
  loading = false,
} = defineProps<IProps>();

const { t } = useI18n();

// 根节点（Skill 目录）也用同一个折叠集合记录，避免与真实目录路径冲突
const ROOT_PATH = '__root__';

const fileMode = ref<'preview' | 'source'>('preview');
const selectedPath = ref('SKILL.md');
const collapsedDirs = ref(new Set<string>());
// 仅当最外层目录名真实溢出截断时展示完整名称，侧栏拉伸改变宽度时同步更新
const rootNameRef = useTemplateRef<HTMLElement>('rootNameRef');
const isRootNameOverflow = ref(false);

const updateRootNameOverflow = () => {
  const el = rootNameRef.value;
  isRootNameOverflow.value = !!el && el.scrollWidth > el.clientWidth;
};

// 代码块复制按钮统一由 Viewer 装饰，避免渲染器与 Viewer 对同一份内容重复包裹；
// Skill 包内 md 的链接为包内相对路径，网页上点击会 404，关闭链接渲染只保留文本
const { renderMarkdown } = createMarkdownRenderer({
  withCopyButton: false,
  withLink: false,
});

// 文件接口返回的内容与下载包逐字相同，直接展示包内的 SKILL.md
const skillFile = computed(() => skill.files?.find(file => file.path === 'SKILL.md')?.content || '');

const treeRows = computed(() => {
  if (collapsedDirs.value.has(ROOT_PATH)) {
    return [];
  }
  const root: ITreeNode = {
    dirs: new Map(),
    files: [],
  };
  (skill.files || []).forEach((file) => {
    const parts = file.path.split('/');
    let node = root;
    parts.slice(0, -1).forEach((part) => {
      if (!node.dirs.has(part)) {
        node.dirs.set(part, {
          dirs: new Map(),
          files: [],
        });
      }
      node = node.dirs.get(part)!;
    });
    node.files.push(file.path);
  });
  const rows: ITreeRow[] = [];
  const walk = (node: ITreeNode, prefix: string, depth: number) => {
    [...node.dirs.keys()].sort().forEach((name) => {
      const path = `${prefix}${name}`;
      rows.push({
        key: `dir:${path}`,
        type: 'dir',
        name,
        path,
        depth,
      });
      if (!collapsedDirs.value.has(path)) {
        walk(node.dirs.get(name)!, `${path}/`, depth + 1);
      }
    });
    [...node.files]
      .sort((left, right) => Number(right === 'SKILL.md') - Number(left === 'SKILL.md') || left.localeCompare(right))
      .forEach((path) => {
        rows.push({
          key: `file:${path}`,
          type: 'file',
          name: path.split('/').pop() || path,
          path,
          depth,
        });
      });
  };
  walk(root, '', 1);
  return rows;
});

const isMarkdownFile = computed(() => /\.md$/i.test(selectedPath.value));
const selectedFile = computed(() => (skill.files || []).find(file => file.path === selectedPath.value));

const currentFileContent = computed(() => {
  if (selectedPath.value === 'SKILL.md') {
    return skillFile.value;
  }
  return selectedFile.value?.content || '';
});

const currentFileHtml = computed(() => {
  const body = selectedPath.value === 'SKILL.md'
    ? currentFileContent.value.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n?/, '')
    : currentFileContent.value;
  return renderMarkdown(body).html;
});

// 源码视图按扩展名做语法高亮，未命中的文件由代码块组件按纯文本展示
const SOURCE_LANGUAGES: Record<string, string> = {
  md: 'markdown',
  markdown: 'markdown',
  yaml: 'yaml',
  yml: 'yaml',
  json: 'json',
};

const sourceLanguage = computed(() => {
  const ext = selectedPath.value.split('.').pop()?.toLowerCase() || '';
  return SOURCE_LANGUAGES[ext] || '';
});

const toggleDir = (path: string) => {
  const next = new Set(collapsedDirs.value);
  if (next.has(path)) {
    next.delete(path);
  }
  else {
    next.add(path);
  }
  collapsedDirs.value = next;
};

const selectFile = (path: string) => {
  selectedPath.value = path;
  fileMode.value = 'preview';
};

watch(() => skill?.skillId, () => {
  selectedPath.value = 'SKILL.md';
  collapsedDirs.value = new Set();
  fileMode.value = 'preview';
  nextTick(updateRootNameOverflow);
});

watch(() => skill?.name, () => {
  nextTick(updateRootNameOverflow);
});

watch(rootNameRef, (el, _prev, onCleanup) => {
  updateRootNameOverflow();
  if (!el || typeof ResizeObserver === 'undefined') return;
  const observer = new ResizeObserver(updateRootNameOverflow);
  observer.observe(el);
  onCleanup(() => observer.disconnect());
}, { flush: 'post' });
</script>

<style lang="scss" scoped>
@use '@/styles/mixins' as *;

.skill-files {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

.skill-files-loading {
  display: flex;
  flex: 1;
  align-items: center;
  justify-content: center;
  min-height: 0;
  font-size: var(--ag-font-size-xs);
  color: var(--ag-text-muted);
}

.skill-files-layout {
  flex: 1;
  min-height: 0;

  :deep(> .bk-resize-layout-aside) {
    background: var(--ag-bg-surface);
    border-right: 1px solid var(--ag-border-color-light);
  }

  :deep(> .bk-resize-layout-main) {
    min-width: 0;
    min-height: 0;
    overflow: visible;
  }

  .file-tree {
    height: 100%;
    padding: 16px 8px;
    overflow-y: auto;

    @include custom-scrollbar;

    .tree-row {
      display: flex;
      gap: 6px;
      align-items: center;
      width: 100%;
      height: 32px;
      padding: 0 8px;
      font-size: var(--ag-font-size-xs);
      color: var(--ag-text-secondary);
      text-align: left;
      border-radius: var(--ag-radius-sm);

      &:hover {
        cursor: pointer;
        background: var(--ag-bg-hover);
      }

      &.active,
      &.active:hover {
        color: var(--ag-color-primary);
        background: var(--ag-color-primary-light);
      }
    }

    .tree-caret {
      flex-shrink: 0;
      color: var(--ag-text-muted);
    }

    .tree-file-icon {
      flex-shrink: 0;
      color: var(--ag-text-muted);
    }

    .active .tree-file-icon {
      color: var(--ag-color-primary);
    }
  }

  .skill-file-view {
    display: flex;
    flex-direction: column;
    min-width: 0;
    height: 100%;
    min-height: 0;
  }

  .file-toolbar {
    display: flex;
    flex-shrink: 0;
    gap: 12px;
    align-items: center;
    height: 48px;
    padding: 0 24px;
    border-bottom: 1px solid var(--ag-border-color-light);

    .path {
      font-size: var(--ag-font-size-xs);
      font-weight: 700;
      color: var(--ag-text-secondary);
    }

    .segmented {
      display: flex;
      min-width: 104px;
      height: 32px;
      padding: 4px;
      margin-left: auto;
      background: var(--ag-bg-muted);
      border-radius: var(--ag-radius-sm);

      &-item {
        padding: 0 12px;
        font-size: var(--ag-font-size-xs);
        line-height: 24px;
        color: var(--ag-text-secondary);
        cursor: pointer;

        &.active {
          color: var(--ag-color-primary);
          background: var(--ag-bg-surface);
          border-radius: var(--ag-radius-sm);
        }
      }
    }
  }

  .skill-file-body {
    flex: 1;
    min-height: 0;
    padding: 24px;
    overflow: auto;

    @include custom-scrollbar;

    // Skill 包内文件按正文口径展示，字号与上方路径栏一致，不再比路径栏更大；
    // 各级标题保留字号差（18 / 14 / 13 / 12），否则一级与二级标题看起来一样大

    :deep(.ag-markdown-view) {
      font-size: var(--ag-font-size-xs) !important;
      line-height: 20px !important;

      h1 {
        margin-top: 24px !important;
        margin-bottom: 12px !important;
        font-size: var(--ag-font-size-lg);
        line-height: 24px;
      }

      h2 {
        margin-top: 20px !important;
        margin-bottom: 10px !important;
        font-size: var(--ag-font-size-base);
        line-height: 22px;
      }

      h3 {
        margin-top: 16px !important;
        margin-bottom: 8px !important;
        font-size: 13px;
        line-height: 21px;
      }

      h4,
      h5,
      h6 {
        margin-top: 16px !important;
        margin-bottom: 8px !important;
        font-size: var(--ag-font-size-xs);
        line-height: 20px;
      }

      p,
      li,
      table {
        font-size: var(--ag-font-size-xs);
        line-height: 20px;
      }
    }
  }
}
</style>
