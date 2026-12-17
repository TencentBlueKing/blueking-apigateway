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

export interface ILocaleEntry {
  line: number
  kind: string
  value?: string
  displayPath: string
}

export interface ILocaleMessageAnalysis {
  syntaxErrors: string[]
  placeholders: string[]
}

export interface ILocaleDuplicate {
  displayPath: string
  firstLine: number
  duplicateLine: number
}

export interface IParsedLocale {
  entries: Map<string, ILocaleEntry>
  duplicates: ILocaleDuplicate[]
}

export interface II18nCallSite {
  file: string
  line: number
  key: string
}

export interface IDynamicI18nCallSite {
  file: string
  line: number
  expression: string
}

export interface IExtractedI18nCalls {
  calls: II18nCallSite[]
  dynamicCalls: IDynamicI18nCallSite[]
}

export interface ISourceI18nCheckResult {
  fileCount: number
  totalCalls: number
  missing: II18nCallSite[]
  dynamicCalls: IDynamicI18nCallSite[]
}

export declare function parseJsonWithLocations(source: string): IParsedLocale;
export declare function analyzeLocaleMessage(message: string): ILocaleMessageAnalysis;
export declare function compareLocales(cn: IParsedLocale, en: IParsedLocale): string[];
export declare function extractI18nCallsFromSource(source: string, relPath: string): IExtractedI18nCalls;
export declare function extractStaticI18nCallsFromSource(source: string, relPath: string): II18nCallSite[];
export declare function checkSourceI18nKeys(
  srcDir: string,
  localeEntries: Map<string, ILocaleEntry>,
): ISourceI18nCheckResult;
