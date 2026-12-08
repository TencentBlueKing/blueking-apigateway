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

/**
 * @description 配置 BkUserDisplayName 组件
 * @param {string} tenantId 要覆盖的租户 id
 */
import BkUserDisplayNameModule from '@blueking/bk-user-display-name';
import { useEnv } from '@/stores/useEnv';
import { useUserInfo } from '@/stores/useUserInfo';

// 该包是带 __esModule 标记的 CommonJS 包。Vite 8 按 Node 语义处理默认导入，
// 拿到的是整个 module.exports，需要再取一次 default；旧的互操作规则下直接就是类本身
const BkUserDisplayName = (
  BkUserDisplayNameModule as unknown as { default?: typeof BkUserDisplayNameModule }
).default ?? BkUserDisplayNameModule;

export function useBkUserDisplayName() {
  const userStore = useUserInfo();
  const envStore = useEnv();
  const configure = (info?: {
    tenantId?: string
    apiBaseUrl?: string
  }) => {
    return BkUserDisplayName.configure({
      tenantId: info?.tenantId || userStore.info.tenant_id || 'default',
      apiBaseUrl: info?.apiBaseUrl || envStore.tenantUserDisplayAPI,
    });
  };

  watch(() => envStore.tenantUserDisplayAPI, () => {
    configure();
  }, {
    immediate: true,
    deep: true,
  });

  return { configure };
}
