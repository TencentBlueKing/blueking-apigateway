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

import { useEnv } from '@/stores';

const envStore = useEnv();

// 以工厂函数惰性求值：路由模块加载早于 env-vars 返回，顶层常量会把开关默认值固化为旧方案类型
export const getDefaultFormData = () => ({
  time_start: '',
  time_end: '',
  keyword: '',
  bk_app_code: '',
  applied_by: envStore.useBkUserWeb ? '' : [],
  gateway_id: '',
  mcp_server_id: '',
  grant_dimension: '',
});
