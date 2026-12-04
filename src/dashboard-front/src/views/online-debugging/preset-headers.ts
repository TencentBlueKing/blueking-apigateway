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

import headersValues from '@/constants/headers-value';
import type { IPresetHeaderGroup } from './types';

const PRESET_HEADERS_STORAGE_KEY = 'presupposeHeaders';

// 默认预设分组：Content-Type: application/json
const getDefaultPresetHeaders = (): IPresetHeaderGroup[] => [{
  name: 'Default JSON Header',
  id: String(+new Date()),
  list: [{
    isEdit: false,
    id: +new Date(),
    name: 'Content-Type',
    value: 'application/json',
    instructions: '',
    options: headersValues,
  }],
}];

/**
 * 读取本地预设 headers；首次使用时写入默认预设
 */
export const loadPresetHeaders = (): IPresetHeaderGroup[] => {
  let local = localStorage.getItem(PRESET_HEADERS_STORAGE_KEY);
  if (!local) {
    local = JSON.stringify(getDefaultPresetHeaders());
    localStorage.setItem(PRESET_HEADERS_STORAGE_KEY, local);
  }
  return (JSON.parse(local) as IPresetHeaderGroup[]) || [];
};

/**
 * 保存本地预设 headers
 */
export const savePresetHeaders = (list: IPresetHeaderGroup[]) => {
  localStorage.setItem(PRESET_HEADERS_STORAGE_KEY, JSON.stringify(list));
};
