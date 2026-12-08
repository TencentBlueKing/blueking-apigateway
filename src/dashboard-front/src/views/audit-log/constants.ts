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

import { t } from '@/locales';

export const AUDIT_OPTIONS = {
  OPObjectType: [
    {
      name: t('网关'),
      value: 'gateway',
    },
    {
      name: t('环境'),
      value: 'stage',
    },
    {
      name: t('资源'),
      value: 'resource',
    },
    {
      name: t('资源文档'),
      value: 'resource_doc',
    },
    {
      name: t('资源版本'),
      value: 'resource_version',
    },
    {
      name: t('发布'),
      value: 'release',
    },
    {
      name: t('标签'),
      value: 'gateway_label',
    },
    {
      name: t('插件'),
      value: 'plugin',
    },
    {
      name: t('后端服务'),
      value: 'backend',
    },
    {
      name: t('应用权限'),
      value: 'permission',
    },
    {
      name: 'MCP Server',
      value: 'mcp_server',
    },
  ],
  OPType: [
    {
      name: t('创建'),
      value: 'create',
    },
    {
      name: t('修改'),
      value: 'modify',
    },
    {
      name: t('删除'),
      value: 'delete',
    },
  ],
};

export const AUDIT_OPERATE_STATUS = [
  {
    name: t('成功'),
    value: 'success',
  },
];
