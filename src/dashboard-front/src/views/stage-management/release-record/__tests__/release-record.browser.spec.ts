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

/* eslint-disable vue/one-component-per-file -- Browser tests define lightweight slider stubs and host wrapper. */

import '@/styles/index.scss';
import '@unocss/reset/tailwind-compat.css';
import { defineComponent, h, provide } from 'vue';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import { AG_TABLE_CONTEXT_KEY } from '@/components/base/ag-table/context';
import type { IDeployHistoryListOutput } from '@/services/types/gateway/programmable';
import type { IReleaseHistoryListOutput } from '@/services/types/gateway/release';
import { useGateway } from '@/stores/useGateway';

const {
  getDeployHistoriesMock,
  getReleaseHistoriesMock,
  programmableSliderShowMock,
  releaseSliderShowMock,
  routerPushMock,
} = vi.hoisted(() => ({
  getDeployHistoriesMock: vi.fn(),
  getReleaseHistoriesMock: vi.fn(),
  programmableSliderShowMock: vi.fn(),
  releaseSliderShowMock: vi.fn(),
  routerPushMock: vi.fn(),
}));

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: routerPushMock }),
}));

vi.mock('@/services/source/gateway/programmable', () => ({
  getDeployHistories: getDeployHistoriesMock,
}));

vi.mock('@/services/source/gateway/release', () => ({
  getReleaseHistories: getReleaseHistoriesMock,
}));

vi.mock('@/components/release/publish-event-slider/Index.vue', () => ({
  default: defineComponent({
    name: 'PublishEventSliderStub',

    props: {
      historyId: {
        type: Number,
        default: undefined,
      },
    },

    setup(_, { expose }) {
      expose({ showSideslider: releaseSliderShowMock });
      return () => null;
    },
  }),
}));

vi.mock('../../components/ReleaseProgrammableEvent.vue', () => ({
  default: defineComponent({
    name: 'ReleaseProgrammableEventStub',

    props: {
      deployId: {
        type: String,
        default: '',
      },
    },

    setup(props, { expose }) {
      expose({
        showSideslider: programmableSliderShowMock,
      });
      return () => h('div', { 'data-test': 'programmable-deploy-id' }, props.deployId);
    },
  }),
}));

import ReleaseRecordPage from '../Index.vue';

const createProgrammableRows = (): IDeployHistoryListOutput[] => [
  {
    deploy_id: 'deploy-uuid-001',
    history_id: null as unknown as number,
    commit_id: 'dfbf9cbcec2ca362434a',
    branch: 'main',
    source: 'version_publish',
    stage: {
      id: 1,
      name: 'stag',
    },
    status: 'failure',
    created_time: '2026-10-13 17:24:13 +0800',
    version: '1.0.1+stag',
    created_by: 'admin',
  },
  {
    deploy_id: '',
    history_id: 202,
    commit_id: '',
    branch: 'main',
    source: 'stage_disable',
    stage: {
      id: 1,
      name: 'stag',
    },
    status: 'success',
    created_time: '2026-10-13 17:20:00 +0800',
    version: '1.0.0+stag',
    created_by: 'admin',
  },
  {
    deploy_id: null as unknown as string,
    history_id: null as unknown as number,
    commit_id: 'dfbf9cbcec2ca362434a',
    branch: 'main',
    source: 'version_publish',
    stage: {
      id: 1,
      name: 'stag',
    },
    status: 'failure',
    created_time: '2026-10-13 17:19:33 +0800',
    version: '0.9.9+stag',
    created_by: 'admin',
  },
];

const createNormalRows = (): IReleaseHistoryListOutput[] => [
  {
    id: 101,
    stage: {
      id: 2,
      name: 'prod',
    },
    resource_version_display: '2.0.0',
    created_time: '2026-12-31 10:00:00 +0800',
    created_by: 'admin',
    source: 'version_publish',
    duration: 3,
    status: 'success',
    data_plane: null,
  },
];

