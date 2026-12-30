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

export type OverflowTipsPlacement =
  | 'auto'
  | 'auto-start'
  | 'auto-end'
  | 'top'
  | 'top-start'
  | 'top-end'
  | 'bottom'
  | 'bottom-start'
  | 'bottom-end'
  | 'left'
  | 'left-start'
  | 'left-end'
  | 'right'
  | 'right-start'
  | 'right-end';

export type OverflowTipsTheme = 'dark' | 'light';

export type OverflowTipsContent = string | number | (() => string | number | null | undefined) | null;

export const DEFAULT_OVERFLOW_TIPS_DELAY = 200;
export const DEFAULT_OVERFLOW_TIPS_HIDE_DELAY = 120;
export const DEFAULT_OVERFLOW_TIPS_MAX_WIDTH = 400;

export interface IOverflowTipsOptions {
  /** 自定义气泡文本；缺省时读取目标元素纯文本内容 */
  content?: OverflowTipsContent
  /** 气泡定位方向，默认 top-start */
  placement?: OverflowTipsPlacement
  /** 气泡主题，默认 dark */
  theme?: OverflowTipsTheme
  /** 是否禁用提示 */
  disabled?: boolean
  /** 气泡附加样式类（如 break-all） */
  extCls?: string
  /** 气泡最大宽度（像素数或 CSS 长度），默认 400 */
  maxWidth?: string | number
  /** 显示延迟（毫秒），默认 200 */
  delay?: number
  /** 隐藏延迟（毫秒），便于鼠标移入气泡复制文本，默认 120 */
  hideDelay?: number
  /** 是否为多行截断场景（如 line-clamp-*）；开启时不自动注入单行截断样式 */
  multiline?: boolean
  /** 溢出判定与定位的子元素选择器（如内部被子组件截断时指定） */
  targetSelector?: string
  /** 气泡挂载边界，默认 document.body */
  boundary?: string | HTMLElement
}

export type OverflowTipsBindingValue =
  | string
  | number
  | boolean
  | IOverflowTipsOptions
  | null
  | undefined;

export interface IResolvedOverflowTipsConfig {
  content?: OverflowTipsContent
  placement: OverflowTipsPlacement
  theme: OverflowTipsTheme
  disabled: boolean
  extCls: string
  maxWidth: string | number
  delay: number
  hideDelay: number
  multiline: boolean
  targetSelector: string
  boundary?: string | HTMLElement
}
