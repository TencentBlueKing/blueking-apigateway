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
  <!--  SDK使用说明 Slider 的内容  -->
  <div class="py-24px px-40px">
    <BkSelect
      v-model="language"
      class="w-140px mb-16px"
      size="small"
      filterable
      :clearable="false"
      :input-search="false"
      :disabled="curTab === 'component'"
    >
      <BkOption
        v-for="lang in langList"
        :key="lang"
        :value="lang"
        :label="formatSdkLang(lang)"
      />
    </BkSelect>
    <div
      v-if="sdkDoc"
      id="sdk-instruction-markdown"
      :key="renderHtmlIndex"
      v-bk-xss-html="markdownHtml"
      class="ag-markdown-view"
    />
    <BkException
      v-else
      :description="t('没有对应文档')"
      scene="part"
      type="empty"
    />
  </div>
</template>

<script setup lang="ts">
import MarkdownIt from 'markdown-it';
import { highlightCode } from '@/utils/highlight';
import { copy } from '@/utils/copy';
import { getESBSDKDoc } from '@/services/source/docs/esb';
import { getGatewaySDKDoc } from '@/services/source/docs/gateway';
import { docTabKey } from '../utils/doc-context';
import type { IDocsSdksDocReadQuery } from '@/services/types/docs/gateway.ts';
import { useEnv } from '@/stores/useEnv';

const { t } = useI18n();
const envStore = useEnv();

const curTab = inject(docTabKey);

const formatSdkLang = (lang: string) => {
  if (!lang) {
    return '';
  }
  return lang.charAt(0).toUpperCase() + lang.slice(1);
};

const langList = computed(() => {
  if (curTab?.value === 'component') {
    return ['python'];
  }
  return envStore.env.BK_SDK_LANGUAGES || ['python'];
});

const language = ref('python');
const board = ref('default');
const sdkDoc = ref('');
const markdownHtml = ref('');
const renderKey = ref(0);
const renderHtmlIndex = ref(0);
const isLoading = ref(false);
const pagination = ref({
  offset: 0,
  count: 0,
  limit: 10,
});

const md = new MarkdownIt({
  linkify: false,
  html: true,
  breaks: true,
  highlight: (str: string, lang: string) => highlightCode(str, lang, true),
});

const initMarkdownHtml = (content: string) => {
  markdownHtml.value = md.render(content);
  renderHtmlIndex.value += 1;
  nextTick(() => {
    const markdownDom = document.getElementById('sdk-instruction-markdown');
    // 复制代码
    markdownDom?.querySelectorAll('a')
      .forEach((item) => {
        item.target = '_blank';
      });
    markdownDom?.querySelectorAll('pre')
      ?.forEach((item) => {
        const parentDiv = document.createElement('div');
        const btn = document.createElement('button');
        const codeBox = document.createElement('div');
        const code = item?.querySelector('code')?.innerText;
        parentDiv.className = 'pre-wrapper';
        btn.className = 'ag-copy-btn';
        codeBox.className = 'code-box';
        btn.innerHTML = '<span title="复制"><i class="apigateway-icon icon-ag-copy-info"></i></span>';
        btn.setAttribute('data-copy', code ?? '');
        parentDiv?.appendChild(btn);
        const codeEl = item?.querySelector('code');
        if (codeEl) codeBox?.appendChild(codeEl);
        item?.appendChild(codeBox);
        item?.parentNode?.replaceChild(parentDiv, item);
        parentDiv?.appendChild(item);
      });
    setTimeout(() => {
      const copyDoms = document.querySelectorAll<HTMLElement>('.ag-copy-btn');
      copyDoms.forEach((dom) => {
        dom.onclick = () => copy(dom.dataset.copy ?? '');
      });
    }, 1000);
  });
};

// 获取SDK 说明
const getSDKDoc = async () => {
  const lang = language.value as IDocsSdksDocReadQuery['language'];
  isLoading.value = true;
  try {
    if (curTab?.value === 'gateway') {
      const res = await getGatewaySDKDoc({ language: lang });
      sdkDoc.value = res.content;
    }
    else {
      const res = await getESBSDKDoc(board.value, { language: lang });
      sdkDoc.value = res.content;
    }
    isLoading.value = false;
    initMarkdownHtml(sdkDoc.value);
  }
  catch (e) {
    isLoading.value = false;
    throw e;
  }
};

const init = async () => {
  try {
    await getSDKDoc();
  }
  catch {
    sdkDoc.value = '';
    markdownHtml.value = '';
    pagination.value = {
      offset: 0,
      count: 0,
      limit: 10,
    };
  }
};

watch(
  [() => curTab?.value, language],
  () => {
    renderKey.value += 1;
    init();
  },
  {
    immediate: true,
  },
);

</script>

<style lang="scss" scoped>
:deep(.ag-markdown-view) {
  h1,
  h2,
  h3,
  h4,
  h5,
  h6 {
    margin: 25px 0 10px !important;
  }

  ol,
  pre {
    margin-top: 14px;
  }
}
</style>
