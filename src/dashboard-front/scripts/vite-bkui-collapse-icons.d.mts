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

import type { Plugin } from 'vite';

export interface ICollapseIconUsage {
  file: string
  tag: string
  iconName: string
  pascalName: string
}

export declare const BKUI_COLLAPSE_EXPECTED_VERSION: string;
export declare const BKUI_COLLAPSE_ICONS_VIRTUAL_ID: string;
export declare const BKUI_COLLAPSE_KEEP_ICONS: readonly string[];

export declare function kebabToPascalIconName(iconName: string): string;
export declare function collectCollapseIconUsages(srcDir: string): ICollapseIconUsage[];
export declare function buildCollapseIconsVirtualModule(): string;
export declare function createBkuiCollapseIconTrimPlugin(): Plugin;
