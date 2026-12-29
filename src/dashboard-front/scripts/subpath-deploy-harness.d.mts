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

export interface IEntrypointPlaceholder {
  placeholder: string
  replacementExpr: string
}

export interface IRenderDeployedHtmlOptions {
  dashboardUrl: string
  subpath: string
}

export interface ISubpathStaticServerOptions {
  distDir: string
  dashboardUrl: string
  subpath: string
  host?: string
}

export interface ISubpathRequestRecord {
  method: string
  rawUrl: string
  pathname: string
  status: number
  escaped: boolean
  hasDoubleSlash: boolean
  servedFile: string | null
  fallbackToIndex: boolean
}

export interface ISubpathStaticServer {
  origin: string
  port: number
  mountPrefix: string
  baseUrl: string
  renderedIndexHtml: string
  requests: ISubpathRequestRecord[]
  clearRequests: () => void
  close: () => Promise<void>
}

export declare function normalizeMountPrefix(subpath: string): string;

export declare function parseEntrypointPlaceholders(
  entrypointScript: string,
): IEntrypointPlaceholder[];

export declare function renderDeployedIndexHtml(
  rawHtml: string,
  options: IRenderDeployedHtmlOptions,
): string;

export declare function startSubpathStaticServer(
  options: ISubpathStaticServerOptions,
): Promise<ISubpathStaticServer>;
