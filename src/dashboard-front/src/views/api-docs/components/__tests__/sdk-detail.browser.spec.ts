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

import { defineComponent, h, nextTick } from 'vue';
import { describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import SDKDetail from '../SDKDetail.vue';

describe('ApiDocs / SDKDetail 浏览器组件测试', () => {
  it('挂载 SDKDetail 时不产生未解析指令告警，且长名称/描述/版本经 BkOverflowTitle 正确截断', async () => {
    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => undefined);

    const Host = defineComponent({
      setup() {
        return () => h('div', { style: { width: '320px' } }, [
          h(SDKDetail, {
            sdk: {
              name: 'bkapi-very-long-gateway-sdk-package-name-for-overflow-check',
              sdk_description: '这是一段很长的蓝鲸网关 SDK 描述文案，用于在窄容器下验证单行截断与溢出提示',
              version: '1.2.3-beta.20261228.very.long.build.metadata.suffix',
              url: 'https://example.com/sdk.tar.gz',
              install_command: 'pip install bkapi-demo',
            },
          }),
        ]);
      },
    });

    const { screen } = await renderWithApp(Host);
    await nextTick();

    const vueWarnings = warnSpy.mock.calls
      .map(args => args.map(String).join(' '))
      .filter(msg => msg.includes('[Vue warn]'));
    expect(vueWarnings).toEqual([]);

    const overflowTexts = [...screen.container.querySelectorAll<HTMLElement>('.text-ov')];
    expect(overflowTexts).toHaveLength(3);
    overflowTexts.forEach((el) => {
      expect(el.offsetWidth).toBeLessThan(el.scrollWidth);
    });
  });
});