describe('ReleaseRecord 表格 rowKey 真实浏览器回归', () => {
  beforeEach(() => {
    localStorage.clear();
    getDeployHistoriesMock.mockReset();
    getReleaseHistoriesMock.mockReset();
    programmableSliderShowMock.mockReset();
    releaseSliderShowMock.mockReset();
    routerPushMock.mockReset();
  });

  afterEach(() => {
    localStorage.clear();
  });

  const mountPage = async (kind: 0 | 1) => {
    const Host = defineComponent({
      setup() {
        provide(AG_TABLE_CONTEXT_KEY, {
          getNoticeHeight: () => 0,
        });
        const gatewayStore = useGateway();
        gatewayStore.setApigwId(42);
        gatewayStore.setCurrentGateway({
          id: 42,
          kind,
        });
        return () => h(ReleaseRecordPage);
      },
    });

    return renderWithApp(Host);
  };

  it('可编程网关记录缺少 id 且 deploy_id / history_id 存在空值时，TDesign Table 零 rowKey 报错且正常交互', async () => {
    const errorSpy = vi.spyOn(console, 'error');
    const warnSpy = vi.spyOn(console, 'warn');
    getDeployHistoriesMock.mockResolvedValue({
      count: 3,
      results: createProgrammableRows(),
    });

    const { screen } = await mountPage(1);

    await vi.waitFor(() => {
      const rows = screen.container.querySelectorAll('tbody tr');
      expect(rows).toHaveLength(3);
      expect(screen.container.textContent).toContain('1.0.1+stag');
      expect(screen.container.textContent).toContain('0.9.9+stag');
    });

    // 确认无 TDesign Table rowKey 错误输出，也不产生组件解析告警
    expect(
      errorSpy.mock.calls.filter(args => args.some(arg => String(arg).includes('rowKey is wrong'))),
    ).toHaveLength(0);
    expect(
      warnSpy.mock.calls.filter(args => String(args[0]).includes('Failed to resolve component')),
    ).toHaveLength(0);

    // 首行存在 deploy_id 时可打开可编程发布日志；无 deploy_id 的行按钮禁用
    const logButtons = [...screen.container.querySelectorAll<HTMLButtonElement>('tbody tr button')]
      .filter(btn => btn.textContent?.includes('发布日志'));
    expect(logButtons).toHaveLength(3);
    expect(logButtons[0].disabled).toBe(false);
    expect(logButtons[1].disabled).toBe(true);
    expect(logButtons[2].disabled).toBe(true);

    logButtons[0].click();
    await vi.waitFor(() => {
      expect(programmableSliderShowMock).toHaveBeenCalledTimes(1);
      expect(screen.container.querySelector('[data-test="programmable-deploy-id"]')?.textContent).toBe('deploy-uuid-001');
    });
  });

  it('普通网关发布记录沿用 id 作为稳定行键，TDesign Table 零 rowKey 报错', async () => {
    const errorSpy = vi.spyOn(console, 'error');
    getReleaseHistoriesMock.mockResolvedValue({
      count: 1,
      results: createNormalRows(),
    });

    const { screen } = await mountPage(0);

    await vi.waitFor(() => {
      const rows = screen.container.querySelectorAll('tbody tr');
      expect(rows).toHaveLength(1);
      expect(screen.container.textContent).toContain('2.0.0');
    });

    expect(
      errorSpy.mock.calls.filter(args => args.some(arg => String(arg).includes('rowKey is wrong'))),
    ).toHaveLength(0);

    const logButton = [...screen.container.querySelectorAll<HTMLButtonElement>('tbody tr button')]
      .find(btn => btn.textContent?.includes('发布日志'));
    expect(logButton).not.toBeUndefined();
    logButton!.click();
    await vi.waitFor(() => {
      expect(releaseSliderShowMock).toHaveBeenCalledTimes(1);
    });
  });
});
