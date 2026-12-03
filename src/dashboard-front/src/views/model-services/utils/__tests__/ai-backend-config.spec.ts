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

import { describe, expect, it } from 'vitest';
import type { IAIBackendInstanceOutput } from '@/services/types/gateway/backend.ts';
import {
  AI_BACKEND_INSTANCE_PRIORITY,
  type IStageAIBackendConfigOutput,
  buildAIBackendConfig,
  createEditAIBackendConfigFormData,
  getAIBackendInstanceDisplayList,
  isAIBackendConfigChash,
} from '@/views/model-services/utils/ai-backend-config.ts';

type IPartialPriorityInstance = Omit<IAIBackendInstanceOutput, 'priority'> & {
  priority?: number
};

const createInstanceOutput = (
  overrides: Partial<IPartialPriorityInstance> = {},
): IAIBackendInstanceOutput => ({
  name: 'gpt-4o',
  priority: AI_BACKEND_INSTANCE_PRIORITY.primary,
  provider: 'openai',
  endpoint: 'https://api.openai.com/v1/chat/completions',
  model_endpoint: 'https://api.openai.com/v1/models',
  api_key: 'sk****89',
  auth_header: null,
  model: 'gpt-4o',
  model_options: { temperature: 0.7 },
  ...overrides,
} as IAIBackendInstanceOutput);

const createConfigOutput = (
  overrides: Partial<IStageAIBackendConfigOutput> = {},
): IStageAIBackendConfigOutput => ({
  timeout: 120,
  instances: [createInstanceOutput()],
  balancer: null,
  fallback_strategy: null,
  ...overrides,
});

