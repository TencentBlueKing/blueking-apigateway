/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) 2026 Tencent. All rights reserved.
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

import type { Ref, ShallowUnwrapRef } from 'vue';

/** Markdown 编辑器工具栏按钮开关配置 */
export interface IMarkdownEditorToolbars {
  bold?: boolean
  italic?: boolean
  header?: boolean
  underline?: boolean
  strikethrough?: boolean
  mark?: boolean
  quote?: boolean
  ol?: boolean
  ul?: boolean
  link?: boolean
  image?: boolean
  code?: boolean
  table?: boolean
  alignleft?: boolean
  aligncenter?: boolean
  alignright?: boolean
  undo?: boolean
  redo?: boolean
  preview?: boolean
  subfield?: boolean
  readmodel?: boolean
  fullscreen?: boolean
}

/** 格式化类工具栏动作键名 */
export type MarkdownFormatAction
  = 'bold'
    | 'italic'
    | 'header'
    | 'underline'
    | 'strikethrough'
    | 'mark'
    | 'quote'
    | 'ol'
    | 'ul'
    | 'link'
    | 'image'
    | 'code'
    | 'table'
    | 'alignleft'
    | 'aligncenter'
    | 'alignright';

/** Markdown 编辑器组件 Props */
export interface IMarkdownEditorProps {
  toolbars?: IMarkdownEditorToolbars
  toolbarsFlag?: boolean
  subfield?: boolean
  defaultOpen?: 'edit' | 'preview'
  tabSize?: number
  fontSize?: number | string
  placeholder?: string
  theme?: 'light' | 'dark'
}

/** Markdown 编辑器内部 defineExpose 契约（含未解包 Ref） */
export interface IMarkdownEditorExpose {
  isFullscreen: Readonly<Ref<boolean>>
  exitFullscreen: () => void
  focus: () => void
}

/** Markdown 编辑器对外暴露实例类型（经 Vue 模板引用自动解包） */
export type IMarkdownEditorInstance = ShallowUnwrapRef<IMarkdownEditorExpose>;
