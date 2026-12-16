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

export interface IApiEndpointEntry {
  file: string
  line: number
  exportName: string
  method: string
  path: string
}

export interface IApiFileAnalysis {
  endpoints: IApiEndpointEntry[]
  paramErrors: string[]
}

export interface IApiServicesCheckResult {
  errors: string[]
  fileCount: number
  endpointCount: number
}

export declare function checkDirectoryConventions(rootDir?: string): string[];
export declare function extractViteAliases(sourceText: string, fileName: string): Map<string, string>;
export declare function extractTsConfigAliases(tsconfigText: string, fileName?: string): Map<string, string>;
export declare function checkPathAliasSync(rootDir?: string): string[];
export declare function findTopLevelStoreCallsInSource(
  code: string,
  filePath: string,
  baseLine: number,
  storeRegistry: Map<string, Set<string>>,
  srcDir: string,
  rootDir?: string,
): string[];
export declare function checkModuleTopLevelStoreCalls(rootDir?: string): string[];
export declare function analyzeApiSourceFile(source: string, relPath: string): IApiFileAnalysis;
export declare function checkApiServices(rootDir?: string): IApiServicesCheckResult;
