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

/**
 * 预览区允许的 HTML 标签：在 js-xss 默认标签集上按预览实际需要收敛
 * （未包含 label/main/map/q/ruby/samp/time/var 等），固定展示范围，避免默认白名单随上游版本漂移
 */
const ALLOWED_TAGS = [
  'address',
  'article',
  'aside',
  'b',
  'big',
  'br',
  'caption',
  'center',
  'cite',
  'code',
  'dd',
  'dl',
  'dt',
  'em',
  'figcaption',
  'figure',
  'footer',
  'h1',
  'h2',
  'h3',
  'h4',
  'h5',
  'h6',
  'header',
  'hr',
  'i',
  'kbd',
  'li',
  'mark',
  'nav',
  'p',
  'pre',
  's',
  'section',
  'small',
  'span',
  'strike',
  'strong',
  'sub',
  'summary',
  'sup',
  'tt',
  'u',
];

/** 允许携带属性的标签：仅保留无脚本能力的属性，全部事件属性与 style 一律禁止 */
const ALLOWED_ATTRS: Record<string, string[]> = {
  a: ['href', 'title', 'target', 'rel'],
  abbr: ['title'],
  area: ['shape', 'coords', 'href', 'alt'],
  audio: ['src', 'autoplay', 'controls', 'loop', 'muted', 'preload'],
  bdi: ['dir'],
  bdo: ['dir'],
  blockquote: ['cite'],
  col: ['align', 'valign', 'span', 'width'],
  colgroup: ['align', 'valign', 'span', 'width'],
  del: ['datetime'],
  details: ['open'],
  div: ['align'],
  font: ['color', 'size', 'face'],
  img: ['src', 'alt', 'title', 'width', 'height', 'loading'],
  ins: ['datetime'],
  ol: ['start', 'type'],
  table: ['width', 'border', 'align', 'valign'],
  tbody: ['align', 'valign'],
  td: ['width', 'rowspan', 'colspan', 'align', 'valign'],
  tfoot: ['align', 'valign'],
  th: ['width', 'rowspan', 'colspan', 'align', 'valign'],
  thead: ['align', 'valign'],
  tr: ['align', 'valign'],
  ul: ['type'],
  video: ['src', 'autoplay', 'controls', 'loop', 'muted'],
};

/**
 * AgMarkdownEditor 预览区内容过滤配置：
 * - whiteList 为默认标签集的收敛子集，保留标题、列表、表格、代码块、高亮与对齐等预览必需标签
 * - 所有白名单标签统一允许 class（标题锚点、hljs-* 代码高亮、复制按钮等渲染结果依赖），其余属性见 ALLOWED_ATTRS
 * - 非白名单标签转义后按文本展示，不静默丢失正文内容
 * - script/style/iframe 等非正文标签连同内容一并移除
 */
export const MARKDOWN_XSS_OPTIONS = {
  whiteList: {
    ...Object.fromEntries(ALLOWED_TAGS.map(tag => [tag, ['class'] as string[]])),
    ...Object.fromEntries(
      Object.entries(ALLOWED_ATTRS).map(([tag, attrs]) => [tag, ['class', ...attrs]]),
    ),
  },
  stripIgnoreTagBody: ['script', 'style', 'iframe', 'object', 'embed', 'form', 'link', 'meta'],
};
