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

import { describe, expect, it } from 'vitest';
import {
  clampLeftWidth,
  computeLeftRatio,
  getSplitLeftBounds,
  resolveLeftWidth,
} from '../split-layout';

describe('views/resource-management/settings/split-layout', () => {
  it('按左右最小宽度约束计算合法边界，并在过窄容器下优先守护左栏最小宽度', () => {
    expect(getSplitLeftBounds(1200, 420, 360)).toEqual({
      min: 420,
      max: 840,
    });
    expect(getSplitLeftBounds(600, 420, 360)).toEqual({
      min: 420,
      max: 420,
    });
    expect(getSplitLeftBounds(300, 420, 360)).toEqual({
      min: 300,
      max: 300,
    });
    expect(getSplitLeftBounds(0, 420, 360)).toEqual({
      min: 420,
      max: 420,
    });
  });

  it('拖拽宽度裁剪严格限制在 [420, availableWidth - 360] 区间内', () => {
    expect(clampLeftWidth(220, 1200, 420, 360)).toBe(420);
    expect(clampLeftWidth(550.6, 1200, 420, 360)).toBe(551);
    expect(clampLeftWidth(980, 1200, 420, 360)).toBe(840);
  });

  it('首次展开取初始 420px，窗口缩放保持比例并同时遵守左 420px / 右 360px 约束', () => {
    // 首次展开（未记录比例）
    expect(resolveLeftWidth({
      availableWidth: 1200,
      initialLeftWidth: 420,
      minLeftWidth: 420,
      minRightWidth: 360,
    }, null)).toBe(420);

    // 用户拖到 50% 后，窗口缩放到 1000px 保持 50%
    expect(resolveLeftWidth({
      availableWidth: 1000,
      initialLeftWidth: 420,
      minLeftWidth: 420,
      minRightWidth: 360,
    }, 0.5)).toBe(500);

    // 比例为 35%（420 / 1200）时缩小到 900px，受左栏最小 420px 保护
    expect(resolveLeftWidth({
      availableWidth: 900,
      initialLeftWidth: 420,
      minLeftWidth: 420,
      minRightWidth: 360,
    }, 420 / 1200)).toBe(420);

    // 窗口放大回 1200px，仍按未污染的 35% 比例恢复 420px
    expect(resolveLeftWidth({
      availableWidth: 1200,
      initialLeftWidth: 420,
      minLeftWidth: 420,
      minRightWidth: 360,
    }, 420 / 1200)).toBe(420);

    // 比例为 70% 时缩小到 1000px，受右栏最小 360px 保护（左栏上限 640px）
    expect(resolveLeftWidth({
      availableWidth: 1000,
      initialLeftWidth: 420,
      minLeftWidth: 420,
      minRightWidth: 360,
    }, 0.7)).toBe(640);

    // 容器小于 420 + 360 = 780px 时，优先保左栏 420px
    expect(resolveLeftWidth({
      availableWidth: 600,
      initialLeftWidth: 420,
      minLeftWidth: 420,
      minRightWidth: 360,
    }, 0.5)).toBe(420);
  });

  it('computeLeftRatio 正确处理边界与非法容器宽度', () => {
    expect(computeLeftRatio(420, 1200)).toBeCloseTo(0.35);
    expect(computeLeftRatio(-10, 1200)).toBe(0);
    expect(computeLeftRatio(1500, 1200)).toBe(1);
    expect(computeLeftRatio(420, 0)).toBeNull();
    expect(computeLeftRatio(420, Number.NaN)).toBeNull();
  });
});