describe('model-services/utils/ai-backend-config', () => {
  describe('getAIBackendInstanceDisplayList', () => {
    it('单主实例返回对应名称、主角色和稳定列表键', () => {
      const config = createConfigOutput({
        instances: [createInstanceOutput({
          name: 'primary-a',
          priority: 10,
        })],
      });

      expect(getAIBackendInstanceDisplayList(config)).toEqual([
        {
          key: 'primary-a-0',
          name: 'primary-a',
          role: 'primary',
        },
      ]);
    });

    it('主备混合时保留接口返回顺序与原样名称，并正确区分主备角色', () => {
      const config = createConfigOutput({
        instances: [
          createInstanceOutput({
            name: 'backup-first',
            priority: 0,
          }),
          createInstanceOutput({
            name: ' primary-keep-space ',
            priority: 10,
          }),
        ],
      });

      expect(getAIBackendInstanceDisplayList(config)).toEqual([
        {
          key: 'backup-first-0',
          name: 'backup-first',
          role: 'backup',
        },
        {
          key: ' primary-keep-space -1',
          name: ' primary-keep-space ',
          role: 'primary',
        },
      ]);
    });

    it('最高优先级并列时均判定为主实例', () => {
      const bothHigh = createConfigOutput({
        instances: [
          createInstanceOutput({
            name: 'p1',
            priority: 10,
          }),
          createInstanceOutput({
            name: 'p2',
            priority: 10,
          }),
          createInstanceOutput({
            name: 'b1',
            priority: 0,
          }),
        ],
      });
      expect(getAIBackendInstanceDisplayList(bothHigh)).toEqual([
        {
          key: 'p1-0',
          name: 'p1',
          role: 'primary',
        },
        {
          key: 'p2-1',
          name: 'p2',
          role: 'primary',
        },
        {
          key: 'b1-2',
          name: 'b1',
          role: 'backup',
        },
      ]);

      const bothZero = createConfigOutput({
        instances: [
          createInstanceOutput({
            name: 'z1',
            priority: 0,
          }),
          createInstanceOutput({
            name: 'z2',
            priority: 0,
          }),
        ],
      });
      expect(getAIBackendInstanceDisplayList(bothZero).map(item => item.role)).toEqual(['primary', 'primary']);
    });

    it('优先级缺省时沿用主实例默认优先级', () => {
      const config = createConfigOutput({
        instances: [
          createInstanceOutput({
            name: 'default-priority',
            priority: undefined,
          }),
          createInstanceOutput({
            name: 'backup-node',
            priority: 0,
          }),
        ],
      });

      expect(getAIBackendInstanceDisplayList(config)).toEqual([
        {
          key: 'default-priority-0',
          name: 'default-priority',
          role: 'primary',
        },
        {
          key: 'backup-node-1',
          name: 'backup-node',
          role: 'backup',
        },
      ]);
    });

    it('实例缺失、为空数组或配置为空时返回空列表', () => {
      expect(getAIBackendInstanceDisplayList(createConfigOutput({ instances: [] }))).toEqual([]);
      expect(getAIBackendInstanceDisplayList({} as IStageAIBackendConfigOutput)).toEqual([]);
      expect(getAIBackendInstanceDisplayList(null)).toEqual([]);
      expect(getAIBackendInstanceDisplayList(undefined)).toEqual([]);
    });

    it('重复调用返回相同的确定性 key，且极端同名场景不碰撞', () => {
      const config = createConfigOutput({
        instances: [
          createInstanceOutput({ name: 'dup' }),
          createInstanceOutput({ name: 'dup' }),
        ],
      });

      const first = getAIBackendInstanceDisplayList(config);
      const second = getAIBackendInstanceDisplayList(config);
      expect(first).toEqual(second);
      expect(first[0].key).not.toBe(first[1].key);
    });
  });

  describe('isAIBackendConfigChash', () => {
    it('至少两个主实例且算法为 chash 时返回 true', () => {
      const twoPrimary = createConfigOutput({
        instances: [
          createInstanceOutput({
            name: 'p1',
            priority: 10,
          }),
          createInstanceOutput({
            name: 'p2',
            priority: 10,
          }),
        ],
        balancer: { algorithm: 'chash' },
      });
      expect(isAIBackendConfigChash(twoPrimary)).toBe(true);

      const twoPrimaryOneBackup = createConfigOutput({
        instances: [
          createInstanceOutput({
            name: 'p1',
            priority: 10,
          }),
          createInstanceOutput({
            name: 'b1',
            priority: 0,
          }),
          createInstanceOutput({
            name: 'p2',
            priority: undefined,
          }),
        ],
        balancer: { algorithm: 'chash' },
      });
      expect(isAIBackendConfigChash(twoPrimaryOneBackup)).toBe(true);
    });

    it('主实例不足两个或算法不是 chash 时返回 false', () => {
      const singlePrimary = createConfigOutput({
        instances: [createInstanceOutput({
          name: 'p1',
          priority: 10,
        })],
        balancer: { algorithm: 'chash' },
      });
      expect(isAIBackendConfigChash(singlePrimary)).toBe(false);

      const primaryAndBackup = createConfigOutput({
        instances: [
          createInstanceOutput({
            name: 'p1',
            priority: 10,
          }),
          createInstanceOutput({
            name: 'b1',
            priority: 0,
          }),
        ],
        balancer: { algorithm: 'chash' },
      });
      expect(isAIBackendConfigChash(primaryAndBackup)).toBe(false);

      const roundrobin = createConfigOutput({
        instances: [
          createInstanceOutput({
            name: 'p1',
            priority: 10,
          }),
          createInstanceOutput({
            name: 'p2',
            priority: 10,
          }),
        ],
        balancer: { algorithm: 'roundrobin' },
      });
      expect(isAIBackendConfigChash(roundrobin)).toBe(false);

      const missingBalancer = createConfigOutput({
        instances: [
          createInstanceOutput({
            name: 'p1',
            priority: 10,
          }),
          createInstanceOutput({
            name: 'p2',
            priority: 10,
          }),
        ],
        balancer: null,
      });
      expect(isAIBackendConfigChash(missingBalancer)).toBe(false);

      expect(isAIBackendConfigChash(createConfigOutput({
        instances: [],
        balancer: { algorithm: 'chash' },
      }))).toBe(false);
      expect(isAIBackendConfigChash(null)).toBe(false);
      expect(isAIBackendConfigChash(undefined)).toBe(false);
    });
  });

  describe('createEditAIBackendConfigFormData & buildAIBackendConfig', () => {
    it('单主实例回显和保存保持一致，且不提交池级策略', () => {
      const form = createEditAIBackendConfigFormData(createConfigOutput({
        timeout: 60,
        instances: [createInstanceOutput({
          name: 'solo',
          priority: 10,
        })],
      }));

      expect(form.timeout).toBe(60);
      expect(form.instances).toHaveLength(1);
      expect(form.instances[0].role).toBe('primary');

      const payload = buildAIBackendConfig(form, 1);
      expect(payload).toEqual({
        stage_id: 1,
        timeout: 60,
        instances: [{
          name: 'solo',
          priority: 10,
          provider: 'openai',
          api_key: 'sk****89',
          model: 'gpt-4o',
          model_options: { temperature: 0.7 },
        }],
      });
    });

    it('主备、并列最高优先级和优先级缺省回显后保存行为一致', () => {
      const mixedForm = createEditAIBackendConfigFormData(createConfigOutput({
        timeout: 180,
        instances: [
          createInstanceOutput({
            name: 'p1',
            priority: undefined,
          }),
          createInstanceOutput({
            name: 'p2',
            priority: 10,
          }),
          createInstanceOutput({
            name: 'b1',
            priority: 0,
          }),
        ],
        balancer: { algorithm: 'chash' },
        fallback_strategy: ['http_5xx'],
      }));

      expect(mixedForm.instances.map(item => ({
        name: item.name,
        role: item.role,
      }))).toEqual([
        {
          name: 'p1',
          role: 'primary',
        },
        {
          name: 'p2',
          role: 'primary',
        },
        {
          name: 'b1',
          role: 'backup',
        },
      ]);
      expect(mixedForm.balancerAlgorithm).toBe('chash');
      expect(mixedForm.fallbackStrategy).toEqual(['http_5xx']);

      const payload = buildAIBackendConfig(mixedForm, 2);
      expect(payload.balancer).toEqual({ algorithm: 'chash' });
      expect(payload.fallback_strategy).toEqual(['http_5xx']);
      expect(payload.instances.map(item => ({
        name: item.name,
        priority: item.priority,
      }))).toEqual([
        {
          name: 'p1',
          priority: 10,
        },
        {
          name: 'p2',
          priority: 10,
        },
        {
          name: 'b1',
          priority: 0,
        },
      ]);
    });

    it('空配置在编辑态仍保留默认空白主实例及超时时间', () => {
      const form = createEditAIBackendConfigFormData(createConfigOutput({
        timeout: 90,
        instances: [],
      }));

      expect(form.timeout).toBe(90);
      expect(form.instances).toHaveLength(1);
      expect(form.instances[0].role).toBe('primary');
      expect(form.instances[0].name).toBe('');
      expect(form.balancerAlgorithm).toBe('roundrobin');
    });
  });
});
