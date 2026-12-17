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

import type { IAuthConfig } from '@/types/resource';
import type { IMCPSelections } from '@/types/mcp-server';
import { parseResourceAuthConfig } from '@/utils/auth-config';

/** 解析工具选中项中的资源鉴权配置，缺失字段按未开启处理 */
export const getMcpToolAuthConfig = (payload: IMCPSelections): IAuthConfig => {
  const config = parseResourceAuthConfig(payload?.contexts?.resource_auth?.config);
  return {
    auth_verified_required: config?.auth_verified_required ?? false,
    app_verified_required: config?.app_verified_required ?? false,
    resource_perm_required: config?.resource_perm_required ?? false,
  };
};
