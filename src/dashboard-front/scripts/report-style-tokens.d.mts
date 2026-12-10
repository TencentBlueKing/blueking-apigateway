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

export type StyleTokenViolationType = 'unused-scss-var' | 'unused-css-var' | 'undefined-css-var' | 'parse-error';

export interface IStyleTokenViolation {
  type: StyleTokenViolationType
  file: string
  line: number
  name: string
  message: string
}

export interface ICssVarReference {
  name: string
  hasFallback: boolean
  fallback: string | null
}

export interface IScssVarReference {
  namespace: string | null
  name: string
}

export interface IAnalyzeStyleTokensOptions {
  rootDir?: string
  srcDir?: string
  postcssRootDir?: string
  includeThirdParty?: boolean
}

export interface IAnalyzeStyleTokensResult {
  fileCount: number
  scssDeclCount: number
  cssDeclCount: number
  cssUseCount: number
  violations: IStyleTokenViolation[]
}

export interface IRunStyleTokensReportOptions extends IAnalyzeStyleTokensOptions {
  strict?: boolean
  githubActions?: boolean
  logger?: Pick<Console, 'log' | 'warn'>
}

export interface IRunStyleTokensReportResult {
  exitCode: number
  result: IAnalyzeStyleTokensResult
}

export declare function extractCssVarReferences(text: string): ICssVarReference[];
export declare function extractScssVarReferences(text: string): IScssVarReference[];
export declare function analyzeStyleTokens(options?: IAnalyzeStyleTokensOptions): IAnalyzeStyleTokensResult;
export declare function runStyleTokensReport(options?: IRunStyleTokensReportOptions): IRunStyleTokensReportResult;
