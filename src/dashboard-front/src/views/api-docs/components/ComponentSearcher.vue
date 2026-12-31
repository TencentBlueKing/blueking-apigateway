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
  <!--  组件搜索器  -->
  <div class="searcher">
    <BkDropdown
      ref="dropdown"
      :popover-options="popoverOptions"
      :disabled="curVersionList.length < 2"
    >
      <div class="dropdown-trigger-btn">
        <span>{{ curVersion.board_label }}</span>
        <i
          v-if="curVersionList.length > 1"
          class="ag-doc-icon apigateway-icon icon-ag-down-shape"
        />
      </div>
      <template #content>
        <BkDropdownMenu class="dropdown-trigger-content search-dropdown-list">
          <BkDropdownItem
            v-for="item in curVersionList"
            :key="item.board_label"
            :title="item.board_label"
            @click="() => triggerHandler(item)"
          >
            <a href="javascript:;">{{ item.board_label }}</a>
          </BkDropdownItem>
        </BkDropdownMenu>
      </template>
    </BkDropdown>
    <div class="input-wrapper search-result-box">
      <BkInput
        v-model="keyword"
        class="input"
        :placeholder="t('请输入 API 名称')"
        @input="handleSearch"
        @keydown="handleKeyup"
      />
      <div
        v-if="keyword"
        class="bk-dropdown-content is-show"
      >
        <BkLoading
          :loading="isLoading"
          :opacity="1"
        >
          <ul
            id="result-list"
            ref="searchListContainer"
            class="search-dropdown-list"
            :style="{ maxHeight: `${contentMaxHeight}px` }"
          >
            <template v-if="resultList.length">
              <li
                v-for="(item, index) of resultList"
                :key="index"
                @click="handleShowDoc(item, curVersion.board)"
              >
                <a href="javascript:;">
                  <p class="name">
                    <strong
                      v-bk-xss-html="hightlightSystemName(item)"
                      class="mr-5px"
                    />
                    <span v-bk-xss-html="hightlight(item)" />
                  </p>
                  <p class="desc">{{ item.description || t('暂无描述') }}</p>
                </a>
              </li>
            </template>
            <template v-else>
              <li>
                <a
                  href="javascript:;"
                  class="search-empty"
                >
                  {{ t('没有找到相应记录') }}
                </a>
              </li>
            </template>
          </ul>
        </BkLoading>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { escapeRegExp } from 'lodash-es';
import { searchAPI } from '@/services/source/docs/esb';
import type { IExtractApiReturn } from '@/services/types/utils';
import type { IDocsEsbBoardsSystemsListResponse as IBoard } from '@/services/types/docs/esb.ts';

type ISearchResult = IExtractApiReturn<typeof searchAPI>[number];

interface IProps { versionList?: IBoard[] }

const {
  versionList = [{
    board: '',
    board_label: '',
    categories: [],
  }],
} = defineProps<IProps>();

const { t } = useI18n();
const router = useRouter();

const curVersionList = ref<IBoard[]>([]);
const resultList = ref<ISearchResult[]>([]);
const keyword = ref('');
const contentMaxHeight = ref(410);
const selectIndex = ref(0);
const isLoading = ref(false);
const dropdown = useTemplateRef<{ hide?: () => void }>('dropdown');
const searchListContainer = useTemplateRef<HTMLElement>('searchListContainer');
const curVersion = ref<IBoard>({
  board: '',
  board_label: '',
  categories: [],
});
const popoverOptions = {
  boundary: 'body',
  placement: 'bottom-start',
};

watch(
  () => versionList,
  () => {
    if (versionList.length) {
      curVersion.value = versionList[0];
      curVersionList.value = versionList;
    }
  },
  { immediate: true },
);

const hightlight = (node: ISearchResult) => {
  if (keyword.value) {
    return node.name.replace(new RegExp(`(${escapeRegExp(keyword.value)})`), '<em class="keyword">$1</em>');
  }
  return node.name;
};
const hightlightSystemName = (node: ISearchResult) => {
  if (keyword.value) {
    return node.system_name.replace(
      new RegExp(`(${escapeRegExp(keyword.value.toUpperCase())})`),
      '<em class="keyword">$1</em>',
    );
  }
  return node.system_name;
};

const triggerHandler = (version: IBoard) => {
  curVersion.value = version;
  dropdown.value?.hide?.();
};
// 跳转指定组件
const handleShowDoc = (version: ISearchResult, board: string) => {
  router.push({
    name: 'ApiDocDetail',
    params: {
      board,
      curTab: 'component',
      targetName: version.system_name,
      componentName: version.name,
    },
  });
};
// 记录最新搜索请求序号，避免过期请求成功或失败覆盖当前结果与 loading 状态
let searchSeq = 0;

