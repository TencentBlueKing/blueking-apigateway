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

import '@/styles/index.scss';
import '@unocss/reset/tailwind-compat.css';
import { defineComponent, h, shallowRef } from 'vue';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import { useEnv } from '@/stores/useEnv';
import { useGateway } from '@/stores/useGateway';
import CreateStage from '../CreateStage.vue';
import StageCheckDetail from '../StageCheckDetail.vue';
import type { IStageBackend } from '../stage-check';

const {
  copyMock,
  getStageBackendsMock,
  getStageDetailMock,
} = vi.hoisted(() => ({
  copyMock: vi.fn(),
  getStageBackendsMock: vi.fn(),
  getStageDetailMock: vi.fn(),
}));

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '1' } }),
}));

vi.mock('@/utils/copy', () => ({
  copy: copyMock,
}));

vi.mock('@/services/source/gateway/stage', () => ({
  createStage: vi.fn(),
  getStageBackends: getStageBackendsMock,
  getStageDetail: getStageDetailMock,
  updateStage: vi.fn(),
}));

vi.mock('@/services/source/gateway/backend', () => ({
  getBackendServiceList: vi.fn().mockResolvedValue({ results: [] }),
}));

const createMockBackends = (): IStageBackend[] => [
  {
    id: 1,
    name: 'default',
    kind: 'standard',
    config: {
      type: 'node',
      timeout: 30,
      loadbalance: 'roundrobin',
      hosts: [
        {
          scheme: 'https',
          host: 'test.com',
        },
      ],
    },
  },
  {
    id: 2,
    name: 'aaaaaa',
    kind: 'standard',
    config: {
      type: 'node',
      timeout: 30,
      loadbalance: 'roundrobin',
      hosts: [
        {
          scheme: 'http',
          host: 'sss.com',
        },
        {
          scheme: 'http',
          host: 'eee.com',
        },
      ],
      checks: {
        active: {
          type: 'http',
          timeout: 1,
          concurrency: 10,
          http_path: '/',
          healthy: {
            interval: 1,
            http_statuses: [200, 302],
            successes: 2,
          },
          unhealthy: {
            interval: 1,
            http_statuses: [429, 404, 500, 501, 502, 503, 504, 505],
            http_failures: 5,
            timeouts: 3,
          },
        },
        passive: {
          type: 'http',
          healthy: {
            http_statuses: [200, 201, 202, 203, 204, 205, 206, 207, 208, 226, 300, 301, 302, 303, 304, 305, 306, 307],
            successes: 2,
          },
          unhealthy: {
            http_statuses: [429, 500, 503],
            http_failures: 5,
            timeouts: 7,
          },
        },
      },
    },
  },
];

