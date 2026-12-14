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

import { defineAsyncComponent } from 'vue';

/** mavon-editor 工具栏配置项 */
export interface IMavonEditorToolbars {
  bold?: boolean
  italic?: boolean
  header?: boolean
  underline?: boolean
  strikethrough?: boolean
  mark?: boolean
  superscript?: boolean
  subscript?: boolean
  quote?: boolean
  ol?: boolean
  ul?: boolean
  link?: boolean
  imagelink?: boolean
  code?: boolean
  table?: boolean
  fullscreen?: boolean
  readmodel?: boolean
  htmlcode?: boolean
  help?: boolean
  undo?: boolean
  redo?: boolean
  trash?: boolean
  save?: boolean
  navigation?: boolean
  alignleft?: boolean
  aligncenter?: boolean
  alignright?: boolean
  subfield?: boolean
  preview?: boolean
}

/** mavon-editor 组件实例常用属性 */
export interface IMavonEditorInstance {
  s_fullScreen?: boolean
  $el?: HTMLElement
}

export default defineAsyncComponent(async () => {
  const [{ default: editor }] = await Promise.all([
    import('mavon-editor'),
    import('mavon-editor/dist/css/index.css'),
  ]);

  return editor.mavonEditor;
});