// 搜索
const handleSearch = async () => {
  const curKeyword = keyword.value || '';
  const seq = ++searchSeq;
  if (!curKeyword) {
    isLoading.value = false;
    resultList.value = [];
    return;
  }

  try {
    isLoading.value = true;
    selectIndex.value = 0;
    const curBoard = curVersion.value.board;
    const res = await searchAPI(curBoard, '-', { keyword: curKeyword });
    if (seq === searchSeq) {
      resultList.value = res;
    }
  }
  catch {
    // 请求失败由全局 HTTP 拦截器统一提示
  }
  finally {
    if (seq === searchSeq) {
      isLoading.value = false;
    }
  }
};
const handleKeyup = (e: KeyboardEvent) => {
  const curKeyCode = e.keyCode;
  const curLength = resultList.value.length;
  e.preventDefault?.();
  switch (curKeyCode) {
    // 上
    case 38:
      if (selectIndex.value === -1 || selectIndex.value === 0) {
        selectIndex.value = curLength - 1;
        if (searchListContainer.value) {
          searchListContainer.value.scrollTop = searchListContainer.value.scrollHeight;
        }
      }
      else {
        selectIndex.value -= 1;
        nextTick(() => {
          const curSelectNode = searchListContainer.value?.querySelector<HTMLElement>('li.cur');
          if (curSelectNode) {
            const { offsetTop } = curSelectNode;
            if (searchListContainer.value && offsetTop < searchListContainer.value.scrollTop) {
              searchListContainer.value.scrollTop -= 41;
            }
          }
        });
      }
      break;
    // 下
    case 40:
      if (selectIndex.value < curLength - 1) {
        selectIndex.value += 1;
        nextTick(() => {
          const curSelectNode = searchListContainer.value?.querySelector<HTMLElement>('li.cur');
          if (curSelectNode) {
            const { offsetTop } = curSelectNode;
            // searchListContainer 上下各有 6px 的 padding
            if (offsetTop > contentMaxHeight.value - 2 * 6) {
              // 每一个 item 是 41px height
              if (searchListContainer.value) {
                searchListContainer.value.scrollTop += 41;
              }
            }
          }
        });
      }
      else {
        selectIndex.value = 0;
        if (searchListContainer.value) {
          searchListContainer.value.scrollTop = 0;
        }
      }
      break;
    case 13:
      if (resultList.value[selectIndex.value]) {
        handleShowDoc(resultList.value[selectIndex.value], curVersion.value.board);
      }
      break;
    default:
      break;
  }
};

</script>

<style lang="scss" scoped>
.search-empty {
  line-height: 30px;
  text-align: center;
}

.bk-dropdown-content {
  top: 43px;
  width: 300px;
  min-width: 300px;
  max-height: 550px;
  padding: 4px 0;
  overflow: auto;
  background: var(--ag-bg-surface);
  border: 1px solid var(--ag-border-color);

  .search-dropdown-list {
    width: 100%;
  }
}

.searcher {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  width: 320px;
  height: 30px;
  background: var(--ag-bg-surface);
  border: 1px solid var(--ag-border-color-strong);
  border-radius: var(--ag-radius-sm);

  .dropdown-trigger-btn {
    height: 30px;
    padding-inline: 6px;
    font-size: var(--ag-font-size-xs);
    line-height: 28px;
    color: var(--ag-text-regular);
  }

  .input-wrapper {
    position: relative;
    flex: 1;
    width: 220px;
    line-height: 28px;

    .bk-dropdown-content {
      position: absolute;
      top: 28px;
      left: 0;
    }
  }

  .input {
    position: relative;
    height: 28px;
    font-size: var(--ag-font-size-xs);
    line-height: 12px;
    color: #000;
    outline: none;
    background: transparent;
    border: none;
    border-left: 1px solid var(--ag-border-color-strong);
    border-top-left-radius: 0;
    border-bottom-left-radius: 0;

    &::placeholder {
      color: var(--ag-text-disabled);
    }
  }
}

.dropdown-trigger-content {
  :deep(.bk-dropdown-item) {
    max-width: 300px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}

.bk-dropdown-content {
  box-shadow: none !important;

  .search-dropdown-list {
    a {
      color: var(--ag-text-regular);

      &:hover {
        color: var(--ag-color-primary);
        background-color: #eaf3ff;
      }
    }
  }
}

.search-empty {
  line-height: 30px !important;
  text-align: center;
}

.search-result-box {
  :deep(.search-dropdown-list) {
    width: 100%;
    font-size: var(--ag-font-size-xs);

    li {
      width: 100%;

      a {
        display: block;
        height: auto;
        padding: 6px 10px;
        margin-bottom: 9px;
        line-height: 1;
        color: var(--ag-text-regular);
        white-space: nowrap;

        &:hover {
          color: var(--ag-color-primary);
          background-color: #eaf3ff;
        }

        .name {
          display: block;
          margin-bottom: 5px;
          color: var(--ag-text-regular);

          .keyword {
            font-style: normal;
            color: var(--ag-color-primary);
          }
        }

        .desc {
          max-width: 290px;
          overflow: hidden;
          text-overflow: ellipsis;
          color: var(--ag-text-disabled);
          white-space: nowrap;
        }
      }
    }
  }
}
</style>
