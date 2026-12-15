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

import { defineComponent, ref } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { render } from 'vitest-browser-vue';
import { Table as BkTable, InfoBox } from 'bkui-vue';
import directive from '@/directives';
import bkui from '../bkui';

describe('bkui-vue 按需注册与按需样式浏览器验证', () => {
  it('不引入 bkui-vue/dist/style.css 时，全局组件、局部组件、指令与函数式弹窗均自带完整样式', async () => {
    const Demo = defineComponent({
      components: {
        BkTable,
      },

      setup() {
        const activeNames = ref(['panel-1']);
        const defaultActiveNames = ref(['default-panel']);
        const rows = [{ name: 'gateway-demo' }];
        const columns = [{
          label: '名称',
          field: 'name',
        }];
        return {
          activeNames,
          defaultActiveNames,
          rows,
          columns,
        };
      },

      template: `
        <div>
          <BkButton theme="primary">提交</BkButton>
          <span
            class="tooltip-trigger"
            v-bk-tooltips="{ content: '提示文案', showOnInit: true }"
          >
            悬停触发
          </span>
          <BkCollapse v-model="defaultActiveNames" class="default-collapse">
            <BkCollapsePanel name="default-panel" title="默认图标标题">
              默认内容
            </BkCollapsePanel>
          </BkCollapse>
          <BkCollapse v-model="activeNames" class="custom-collapse" header-icon="right-shape">
            <BkCollapsePanel name="panel-1" title="折叠标题">
              折叠内容
            </BkCollapsePanel>
          </BkCollapse>
          <BkTable :data="rows" :columns="columns" />
        </div>
      `,
    });

    const screen = await render(Demo, {
      global: {
        plugins: [bkui, directive],
      },
    });

    let infoBoxInstance: ReturnType<typeof InfoBox> | null = null;
    try {
      const button = screen.container.querySelector('.bk-button-primary') as HTMLElement | null;
      expect(button).not.toBeNull();
      // 验证组件自带 .less 样式已生效（primary 按钮背景色非透明）
      expect(getComputedStyle(button!).backgroundColor).not.toBe('rgba(0, 0, 0, 0)');

      // 验证默认 angle-right 与显式 right-shape 折叠图标 SVG 均正常渲染
      expect(screen.container.querySelector('.default-collapse .bk-collapse-icon svg')).not.toBeNull();
      expect(screen.container.querySelector('.custom-collapse .bk-collapse-icon svg')).not.toBeNull();

      // 验证局部导入的 BkTable 正常渲染数据行
      expect(screen.container.querySelector('.bk-table')).not.toBeNull();
      expect(screen.container.textContent).toContain('gateway-demo');

      // 验证 v-bk-tooltips 深色弹层样式完整（含 tooltips.css 的深色边框 #333，不退化为浅灰边框）
      await vi.waitFor(() => {
        const popper = document.body.querySelector('.bk-popper.dark') as HTMLElement | null;
        expect(popper).not.toBeNull();
        const style = getComputedStyle(popper!);
        expect(style.backgroundColor).toBe('rgb(51, 51, 51)');
        expect(style.borderTopColor).toBe('rgb(51, 51, 51)');
      });

      // 验证函数式 InfoBox 样式已随组件入口自动加载
      infoBoxInstance = InfoBox({
        title: '确认操作',
        subTitle: '按需样式验证',
      });
      await vi.waitFor(() => {
        const infoTitle = document.body.querySelector('.bk-infobox-title') as HTMLElement | null;
        expect(infoTitle).not.toBeNull();
        expect(getComputedStyle(infoTitle!).fontSize).toBe('20px');
      });
    }
    finally {
      infoBoxInstance?.hide();
      await screen.unmount();
    }
  });
});
