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

import { defineStore } from 'pinia';
import { cloneDeep } from 'lodash-es';
import type { IAPITestOutput } from '@/services/types/gateway/api-test';
import type { IDebugPayloadSchema, ResourceDebugKey } from './types';

export const getResourceDebugKey = (gatewayId: number, stageId: number, resourceId: number): ResourceDebugKey =>
  `${gatewayId}:${stageId}:${resourceId}`;

interface IResourceDebugSettings {
  draft?: IDebugPayloadSchema
  response?: IAPITestOutput
  requestId?: number
}

export const useOnlineDebugging = defineStore('useOnlineDebugging', {
  state: () => ({
    resourceSettings: {} as Partial<Record<ResourceDebugKey, IResourceDebugSettings>>,
    requestSequence: 0,
  }),
  actions: {
    saveDraft(key: ResourceDebugKey, draft: IDebugPayloadSchema) {
      this.resourceSettings[key] = {
        ...this.resourceSettings[key],
        draft: cloneDeep(draft),
      };
    },
    clearResource(key: ResourceDebugKey) {
      delete this.resourceSettings[key];
    },
    startRequest(key: ResourceDebugKey) {
      const settings = this.resourceSettings[key];
      if (settings?.requestId !== undefined) return;

      const requestId = ++this.requestSequence;
      this.resourceSettings[key] = {
        ...settings,
        requestId,
      };
      return requestId;
    },
    finishRequest(key: ResourceDebugKey, requestId: number, response?: IAPITestOutput) {
      const settings = this.resourceSettings[key];
      // 关闭标签后，旧请求不能更新重新打开的同一资源。
      if (settings?.requestId !== requestId) return;

      if (response) settings.response = response;
      delete settings.requestId;
    },
  },
  getters: {
    getResourceSettings: state => (key: ResourceDebugKey) => state.resourceSettings[key],
  },
});
