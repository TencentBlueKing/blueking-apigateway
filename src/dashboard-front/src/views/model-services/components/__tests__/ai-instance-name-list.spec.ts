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
import { Tag } from 'bkui-vue';
import { describe, expect, it } from 'vitest';
import i18n from '@/locales';
import type { IAIBackendInstanceOutput } from '@/services/types/gateway/backend.ts';
import type { IStageAIBackendConfigOutput } from '@/views/model-services/utils/ai-backend-config.ts';
import AIInstanceNameList from '../AIInstanceNameList.vue';

const createInstance = (
  name: string,
  priority?: number,
): IAIBackendInstanceOutput => ({
  name,
  priority,
  provider: 'openai',
  endpoint: 'https://api.openai.com/v1/chat/completions',
  model_endpoint: null,
  api_key: 'sk****89',
  auth_header: null,
  model: 'gpt-4o',
  model_options: {},
} as IAIBackendInstanceOutput);

const mountList = (config?: IStageAIBackendConfigOutput | null) => mount(AIInstanceNameList, {
  props: { config },
  global: {
    plugins: [i18n],
    components: {
      BkTag: Tag,
    },
  },
});

describe('model-services/components/AIInstanceNameList', () => {
  it('按接口顺序展示主备实例名称、title 与角色标签', () => {
    const wrapper = mountList({
      timeout: 300,
      instances: [
        createInstance('backup-a', 0),
        createInstance('primary-a', 10),
        createInstance('primary-default', undefined),
      ],
    });

    const rows = wrapper.findAll('.instance-row');
    expect(rows).toHaveLength(3);

    const tags = wrapper.findAllComponents(Tag);
    expect(tags.map(tag => ({
      text: tag.text(),
      theme: tag.props('theme'),
    }))).toEqual([
      {
        text: '备',
        theme: 'warning',
      },
      {
        text: '主',
        theme: 'info',
      },
      {
        text: '主',
        theme: 'info',
      },
    ]);

    const names = wrapper.findAll('.instance-name');
    expect(names.map(node => ({
      text: node.text(),
      title: node.attributes('title'),
    }))).toEqual([
      {
        text: 'backup-a',
        title: 'backup-a',
      },
      {
        text: 'primary-a',
        title: 'primary-a',
      },
      {
        text: 'primary-default',
        title: 'primary-default',
      },
    ]);
  });

  it('实例缺失或为空数组时展示空态占位符 --', async () => {
    const emptyWrapper = mountList({
      timeout: 300,
      instances: [],
    });
    expect(emptyWrapper.findAll('.instance-row')).toHaveLength(0);
    expect(emptyWrapper.text()).toBe('--');

    const nullWrapper = mountList(null);
    expect(nullWrapper.findAll('.instance-row')).toHaveLength(0);
    expect(nullWrapper.text()).toBe('--');

    // 传入有效配置后响应式更新为实例列表
    await nullWrapper.setProps({
      config: {
        timeout: 300,
        instances: [createInstance('solo', 10)],
      },
    });
    expect(nullWrapper.findAll('.instance-row')).toHaveLength(1);
    expect(nullWrapper.find('.instance-name').text()).toBe('solo');
  });
});
