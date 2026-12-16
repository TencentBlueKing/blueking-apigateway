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

import type { App, Component, Plugin } from 'vue';
import {
  Alert,
  Badge,
  Button,
  Checkbox,
  Collapse,
  ConfigProvider,
  Dialog,
  Divider,
  Dropdown,
  Exception,
  Form,
  Input,
  Link,
  Loading,
  Menu,
  Navigation,
  OverflowTitle,
  PopConfirm,
  Popover,
  Radio,
  ResizeLayout,
  Select,
  Sideslider,
  Switcher,
  Tab,
  Tag,
} from 'bkui-vue';

type IBkuiInstallable = Component & {
  install?: (app: App, options?: { prefix?: string }) => void
};

/**
 * 全局按需注册的 bkui-vue 高频基础与布局组件：
 * - 未使用的组件（Tree、ColorPicker、Cascader、Image、Slider 等）完全不进入产物；
 * - 低频重型组件（Table、DatePicker、CodeDiff、TagInput、SearchSelect、Upload、Timeline、Transfer、Steps、Container、Affix）
 *   改为在具体使用页面局部导入，避免拖累首屏体积；
 * - 每个 bkui-vue 组件入口自带 reset.css 与组件样式，无需再全量引入 bkui-vue/dist/style.css。
 */
const GLOBAL_BKUI_COMPONENTS: Record<string, IBkuiInstallable> = {
  Alert,
  Badge,
  Button,
  Checkbox,
  Collapse,
  ConfigProvider,
  Dialog,
  Divider,
  Dropdown,
  Exception,
  Form,
  Input,
  Link,
  Loading,
  Menu,
  Navigation,
  OverflowTitle,
  PopConfirm,
  Popover,
  Radio,
  ResizeLayout,
  Select,
  Sideslider,
  Switcher,
  Tab,
  Tag,
};

const bkuiPlugin: Plugin = {
  install(app: App) {
    const prefix = app.config.globalProperties.bkUIPrefix || 'Bk';
    Object.entries(GLOBAL_BKUI_COMPONENTS).forEach(([key, component]) => {
      if (typeof component.install === 'function') {
        app.use(component as Plugin, { prefix });
      }
      else {
        app.component(`${prefix}${key}`, component);
      }
    });
  },
};

export default bkuiPlugin;
