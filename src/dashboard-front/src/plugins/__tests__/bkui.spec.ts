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

import { createApp, defineComponent } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import bkui from '../bkui';

const EmptyApp = defineComponent({ render: () => null });

describe('src/plugins/bkui 按需注册插件', () => {
  it('注册全局高频基础组件、复合子组件及 v-bkloading 指令，且不产生重复注册告警', () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const app = createApp(EmptyApp);

    app.use(bkui);

    const registeredComponents = app._context.components;
    const registeredDirectives = app._context.directives;

    // 校验高频基础组件及其复合子组件均已挂载
    const expectedComponents = [
      'BkAlert',
      'BkBadge',
      'BkButton',
      'BkButtonGroup',
      'BkCheckbox',
      'BkCheckboxGroup',
      'BkCollapse',
      'BkCollapsePanel',
      'BkConfigProvider',
      'BkDialog',
      'BkDivider',
      'BkDropdown',
      'BkDropdownMenu',
      'BkDropdownItem',
      'BkException',
      'BkForm',
      'BkFormItem',
      'BkInput',
      'BkLink',
      'BkLoading',
      'BkMenu',
      'BkMenuGroup',
      'BkMenuItem',
      'BkSubmenu',
      'BkNavigation',
      'BkOverflowTitle',
      'BkPopConfirm',
      'BkPopover',
      'BkRadio',
      'BkRadioButton',
      'BkRadioGroup',
      'BkResizeLayout',
      'BkSelect',
      'BkOption',
      'BkOptionGroup',
      'BkSideslider',
      'BkSwitcher',
      'BkTab',
      'BkTabPanel',
      'BkTag',
    ];
    for (const name of expectedComponents) {
      expect(registeredComponents[name], `缺少全局组件 ${name}`).toBeDefined();
    }

    // Loading 插件附带注册 v-bkloading 指令
    expect(registeredDirectives.Bkloading ?? registeredDirectives.bkloading).toBeDefined();
    expect(warnSpy).not.toHaveBeenCalled();
  });

  it('未使用的组件与局部按需导入的重型组件不会进入全局注册表', () => {
    const app = createApp(EmptyApp);
    app.use(bkui);

    const registeredComponents = app._context.components;
    const excludedComponents = [
      // 未使用组件
      'BkTree',
      'BkColorPicker',
      'BkCascader',
      'BkImage',
      'BkSlider',
      'BkRate',
      'BkSwiper',
      'BkBreadcrumb',
      'BkCard',
      'BkNotify',
      // 已转为局部按需导入的重型/低频组件
      'BkTable',
      'BkTableColumn',
      'BkDatePicker',
      'BkCodeDiff',
      'BkTagInput',
      'BkSearchSelect',
      'BkUpload',
      'BkTimeline',
      'BkTransfer',
      'BkSteps',
      'BkContainer',
      'BkRow',
      'BkCol',
      'BkAffix',
    ];
    for (const name of excludedComponents) {
      expect(registeredComponents[name], `不应全局注册 ${name}`).toBeUndefined();
    }
  });
});
