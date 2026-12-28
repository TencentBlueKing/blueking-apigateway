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

export interface ISplitBounds {
  min: number
  max: number
}

export interface ISplitLayoutOptions {
  availableWidth: number
  initialLeftWidth: number
  minLeftWidth: number
  minRightWidth: number
}

/**
 * 计算当前可用宽度下左栏允许的 [min, max] 像素边界。
 * 当容器过窄导致左右最小宽度之和超出可用宽度时，优先保证左栏不小于 minLeftWidth（且不超过容器本身），
 * 右栏占剩余空间并通过内部横向滚动展示内容。
 */
export const getSplitLeftBounds = (
  availableWidth: number,
  minLeftWidth: number,
  minRightWidth: number,
): ISplitBounds => {
  if (!Number.isFinite(availableWidth) || availableWidth <= 0) {
    return {
      min: minLeftWidth,
      max: minLeftWidth,
    };
  }
  const min = Math.min(minLeftWidth, availableWidth);
  const max = Math.max(min, availableWidth - minRightWidth);
  return {
    min,
    max,
  };
};

/**
 * 将左栏宽度裁剪到当前合法的 [min, max] 区间内。
 */
export const clampLeftWidth = (
  width: number,
  availableWidth: number,
  minLeftWidth: number,
  minRightWidth: number,
): number => {
  const { min, max } = getSplitLeftBounds(availableWidth, minLeftWidth, minRightWidth);
  return Math.min(max, Math.max(min, Math.round(width)));
};

/**
 * 根据可用宽度与保存的分栏比例计算当前应应用的左栏宽度：
 * - 尚未初始化比例（leftRatio === null）时按 initialLeftWidth 裁剪；
 * - 窗口或容器尺寸变化时按 leftRatio 保持相对位置，同时严格遵守左右最小宽度约束。
 */
export const resolveLeftWidth = (
  options: ISplitLayoutOptions,
  leftRatio: number | null,
): number => {
  const {
    availableWidth,
    initialLeftWidth,
    minLeftWidth,
    minRightWidth,
  } = options;
  if (!Number.isFinite(availableWidth) || availableWidth <= 0) {
    return Math.max(minLeftWidth, initialLeftWidth);
  }
  const targetWidth = leftRatio === null ? initialLeftWidth : availableWidth * leftRatio;
  return clampLeftWidth(targetWidth, availableWidth, minLeftWidth, minRightWidth);
};

/**
 * 根据左栏像素宽度与当前可用宽度计算相对比例（0 ~ 1）。
 */
export const computeLeftRatio = (leftWidth: number, availableWidth: number): number | null => {
  if (!Number.isFinite(availableWidth) || availableWidth <= 0) {
    return null;
  }
  return Math.min(1, Math.max(0, leftWidth / availableWidth));
};
