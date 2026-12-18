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

import MarkdownIt, { type Env } from 'markdown-it';
import { highlightCode } from './highlight';

export interface IMarkdownHeading {
  id: string
  name: string
}

export interface IRenderedMarkdown {
  html: string
  headings: IMarkdownHeading[]
}

// markdown-it 15 的 env 类型带索引签名，需继承 Env 才能传给 render
interface IMarkdownRenderEnv extends Env {
  headings: IMarkdownHeading[]
}

interface ICreateMarkdownRendererOptions {
  // 是否给 ### 标题注入 id 并收集标题（API 文档右侧导航需要）
  withHeadingIds?: boolean
  // 是否为代码块包裹复制按钮（默认开启；编辑器实时预览场景可传 false 关闭）
  withCopyButton?: boolean
  // 是否渲染链接（默认开启；禁用后链接仅保留文本，不输出可点击的 a 标签）
  withLink?: boolean
}

/**
 * 创建统一的 Markdown 渲染器
 * - 默认为代码块包裹复制按钮（可通过 withCopyButton: false 关闭）
 * - 非页内锚点链接默认在新窗口打开（可通过 withLink: false 关闭）
 */
export function createMarkdownRenderer(options?: ICreateMarkdownRendererOptions) {
  const withLink = options?.withLink !== false;
  const md = new MarkdownIt({
    linkify: false,
    html: true,
    breaks: true,
    // 代码块统一走公共高亮工具：指定语言优先，未标注语言时自动识别
    highlight: (str: string, lang: string) => highlightCode(str, lang, true),
  });

  if (options?.withCopyButton !== false) {
    // 代码块：渲染复制按钮，按钮与代码块一起作为 HTML 字符串输出，不会被 Vue 重绘清掉
    const defaultFence = md.renderer.rules.fence || function (tokens, idx, options, env, self) {
      return self.renderToken(tokens, idx, options);
    };
    md.renderer.rules.fence = (tokens, idx, options, env, self) => {
      const html = defaultFence(tokens, idx, options, env, self);
      return `
      <div class="pre-wrapper">
        <button class="ag-copy-btn" type="button">
          <span class="apigateway-icon icon-ag-copy-info"></span>
        </button>
        ${html}
      </div>
    `;
    };
  }

  // 表格：外包横向滚动容器，单元格内容包一层便于折叠展示与 hover 查看完整内容
  const defaultTableOpen = md.renderer.rules.table_open || function (tokens, idx, options, env, self) {
    return self.renderToken(tokens, idx, options);
  };
  md.renderer.rules.table_open = (tokens, idx, options, env, self) => (
    `<div class="ag-markdown-table-wrapper">${defaultTableOpen(tokens, idx, options, env, self)}`
  );

  const defaultTableClose = md.renderer.rules.table_close || function (tokens, idx, options, env, self) {
    return self.renderToken(tokens, idx, options);
  };
  md.renderer.rules.table_close = (tokens, idx, options, env, self) => (
    `${defaultTableClose(tokens, idx, options, env, self)}</div>`
  );

  const defaultTdOpen = md.renderer.rules.td_open || function (tokens, idx, options, env, self) {
    return self.renderToken(tokens, idx, options);
  };
  md.renderer.rules.td_open = (tokens, idx, options, env, self) => (
    `${defaultTdOpen(tokens, idx, options, env, self)}<div class="ag-markdown-table-cell">`
  );

  const defaultTdClose = md.renderer.rules.td_close || function (tokens, idx, options, env, self) {
    return self.renderToken(tokens, idx, options);
  };
  md.renderer.rules.td_close = (tokens, idx, options, env, self) => (
    `</div>${defaultTdClose(tokens, idx, options, env, self)}`
  );

  // 链接：默认非页内锚点在新窗口打开；关闭链接渲染时只保留文本，不输出 a 标签
  if (withLink) {
    const defaultLinkOpen = md.renderer.rules.link_open || function (tokens, idx, options, env, self) {
      return self.renderToken(tokens, idx, options);
    };
    md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
      const token = tokens[idx];
      const href = String(token.attrGet('href') ?? '').trim();
      if (!href.startsWith('#')) {
        const targetIndex = token.attrIndex('target');
        if (targetIndex < 0) {
          token.attrPush(['target', '_blank']);
        }
        else {
          token.attrs![targetIndex][1] = '_blank';
        }
        const relIndex = token.attrIndex('rel');
        if (relIndex < 0) {
          token.attrPush(['rel', 'noopener noreferrer']);
        }
        else {
          token.attrs![relIndex][1] = 'noopener noreferrer';
        }
      }
      return defaultLinkOpen(tokens, idx, options, env, self);
    };
  }
  else {
    md.renderer.rules.link_open = () => '';
    md.renderer.rules.link_close = () => '';
  }

  if (!withLink) {
    // 按标签边界移除实际的 a 开闭标签并保留内部内容，避免误伤属性值里的字面量或拼接出新链接
    const rawTextTags = new Set(['script', 'style', 'textarea', 'title']);
    const stripAnchorTags = (html: string) => {
      let result = '';
      let index = 0;
      let rawTextTag = '';
      const lowerHtml = html.toLowerCase();
      while (index < html.length) {
        if (rawTextTag) {
          const closeTag = `</${rawTextTag}`;
          let closeIndex = lowerHtml.indexOf(closeTag, index);
          while (closeIndex >= 0) {
            const delimiter = lowerHtml[closeIndex + closeTag.length];
            if (!delimiter || /[\s/>]/.test(delimiter)) break;
            closeIndex = lowerHtml.indexOf(closeTag, closeIndex + closeTag.length);
          }
          if (closeIndex < 0) {
            result += html.slice(index);
            break;
          }
          result += html.slice(index, closeIndex);
          index = closeIndex;
          rawTextTag = '';
          continue;
        }
        const ltIndex = html.indexOf('<', index);
        if (ltIndex < 0) {
          result += html.slice(index);
          break;
        }
        result += html.slice(index, ltIndex);
        if (html.startsWith('<!--', ltIndex)) {
          const commentEnd = html.indexOf('-->', ltIndex + 4);
          const sectionEnd = commentEnd < 0 ? html.length : commentEnd + 3;
          result += html.slice(ltIndex, sectionEnd);
          index = sectionEnd;
          continue;
        }
        if (html[ltIndex + 1] === '!' || html[ltIndex + 1] === '?') {
          const declarationEnd = html.indexOf('>', ltIndex + 2);
          const sectionEnd = declarationEnd < 0 ? html.length : declarationEnd + 1;
          result += html.slice(ltIndex, sectionEnd);
          index = sectionEnd;
          continue;
        }
        const tagMatch = /^<(\/?)([a-zA-Z][^\s/>]*)/.exec(html.slice(ltIndex));
        if (!tagMatch) {
          // 文本中的孤立 '<' 转义后再输出，避免删除标签后与后续内容拼接成新的标签
          result += '&lt;';
          index = ltIndex + 1;
          continue;
        }
        let tagEnd = ltIndex + tagMatch[0].length;
        let quote = '';
        for (; tagEnd < html.length; tagEnd += 1) {
          const char = html[tagEnd];
          if (quote) {
            if (char === quote) quote = '';
          }
          else if (char === '"' || char === '\'') {
            quote = char;
          }
          else if (char === '>') {
            break;
          }
        }
        if (tagEnd >= html.length) {
          result += '&lt;';
          index = ltIndex + 1;
          continue;
        }
        const tagSource = html.slice(ltIndex, tagEnd + 1);
        const tagName = tagMatch[2].toLowerCase();
        const isClosing = tagMatch[1] === '/';
        if (tagName !== 'a') {
          result += tagSource;
          if (!isClosing && rawTextTags.has(tagName) && !tagSource.endsWith('/>')) {
            rawTextTag = tagName;
          }
        }
        index = tagEnd + 1;
      }
      return result;
    };
    const defaultHtmlBlock = md.renderer.rules.html_block || function (tokens, idx) {
      return tokens[idx].content;
    };
    md.renderer.rules.html_block = (tokens, idx, options, env, self) => (
      stripAnchorTags(defaultHtmlBlock(tokens, idx, options, env, self))
    );
    const defaultHtmlInline = md.renderer.rules.html_inline || function (tokens, idx) {
      return tokens[idx].content;
    };
    md.renderer.rules.html_inline = (tokens, idx, options, env, self) => (
      stripAnchorTags(defaultHtmlInline(tokens, idx, options, env, self))
    );
  }

  const renderMarkdown = (content = ''): IRenderedMarkdown => {
    const renderEnv: IMarkdownRenderEnv = { headings: [] };
    return {
      html: md.render(content, renderEnv),
      headings: renderEnv.headings,
    };
  };

  if (options?.withHeadingIds) {
    md.renderer.rules.heading_open = function (tokens, idx, options, env, self) {
      const curToken = tokens[idx];
      const nextToken = tokens[idx + 1];
      const renderEnv = env as IMarkdownRenderEnv;
      // 找到 ### 标题，并且只包含一行文本的 token
      if (curToken.markup === '###' && nextToken?.type === 'inline') {
        const headingText = nextToken.content;
        const duplicateCount = renderEnv.headings.filter(item => item.name === headingText).length;
        const headingIdText = duplicateCount ? `${headingText}${duplicateCount + 1}` : headingText;
        // 给标题元素ID一个前缀，便于导航目录识别
        const idPrefix = 'doc-heading-';
        curToken.attrPush([
          'id',
          `${idPrefix}${headingIdText}`,
        ]);
        renderEnv.headings.push({
          id: `${idPrefix}${headingIdText}`,
          name: headingText,
        });
      }
      return self.renderToken(tokens, idx, options);
    };
  }

  return {
    md,
    renderMarkdown,
  };
}