describe('StageCheckDetail & CreateStage check mode (browser)', () => {
  beforeEach(() => {
    document.body.innerHTML = '';
    copyMock.mockReset();
    getStageDetailMock.mockReset();
    getStageBackendsMock.mockReset();
  });

  it('按设计稿渲染基础信息、当前服务高亮与标签、无健康检查不分组及有健康检查分组表格，并支持折叠切换与复制', async () => {
    const backends = createMockBackends();
    const standardBackends = backends.map(item => ({
      id: item.id,
      name: item.name,
      kind: 'standard' as const,
      config: item.config as Extract<IStageBackend['config'], { hosts: unknown }>,
    }));

    const { screen } = await renderWithApp(StageCheckDetail, {
      props: {
        stageName: 'prod',
        stageAddress: 'https://bkapi.paas3-dev.bktencent.com/api/zkd-test-type-api/prod/',
        backends: standardBackends,
        aiBackends: [],
        selectedBackendName: 'default',
        getLoadBalanceText: (value: string) => (value === 'roundrobin' ? '轮询（Round-Robin）' : '--'),
      },
    });

    const panels = Array.from(screen.container.querySelectorAll<HTMLElement>('.check-panel'));
    expect(panels).toHaveLength(3);

    // 1. 基础信息面板：默认展开、非高亮、单表格不分组，支持复制访问地址
    const basePanel = panels[0];
    expect(basePanel.classList.contains('is-expanded')).toBe(true);
    expect(basePanel.classList.contains('is-highlighted')).toBe(false);
    expect(basePanel.querySelector('.check-panel-title')?.textContent?.trim()).toBe('基础信息');
    expect(basePanel.querySelector('.check-panel-body')?.classList.contains('is-grouped')).toBe(false);
    expect(basePanel.querySelectorAll('.check-kv-table')).toHaveLength(1);
    expect(basePanel.textContent).toContain('环境名称');
    expect(basePanel.textContent).toContain('prod');
    expect(basePanel.textContent).toContain('访问地址');

    basePanel.querySelector<HTMLElement>('.copy-icon')?.click();
    expect(copyMock).toHaveBeenCalledWith('https://bkapi.paas3-dev.bktencent.com/api/zkd-test-type-api/prod/');

    // 2. 当前选中的无健康检查后端服务：高亮边框与背景、展示蓝色实心“当前服务”标签、表格不分组
    const defaultPanel = panels[1];
    expect(defaultPanel.classList.contains('is-highlighted')).toBe(true);
    expect(defaultPanel.querySelector('.check-panel-title')?.textContent?.trim()).toBe('后端服务：default');
    const currentTag = defaultPanel.querySelector<HTMLElement>('.bk-tag');
    expect(currentTag?.textContent?.trim()).toBe('当前服务');
    expect(currentTag?.classList.contains('bk-tag-info')).toBe(true);
    expect(currentTag?.classList.contains('bk-tag-filled')).toBe(true);
    expect(defaultPanel.querySelector('.check-panel-body')?.classList.contains('is-grouped')).toBe(false);
    expect(defaultPanel.querySelectorAll('.check-kv-table')).toHaveLength(1);

    // 验证关键视觉色值：高亮标题底色 #cddffe 与表体底色 #f0f5ff
    const defaultHeader = defaultPanel.querySelector<HTMLElement>('.check-panel-header')!;
    const defaultKeyCell = defaultPanel.querySelector<HTMLElement>('.check-kv-key')!;
    expect(getComputedStyle(defaultHeader).backgroundColor).toBe('rgb(205, 223, 254)');
    expect(getComputedStyle(defaultKeyCell).backgroundColor).toBe('rgb(240, 245, 255)');
    expect(defaultKeyCell.getBoundingClientRect().width).toBeCloseTo(200, 0);

    // 3. 设置健康检查的后端服务：表格分组展示（基础配置 + 主动检查 + 被动检查）
    const groupedPanel = panels[2];
    expect(groupedPanel.classList.contains('is-highlighted')).toBe(false);
    expect(groupedPanel.querySelector('.check-panel-title')?.textContent?.trim()).toBe('后端服务：aaaaaa');
    expect(groupedPanel.querySelector('.bk-tag')).toBeNull();
    const groupedBody = groupedPanel.querySelector<HTMLElement>('.check-panel-body')!;
    expect(groupedBody.classList.contains('is-grouped')).toBe(true);
    expect(getComputedStyle(groupedBody).padding).toBe('16px');

    const groupedTables = Array.from(groupedPanel.querySelectorAll<HTMLElement>('.check-kv-table'));
    expect(groupedTables).toHaveLength(3);
    groupedTables.forEach((table) => {
      expect(table.classList.contains('is-bordered')).toBe(true);
    });
    expect(groupedTables[1].querySelector('.check-kv-group-header')?.textContent?.trim()).toBe('健康检查 - 主动检查');
    expect(groupedTables[2].querySelector('.check-kv-group-header')?.textContent?.trim()).toBe('健康检查 - 被动检查');
    expect(groupedTables[1].textContent).toContain('[ 200, 302 ]');
    expect(groupedTables[1].textContent).toContain('[ 429, 404, 500, 501, 502, 503, 504, 505 ]');
    expect(groupedTables[2].textContent).toContain('[ 429, 500, 503 ]');

    // 4. 点击标题可折叠与重新展开面板
    defaultHeader.click();
    await vi.waitFor(() => {
      expect(defaultPanel.classList.contains('is-expanded')).toBe(false);
      expect(defaultPanel.querySelector('.check-panel-arrow')?.classList.contains('is-collapsed')).toBe(true);
    });

    defaultHeader.click();
    await vi.waitFor(() => {
      expect(defaultPanel.classList.contains('is-expanded')).toBe(true);
      expect(defaultPanel.querySelector('.check-panel-arrow')?.classList.contains('is-collapsed')).toBe(false);
    });
  });

  it('同时命中当前服务高亮与健康检查分组时，正确应用高亮边框、标签及分组子表样式', async () => {
    const backends = createMockBackends();
    const standardBackends = backends.map(item => ({
      id: item.id,
      name: item.name,
      kind: 'standard' as const,
      config: item.config as Extract<IStageBackend['config'], { hosts: unknown }>,
    }));

    const { screen } = await renderWithApp(StageCheckDetail, {
      props: {
        stageName: 'prod',
        stageAddress: 'https://bkapi.paas3-dev.bktencent.com/api/zkd-test-type-api/prod/',
        backends: standardBackends,
        aiBackends: [],
        selectedBackendName: 'aaaaaa',
        getLoadBalanceText: (value: string) => (value === 'roundrobin' ? '轮询（Round-Robin）' : '--'),
      },
    });

    const panels = Array.from(screen.container.querySelectorAll<HTMLElement>('.check-panel'));
    const defaultPanel = panels[1];
    const groupedPanel = panels[2];

    expect(defaultPanel.classList.contains('is-highlighted')).toBe(false);
    expect(defaultPanel.querySelector('.bk-tag')).toBeNull();

    expect(groupedPanel.classList.contains('is-highlighted')).toBe(true);
    expect(groupedPanel.querySelector('.check-panel-title')?.textContent?.trim()).toBe('后端服务：aaaaaa');
    const currentTag = groupedPanel.querySelector<HTMLElement>('.bk-tag');
    expect(currentTag?.textContent?.trim()).toBe('当前服务');
    expect(currentTag?.classList.contains('bk-tag-info')).toBe(true);
    expect(currentTag?.classList.contains('bk-tag-filled')).toBe(true);

    const groupedHeader = groupedPanel.querySelector<HTMLElement>('.check-panel-header')!;
    const groupedBody = groupedPanel.querySelector<HTMLElement>('.check-panel-body')!;
    expect(groupedBody.classList.contains('is-grouped')).toBe(true);
    expect(getComputedStyle(groupedHeader).backgroundColor).toBe('rgb(205, 223, 254)');
    expect(getComputedStyle(groupedBody).backgroundColor).toBe('rgb(240, 245, 255)');

    const groupedTables = Array.from(groupedPanel.querySelectorAll<HTMLElement>('.check-kv-table.is-bordered'));
    expect(groupedTables).toHaveLength(3);
    expect(getComputedStyle(groupedTables[1]).borderTopColor).toBe('rgb(163, 197, 253)');

    const activeGroupHeader = groupedTables[1].querySelector<HTMLElement>('.check-kv-group-header')!;
    const activeSubgroupHeader = groupedTables[1].querySelector<HTMLElement>('.check-kv-subgroup-header')!;
    const activeKeyCell = groupedTables[1].querySelector<HTMLElement>('.check-kv-key')!;
    expect(activeGroupHeader.textContent?.trim()).toBe('健康检查 - 主动检查');
    expect(getComputedStyle(activeGroupHeader).backgroundColor).toBe('rgb(225, 236, 255)');
    expect(getComputedStyle(activeSubgroupHeader).backgroundColor).toBe('rgb(240, 245, 255)');
    expect(getComputedStyle(activeKeyCell).backgroundColor).toBe('rgb(240, 245, 255)');
  });

  it('通过 CreateStage 进入查看环境模式时正确展示新布局且不渲染编辑态底部按钮', async () => {
    getStageDetailMock.mockResolvedValue({
      id: 99,
      name: 'prod',
      description: '生产环境',
    });
    getStageBackendsMock.mockResolvedValue(createMockBackends());

    const sliderRef = shallowRef<InstanceType<typeof CreateStage> | null>(null);
    const Host = defineComponent({
      name: 'CreateStageCheckHost',

      setup() {
        return () => h(CreateStage, {
          ref: sliderRef,
          stageId: 99,
        });
      },
    });

    await renderWithApp(Host);

    const envStore = useEnv();
    envStore.env = {
      ...envStore.env,
      BK_API_RESOURCE_URL_TMPL: 'https://bkapi.paas3-dev.bktencent.com/api/{api_name}/{stage_name}/{resource_path}',
    };
    const gatewayStore = useGateway();
    gatewayStore.currentGateway = {
      ...gatewayStore.currentGateway,
      name: 'zkd-test-type-api',
    };

    await sliderRef.value?.handleShowSideslider('check', { backendName: 'default' });

    await vi.waitFor(() => {
      const header = document.body.querySelector('.custom-side-header');
      expect(header?.textContent).toContain('查看环境');
      expect(header?.textContent).toContain('prod');

      const highlightedPanel = document.body.querySelector('.check-panel.is-highlighted');
      expect(highlightedPanel?.textContent).toContain('后端服务：default');
      expect(highlightedPanel?.textContent).toContain('当前服务');
    });

    // 只读查看态不得渲染编辑/新建态底部操作区
    expect(document.body.querySelector('.footer-btn-wrapper')).toBeNull();
    expect(document.body.querySelector('.fixed-footer-btn-wrapper')).toBeNull();
  });
});
