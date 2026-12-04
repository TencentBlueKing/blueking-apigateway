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

import { ref } from 'vue';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const {
  deleteMcpAppPermissionMock,
  downloadFileMock,
  exportMcpAppPermissionsMock,
  messageErrorMock,
  messageMock,
  showLoginModalMock,
} = vi.hoisted(() => ({
  deleteMcpAppPermissionMock: vi.fn(),
  downloadFileMock: vi.fn(),
  exportMcpAppPermissionsMock: vi.fn(),
  messageErrorMock: vi.fn(),
  messageMock: vi.fn(),
  showLoginModalMock: vi.fn(),
}));

vi.mock('bkui-vue', () => ({ Message: messageMock }));
vi.mock('@blueking/login-modal', () => ({ showLoginModal: showLoginModalMock }));
vi.mock('@/locales', () => ({ t: (key: string) => key }));
vi.mock('@/stores', () => ({ useEnv: () => ({ env: { BK_DASHBOARD_FE_URL: '' } }) }));
vi.mock('@/utils', async () => {
  const { parseURL } = await vi.importActual<typeof import('@/utils/url')>('@/utils/url');
  return {
    downloadFile: downloadFileMock,
    messageError: messageErrorMock,
    parseURL,
  };
});
vi.mock('@/services/source/gateway/mcp-server/permission', () => ({
  deleteMcpAppPermission: deleteMcpAppPermissionMock,
  exportMcpAppPermissions: exportMcpAppPermissionsMock,
}));

import { useMcpPermission } from '@/hooks/use-mcp-permission';
import registerResponseMiddleware from '@/services/http/middleware/response';

interface IInterceptorPair {
  onFulfilled?: (val: unknown) => unknown
  onRejected?: (err: unknown) => unknown
}

/** 构造与 Axios 一致的两层响应错误拦截链，用于验证公共中间件与 hook 的联动提示次数。 */
const createResponseRejectionRunner = () => {
  const handlers: IInterceptorPair[] = [];
  registerResponseMiddleware({
    use: (onFulfilled?: (val: unknown) => unknown, onRejected?: (err: unknown) => unknown) => {
      handlers.push({
        onFulfilled,
        onRejected,
      });
      return handlers.length - 1;
    },
  } as unknown as Parameters<typeof registerResponseMiddleware>[0]);

  return async (error: unknown) => {
    let current = error;
    for (const handler of handlers) {
      if (handler.onRejected) {
        try {
          return await handler.onRejected(current);
        }
        catch (nextError) {
          current = nextError;
        }
      }
    }
    throw current;
  };
};

