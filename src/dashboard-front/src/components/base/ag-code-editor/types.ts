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

export type CodeEditorLanguage = 'yaml' | 'json';

export type CodeEditorTheme = 'vs-dark' | 'import-theme' | 'Visual Studio' | 'vs' | 'light' | 'light-muted';

/** 1-based 源码行列位置 */
export interface ICodeEditorPosition {
  lineNumber: number
  column: number
}

/** 1-based 源码范围（兼容既有业务校验与错误定位数据结构） */
export interface ICodeEditorRange {
  startLineNumber: number
  startColumn: number
  endLineNumber: number
  endColumn: number
}

/** 外部注入的错误诊断标记 */
export interface ICodeEditorMarker extends ICodeEditorRange {
  message: string
}

/** 运行时可动态调整的编辑器选项 */
export interface ICodeEditorRuntimeOptions {
  readOnly?: boolean
  glyphMargin?: boolean
  fontSize?: number
  lineHeight?: number
}

/** 文档内容变更事件载荷 */
export interface ICodeEditorChangeEvent {
  value: string
  versionId: number
}
