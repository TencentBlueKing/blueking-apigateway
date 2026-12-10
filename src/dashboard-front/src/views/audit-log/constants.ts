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
import type { AuditOpObjectType } from '@/services/types/gateway/audit';

// 操作对象展示文案，key 与 AuditOpObjectType 一一对应，缺项即编译报错
const AUDIT_OP_OBJECT_TYPE_LABELS: Record<AuditOpObjectType, string> = {
  gateway: t('网关'),
  stage: t('环境'),
  resource: t('资源'),
  resource_doc: t('资源文档'),
  resource_version: t('资源版本'),
  release: t('发布'),
  gateway_label: t('网关标签'),
  plugin: t('插件'),
  backend: t('后端服务'),
  stage_backend: t('环境后端配置'),
  permission: t('应用权限'),
  mcp_server: 'MCP Server',
  mcp_server_permission: t('MCP Server 应用权限'),
  skill: 'Skill',
};

export const AUDIT_OPTIONS = {
  OPObjectType: (Object.entries(AUDIT_OP_OBJECT_TYPE_LABELS) as [AuditOpObjectType, string][]).map(
    ([value, name]) => ({
      name,
      value,
    }),
  ),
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