describe('hooks/use-mcp-permission', () => {
  const originalLocation = window.location;

  beforeEach(() => {
    deleteMcpAppPermissionMock.mockReset();
    downloadFileMock.mockReset();
    exportMcpAppPermissionsMock.mockReset();
    messageErrorMock.mockReset();
    messageMock.mockReset();
    showLoginModalMock.mockReset();
    window.BK_DASHBOARD_URL = 'https://apigw.example.com/api';

    Object.defineProperty(window, 'location', {
      configurable: true,
      writable: true,
      value: {
        href: 'https://apigw.example.com/gateways',
        origin: 'https://apigw.example.com',
      },
    });
  });

  afterEach(() => {
    Object.defineProperty(window, 'location', {
      configurable: true,
      writable: true,
      value: originalLocation,
    });
  });

  it('同时挂载两个实例时各自维护独立的 exportDropData，互不串扰且不暴露共享 exportType', () => {
    const permissionPage = useMcpPermission();
    const authAppsPage = useMcpPermission();

    expect(permissionPage.exportDropData).not.toBe(authAppsPage.exportDropData);
    expect('exportType' in permissionPage).toBe(false);

    // 初始态两者的“导出筛选项”均禁用
    expect(permissionPage.exportDropData.value.find(item => item.value === 'filtered')).toMatchObject({
      disabled: true,
      tooltips: '请先选择筛选条件',
    });
    expect(authAppsPage.exportDropData.value.find(item => item.value === 'filtered')).toMatchObject({
      disabled: true,
      tooltips: '请先选择筛选条件',
    });

    // 仅变更权限管理页的筛选条件（含 grant_type），已授权应用页应保持禁用
    const permissionFilter = ref({
      bk_app_code: '',
      mcp_server_id: '',
      grant_type: 'grant',
      state: 'appPerm',
    });
    permissionPage.getExportDropData(['bk_app_code', 'mcp_server_id', 'grant_type'], permissionFilter);

    expect(permissionPage.exportDropData.value.find(item => item.value === 'filtered')).toMatchObject({
      disabled: false,
      tooltips: '',
    });
    expect(authAppsPage.exportDropData.value.find(item => item.value === 'filtered')).toMatchObject({
      disabled: true,
      tooltips: '请先选择筛选条件',
    });

    // 已授权应用页开启筛选，同时清空权限管理页筛选，两者仍保持各自状态
    const authAppsFilter = ref({
      bk_app_code: 'demo-app',
      grant_type: '',
      order_by: '-effective_time',
    });
    authAppsPage.getExportDropData(['bk_app_code', 'grant_type'], authAppsFilter);

    permissionFilter.value.grant_type = '';
    permissionPage.getExportDropData(['bk_app_code', 'mcp_server_id', 'grant_type'], permissionFilter);

    expect(permissionPage.exportDropData.value.find(item => item.value === 'filtered')).toMatchObject({
      disabled: true,
      tooltips: '请先选择筛选条件',
    });
    expect(authAppsPage.exportDropData.value.find(item => item.value === 'filtered')).toMatchObject({
      disabled: false,
      tooltips: '',
    });

    // 仅存在非关注字段（如 order_by / state）时，仍视为无筛选并保持禁用
    authAppsPage.getExportDropData(['bk_app_code', 'grant_type'], () => ({
      bk_app_code: '',
      grant_type: '',
      order_by: '-effective_time',
    }));
    expect(authAppsPage.exportDropData.value.find(item => item.value === 'filtered')).toMatchObject({
      disabled: true,
      tooltips: '请先选择筛选条件',
    });
  });

  it('handleExport 按本次点击项发送全量/过滤导出请求，剔除 state 与空值并弹出成功提示', async () => {
    exportMcpAppPermissionsMock.mockResolvedValue(undefined);
    const { handleExport } = useMcpPermission();

    const filterRef = ref({
      bk_app_code: 'app-a',
      mcp_server_id: '',
      grant_type: 'apply',
      state: 'appPerm',
    });

    await handleExport(101, {
      value: 'all',
      label: '导出全部',
    }, filterRef);

    expect(exportMcpAppPermissionsMock).toHaveBeenNthCalledWith(1, 101, {
      bk_app_code: 'app-a',
      grant_type: 'apply',
      export_type: 'all',
    });

    // 支持 getter 形式传入过滤参数（例如已授权应用页补全 mcp_server_id）
    await handleExport(101, {
      value: 'filtered',
      label: '导出筛选项',
    }, () => ({
      bk_app_code: 'app-b',
      grant_type: '',
      mcp_server_id: 22,
    }));

    expect(exportMcpAppPermissionsMock).toHaveBeenNthCalledWith(2, 101, {
      bk_app_code: 'app-b',
      mcp_server_id: 22,
      export_type: 'filtered',
    });

    expect(messageMock).toHaveBeenCalledTimes(2);
    expect(messageMock).toHaveBeenNthCalledWith(1, {
      message: '导出成功',
      theme: 'success',
    });
    expect(messageMock).toHaveBeenNthCalledWith(2, {
      message: '导出成功',
      theme: 'success',
    });
  });

  it('handleExport 失败时解析 Blob 或普通错误并给出失败反馈，取消请求时静默跳过', async () => {
    const { handleExport } = useMcpPermission();
    const filter = ref({ bk_app_code: 'app-a' });
    const filteredOption = {
      value: 'filtered',
      label: '导出筛选项',
    };

    // 1. Blob 包装的后端 JSON 错误
    exportMcpAppPermissionsMock.mockRejectedValueOnce(
      new Blob([JSON.stringify({ error: { message: '无权限导出该网关数据' } })], { type: 'application/json' }),
    );
    await handleExport(101, filteredOption, filter);
    expect(messageMock).toHaveBeenLastCalledWith({
      message: '无权限导出该网关数据',
      theme: 'error',
    });

    // 2. 无法解析为 JSON 的 Blob 回退默认错误文案
    exportMcpAppPermissionsMock.mockRejectedValueOnce(new Blob(['500 Internal Error'], { type: 'text/plain' }));
    await handleExport(101, filteredOption, filter);
    expect(messageMock).toHaveBeenLastCalledWith({
      message: '导出失败',
      theme: 'error',
    });

    // 3. 普通错误对象提取 error.message
    exportMcpAppPermissionsMock.mockRejectedValueOnce({ error: { message: '导出参数无效' } });
    await handleExport(101, filteredOption, filter);
    expect(messageMock).toHaveBeenLastCalledWith({
      message: '导出参数无效',
      theme: 'error',
    });

    // 4. 请求取消不弹窗
    messageMock.mockClear();
    exportMcpAppPermissionsMock.mockRejectedValueOnce({
      code: 'CANCEL',
      message: '请求已取消',
    });
    await handleExport(101, filteredOption, filter);
    expect(messageMock).not.toHaveBeenCalled();
  });

  it('联动 responseMiddleware 时：超时、断网与 401 不重复提示，Blob 后端错误仅由 hook 提示一次', async () => {
    const runRejected = createResponseRejectionRunner();
    const { handleExport } = useMcpPermission();
    const filter = ref({ bk_app_code: 'app-a' });
    const filteredOption = {
      value: 'filtered',
      label: '导出筛选项',
    };

    // 1. 请求超时（ECONNABORTED）：仅全局层弹一次，hook 不再重复弹 Message
    exportMcpAppPermissionsMock.mockImplementationOnce(() => runRejected({ code: 'ECONNABORTED' }));
    await handleExport(101, filteredOption, filter);
    expect(messageErrorMock).toHaveBeenCalledTimes(1);
    expect(messageErrorMock).toHaveBeenCalledWith('请求超时');
    expect(messageMock).not.toHaveBeenCalled();

    messageErrorMock.mockClear();
    messageMock.mockClear();

    // 2. 无响应断网错误：仅全局层弹一次，hook 不再重复弹 Message
    exportMcpAppPermissionsMock.mockImplementationOnce(() => runRejected({ message: 'Network Error' }));
    await handleExport(101, filteredOption, filter);
    expect(messageErrorMock).toHaveBeenCalledTimes(1);
    expect(messageErrorMock).toHaveBeenCalledWith('https://apigw.example.com/api 无法访问');
    expect(messageMock).not.toHaveBeenCalled();

    messageErrorMock.mockClear();
    messageMock.mockClear();

    // 3. 登录态失效（JSON 401）：全局层触发登录跳转，不额外弹错误提示
    exportMcpAppPermissionsMock.mockImplementationOnce(() => runRejected({
      response: {
        status: 401,
        statusText: 'Unauthorized',
        config: { payload: { catchError: true } },
        data: {
          error: {
            code: 'UNAUTHENTICATED',
            message: 'please login',
            data: { login_url: 'https://login.example.com/plain' },
          },
        },
      },
    }));
    await handleExport(101, filteredOption, filter);
    expect(window.location.href).toBe(
      'https://login.example.com/plain/?is_from_logout=1&c_url=https://apigw.example.com/gateways',
    );
    expect(messageErrorMock).not.toHaveBeenCalled();
    expect(messageMock).not.toHaveBeenCalled();

    // 4. 空响应体 401（reject RequestError(401)）：hook 不额外弹错误提示
    exportMcpAppPermissionsMock.mockImplementationOnce(() => runRejected({
      response: {
        status: 401,
        statusText: 'Unauthorized',
        config: { payload: { catchError: true } },
      },
    }));
    await handleExport(101, filteredOption, filter);
    expect(messageErrorMock).not.toHaveBeenCalled();
    expect(messageMock).not.toHaveBeenCalled();

    // 5. 开启 catchError 的 Blob 业务错误：全局层静默，仅由 hook 解析并弹一次错误提示
    exportMcpAppPermissionsMock.mockImplementationOnce(() => runRejected({
      response: {
        status: 400,
        statusText: 'Bad Request',
        config: { payload: { catchError: true } },
        data: new Blob([JSON.stringify({ error: { message: '当前筛选条件下无数据可导出' } })], {
          type: 'application/json',
        }),
      },
    }));
    await handleExport(101, filteredOption, filter);
    expect(messageErrorMock).not.toHaveBeenCalled();
    expect(messageMock).toHaveBeenCalledTimes(1);
    expect(messageMock).toHaveBeenCalledWith({
      message: '当前筛选条件下无数据可导出',
      theme: 'error',
    });
  });

  it('handleDelete 调用删除接口并弹出成功提示', async () => {
    deleteMcpAppPermissionMock.mockResolvedValue(undefined);
    const { handleDelete } = useMcpPermission();

    await handleDelete(10, 20, 30);

    expect(deleteMcpAppPermissionMock).toHaveBeenCalledWith(10, 20, 30);
    expect(messageMock).toHaveBeenCalledWith({
      theme: 'success',
      message: '删除成功',
    });
  });
});
