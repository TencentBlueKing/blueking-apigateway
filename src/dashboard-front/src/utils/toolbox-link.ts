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
import type { Router } from 'vue-router';

/**
 * 生成工具箱按 request_id 查询的完整链接
 * @param toolboxId 工具箱中的工具 id，缺省为“查询日志”
 */
export const buildToolboxLink = (router: Router, requestId: string, toolboxId?: number) => {
  const { href } = router.resolve({
    name: 'PlatformToolsToolbox',
    query: {
      request_id: requestId,
      toolbox_id: toolboxId?.toString(),
    },
  });
  return new URL(href, window.location.origin).toString();
};
