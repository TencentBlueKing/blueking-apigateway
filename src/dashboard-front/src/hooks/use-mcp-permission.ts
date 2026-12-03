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

import type { MaybeRefOrGetter } from 'vue';
import { Message } from 'bkui-vue';
import { omit } from 'lodash-es';
import { t } from '@/locales';
import type { FilterValue } from '@/components/base/ag-table';
import type {
  IGatewaysMcpServersPermissionsListQuery,
  IMCPServerAppPermissionExportInput,
} from '@/services/types/gateway/mcp-server/permission.ts';
import type { IDropList } from '@/types/common';
import {
  deleteMcpAppPermission,
  exportMcpAppPermissions,
} from '@/services/source/gateway/mcp-server/permission';
import type { IPermissionApprovalFilterValue } from '@/types/mcp-server';
import { getRequestErrorMessage } from '@/utils/downloadFile';
import { filterSimpleEmpty } from '@/utils/filterEmptyValues';

type ExportType = IMCPServerAppPermissionExportInput['export_type'];

type ExportFilterData = FilterValue
  | IPermissionApprovalFilterValue
  | IGatewaysMcpServersPermissionsListQuery;

interface IErrorPayload {
  code?: number | string
  error?: {
    code?: string
    message?: string
  }
  message?: string
  response?: unknown
}

/**
 * 判断错误是否已由全局 HTTP 响应中间件处理（取消、超时、无响应断网或非 Blob 401），
 * 避免开启 catchError 的导出接口再次弹出重复提示。
 */
const isHandledByResponseMiddleware = (error: unknown): boolean => {
  if (!error || typeof error !== 'object' || error instanceof Blob) {
    return false;
  }

  const err = error as IErrorPayload;
  return (
    err.code === 'CANCEL'
    || err.code === 'ECONNABORTED'
    || err.code === 401
    || (err.code === -1 && !err.response)
    || err.error?.code === 'UNAUTHENTICATED'
  );
};

/** 从普通错误对象或 Blob 错误响应体中解析可读的失败文案；已由全局层处理的错误返回 null。 */
const resolveExportErrorMessage = async (error: unknown): Promise<string | null> => {
  if (isHandledByResponseMiddleware(error)) {
    return null;
  }

  return getRequestErrorMessage(error, t('导出失败'));
};

/** 处理 MCP 权限管理与已授权应用列表的删除及导出下拉逻辑（按调用实例隔离状态）。 */
export function useMcpPermission() {
  // 每次调用独立维护导出下拉状态，避免多页面同时挂载或切换时相互串扰
  const exportDropData = shallowRef<IDropList[]>([
    {
      value: 'all',
      label: t('导出全部'),
      tooltips: '',
      disabled: false,
    },
    {
      value: 'filtered',
      label: t('导出筛选项'),
      tooltips: t('请先选择筛选条件'),
      disabled: true,
    },
  ]);

  // 删除应用
  const handleDelete = async (gatewayId: number, mcpServerId: number, id: number) => {
    await deleteMcpAppPermission(gatewayId, mcpServerId, id);
    Message({
      theme: 'success',
      message: t('删除成功'),
    });
  };

  // 导出应用
  const handleExport = async (
    gatewayId: number,
    exportData: IDropList,
    filterData: MaybeRefOrGetter<ExportFilterData>,
  ) => {
    const rawFilter = toValue(filterData) ?? {};
    const params = {
      ...filterSimpleEmpty(omit(rawFilter, 'state')),
      export_type: exportData.value as ExportType,
    } satisfies IMCPServerAppPermissionExportInput;

    try {
      await exportMcpAppPermissions(gatewayId, params);
      Message({
        message: t('导出成功'),
        theme: 'success',
      });
    }
    catch (error) {
      // exportMcpAppPermissions 开启了 catchError: true，由调用方统一给出失败反馈
      const errorMessage = await resolveExportErrorMessage(error);
      if (errorMessage) {
        Message({
          message: errorMessage,
          theme: 'error',
        });
      }
    }
  };

  // 根据指定筛选字段更新“导出筛选项”的禁用态与提示
  const getExportDropData = (
    fields: string[],
    filterData: MaybeRefOrGetter<ExportFilterData>,
  ) => {
    const rawFilter = toValue(filterData) ?? {};
    const isExistFilter = fields.some(key => Boolean(Reflect.get(rawFilter, key)));

    exportDropData.value = exportDropData.value.map((item) => {
      if (item.value === 'filtered') {
        return {
          ...item,
          disabled: !isExistFilter,
          tooltips: isExistFilter ? '' : t('请先选择筛选条件'),
        };
      }
      return item;
    });
  };

  return {
    exportDropData,
    getExportDropData,
    handleDelete,
    handleExport,
  };
}
