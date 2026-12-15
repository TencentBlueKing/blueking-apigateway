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

import { type Component, type Plugin } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import '@/styles/tokens.scss';
import { BkXssFilterDirective } from '@blueking/xss-filter';
import { render } from 'vitest-browser-vue';
import AgCopyButton from '@/components/base/ag-copy-button/Index.vue';
import AgIcon from '@/components/base/ag-icon/Index.vue';
import AgIconButton from '@/components/base/ag-icon-button/Index.vue';
import directive from '@/directives';
import i18n from '@/locales';
import bkuiPlugin from '@/plugins/bkui';

export interface IRenderWithAppOptions extends Record<string, unknown> {
  global?: {
    plugins?: Plugin[]
    components?: Record<string, Component>
    [key: string]: unknown
  }
}

/**
 * 在真实 Chromium 环境中挂载业务/基础组件，
 * 装配 Pinia、与生产一致的按需 bkuiPlugin（不含全量 dist/style.css）、i18n、XSS 过滤与全局基础组件。
 */
export async function renderWithApp<T extends Component>(
  component: T,
  options: IRenderWithAppOptions = {},
) {
  const pinia = createPinia();
  setActivePinia(pinia);

  const extraPlugins = options.global?.plugins ?? [];
  const extraComponents = options.global?.components ?? {};
  // 部分既有测试会通过 options.global.components 显式传入 BkAlert/BkLoading 或测试替身；
  // 先安装与生产一致的 bkuiPlugin，再直接覆写 _context.components 以避免重复注册告警并保留测试替身优先级
  const bkuiWithOverridesPlugin: Plugin = {
    install(app) {
      app.use(bkuiPlugin);
      Object.assign(app._context.components, {
        AgIcon,
        AgIconButton,
        AgCopyButton,
        ...extraComponents,
      });
    },
  };

  const screen = await render(component as Parameters<typeof render>[0], {
    ...options,
    global: {
      ...options.global,
      plugins: [
        pinia,
        bkuiWithOverridesPlugin,
        i18n,
        BkXssFilterDirective,
        directive,
        ...extraPlugins,
      ],
      components: {},
    },
  });

  return {
    pinia,
    screen,
  };
}
