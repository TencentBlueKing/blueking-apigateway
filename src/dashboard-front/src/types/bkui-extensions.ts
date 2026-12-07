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

import type { Input, Popover } from 'bkui-vue';

/** bkui-vue Input 组件实例扩展（补齐运行时暴露但声明缺失的 focus 方法） */
export type IBkInputInstance = InstanceType<typeof Input> & {
  focus?: () => void
};

/** bkui-vue Popover 组件实例扩展（补齐运行时暴露但声明缺失的 hide 方法） */
export type IBkPopoverInstance = InstanceType<typeof Popover> & {
  hide?: () => void
};

/** bkui-vue Popover 透传属性类型 */
export type IBkPopoverProps = Partial<InstanceType<typeof Popover>['$props']>;

/** v-bk-tooltips 指令配置对象 */
export interface IBkTooltipConfig {
  content?: string | HTMLElement
  placement?: string
  disabled?: boolean
  allowHtml?: boolean
  theme?: string
  maxWidth?: number | string
  extCls?: string
  width?: number | string
  delay?: number
  [key: string]: unknown
}

/** v-bk-tooltips 指令可接受的值类型 */
export type BkTooltipOptions = string | number | boolean | IBkTooltipConfig | null | undefined;

/**
 * bkui-vue PopConfirm 的 PopConfirmProps.trigger 仅声明了 'click' | 'hover'，
 * 但底层 PopoverProps.trigger 运行时支持 'manual'；在此集中收口类型桥接。
 */
export const BK_POP_CONFIRM_MANUAL_TRIGGER = 'manual' as unknown as 'click';
