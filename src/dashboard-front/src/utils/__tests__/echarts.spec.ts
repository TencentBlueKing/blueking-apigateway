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

import { describe, expect, it, vi } from 'vitest';

const { initMock, registeredGroups } = vi.hoisted(() => {
  const groups: unknown[][] = [];
  return {
    initMock: vi.fn(() => ({ dispose: vi.fn() })),
    registeredGroups: groups,
  };
});

vi.mock('echarts/core', () => ({
  init: initMock,
  use: (items: unknown[]) => {
    registeredGroups.push(items);
  },
}));
vi.mock('echarts/charts', () => ({
  BarChart: 'BarChart',
  LineChart: 'LineChart',
}));
vi.mock('echarts/components', () => ({
  DataZoomComponent: 'DataZoomComponent',
  GridComponent: 'GridComponent',
  LegendComponent: 'LegendComponent',
  MarkAreaComponent: 'MarkAreaComponent',
  MarkPointComponent: 'MarkPointComponent',
  TitleComponent: 'TitleComponent',
  ToolboxComponent: 'ToolboxComponent',
  TooltipComponent: 'TooltipComponent',
}));
vi.mock('echarts/renderers', () => ({ CanvasRenderer: 'CanvasRenderer' }));
vi.mock('echarts/theme/v5', () => ({}));

import { createChart } from '@/utils/echarts';

describe('utils/echarts', () => {
  it('按需注册项目图表与组件，且 createChart 始终使用 v5 主题初始化', () => {
    expect(registeredGroups).toHaveLength(1);
    expect(registeredGroups[0]).toEqual([
      'LineChart',
      'BarChart',
      'GridComponent',
      'TooltipComponent',
      'LegendComponent',
      'DataZoomComponent',
      'MarkPointComponent',
      'MarkAreaComponent',
      'ToolboxComponent',
      'TitleComponent',
      'CanvasRenderer',
    ]);

    const el = document.createElement('div');
    const opts = { renderer: 'canvas' as const };
    createChart(el, opts);

    expect(initMock).toHaveBeenCalledWith(el, 'v5', opts);
  });
});
