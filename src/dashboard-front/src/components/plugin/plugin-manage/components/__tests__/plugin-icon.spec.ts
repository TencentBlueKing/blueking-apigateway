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

import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import AgIcon from '@/components/base/ag-icon/Index.vue';
import PluginIcon from '../PluginIcon.vue';

describe('components/plugin/plugin-manage/components/PluginIcon', () => {
  it('默认以 48px 尺寸渲染已登记插件的 SVG 图标', () => {
    const wrapper = mount(PluginIcon, {
      props: {
        code: 'bk-cors',
      },
      global: {
        components: {
          AgIcon,
        },
      },
    });

    const container = wrapper.find('.plugin-icon');
    expect(container.attributes('style')).toContain('width: 48px');
    expect(container.attributes('style')).toContain('height: 48px');

    const svg = wrapper.find('svg');
    expect(svg.exists()).toBe(true);
    expect(svg.attributes('style')).toContain('width: 48px');
    expect(svg.attributes('style')).toContain('height: 48px');
    expect(wrapper.find('use').attributes('xlink:href')).toBe('#icon-ag-plugin-bk-cors');
  });

  it('支持通过 size 属性自定义图标尺寸（如列表标题 20px）', () => {
    const wrapper = mount(PluginIcon, {
      props: {
        code: 'bk-request-body-limit',
        size: 20,
      },
      global: {
        components: {
          AgIcon,
        },
      },
    });

    const container = wrapper.find('.plugin-icon');
    expect(container.attributes('style')).toContain('width: 20px');
    expect(container.attributes('style')).toContain('height: 20px');

    const svg = wrapper.find('svg');
    expect(svg.exists()).toBe(true);
    expect(svg.attributes('style')).toContain('width: 20px');
    expect(svg.attributes('style')).toContain('height: 20px');
    expect(wrapper.find('use').attributes('xlink:href')).toBe('#icon-ag-plugin-bk-request-body-limit');
  });

  it('未配置专属图标时按比例渲染首字母占位，非法尺寸回退默认 48px', () => {
    const smallFallback = mount(PluginIcon, {
      props: {
        code: 'bk-custom-plugin',
        size: 20,
      },
      global: {
        components: {
          AgIcon,
        },
      },
    });

    const smallInitial = smallFallback.find('.plugin-initial');
    expect(smallInitial.exists()).toBe(true);
    expect(smallInitial.text()).toBe('C');
    expect(smallInitial.attributes('style')).toContain('font-size: 12px');

    const invalidSizeFallback = mount(PluginIcon, {
      props: {
        code: 'bk-custom-plugin',
        size: 0,
      },
      global: {
        components: {
          AgIcon,
        },
      },
    });

    expect(invalidSizeFallback.find('.plugin-icon').attributes('style')).toContain('width: 48px');
    expect(invalidSizeFallback.find('.plugin-initial').attributes('style')).toContain('font-size: 24px');
  });
});
