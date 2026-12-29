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
import {
  type IAIStageBackend,
  type IStandardStageBackend,
  buildStageCheckSections,
  formatCheckValue,
  formatHealthCheckStatuses,
  hasStandardHealthChecks,
} from '../stage-check';

const mockT = (key: string, params?: Record<string, unknown>) => {
  if (key === '健康检查.请求路径') {
    return '请求路径';
  }
  if (!params) {
    return key;
  }
  return Object.entries(params).reduce(
    (acc, [paramKey, paramValue]) => acc.replace(`{${paramKey}}`, String(paramValue)),
    key,
  );
};

const getLoadBalanceText = (value: string) => {
  const map: Record<string, string> = {
    'roundrobin': '轮询（Round-Robin）',
    'weighted-roundrobin': '加权轮询（Weighted Round-Robin）',
    'chash': '一致性哈希（CHash）',
  };
  return map[value] ?? '--';
};

describe('stage-check', () => {
  it('正确格式化标量值与状态码列表，保留数值 0', () => {
    expect(formatCheckValue(0)).toBe('0');
    expect(formatCheckValue(30)).toBe('30');
    expect(formatCheckValue('http')).toBe('http');
    expect(formatCheckValue(undefined)).toBe('--');
    expect(formatCheckValue(null)).toBe('--');
    expect(formatCheckValue('')).toBe('--');

    expect(formatHealthCheckStatuses([200, 302])).toBe('[ 200, 302 ]');
    expect(formatHealthCheckStatuses([])).toBe('--');
    expect(formatHealthCheckStatuses(undefined)).toBe('--');
  });

  it('无健康检查或空 checks 对象时不分组，配置主动或被动健康检查后分组', () => {
    expect(hasStandardHealthChecks({
      timeout: 30,
      loadbalance: 'roundrobin',
      hosts: [{
        scheme: 'https',
        host: 'test.com',
      }],
    })).toBe(false);

    expect(hasStandardHealthChecks({
      timeout: 30,
      loadbalance: 'roundrobin',
      hosts: [{
        scheme: 'https',
        host: 'test.com',
      }],
      checks: {},
    })).toBe(false);

    expect(hasStandardHealthChecks({
      timeout: 30,
      loadbalance: 'roundrobin',
      hosts: [
        {
          scheme: 'http',
          host: 'sss.com',
        },
        {
          scheme: 'http',
          host: 'eee.com',
        },
      ],
      checks: {
        active: { type: 'http' },
      },
    })).toBe(true);

    expect(hasStandardHealthChecks({
      timeout: 30,
      loadbalance: 'roundrobin',
      hosts: [
        {
          scheme: 'http',
          host: 'sss.com',
        },
        {
          scheme: 'http',
          host: 'eee.com',
        },
      ],
      checks: {
        passive: { type: 'http' },
      },
    })).toBe(true);
  });

  it('构建基础信息、无健康检查高亮服务与有健康检查分组服务的完整展示结构', () => {
    const backends: IStandardStageBackend[] = [
      {
        id: 1,
        name: 'default',
        kind: 'standard',
        config: {
          timeout: 30,
          loadbalance: 'roundrobin',
          hosts: [
            {
              scheme: 'https',
              host: 'test.com',
            },
          ],
        },
      },
      {
        id: 2,
        name: 'aaaaaa',
        kind: 'standard',
        config: {
          timeout: 30,
          loadbalance: 'roundrobin',
          hosts: [
            {
              scheme: 'http',
              host: 'sss.com',
            },
            {
              scheme: 'http',
              host: 'eee.com',
            },
          ],
          checks: {
            active: {
              type: 'http',
              timeout: 1,
              concurrency: 10,
              http_path: '/',
              healthy: {
                interval: 1,
                http_statuses: [200, 302],
                successes: 2,
              },
              unhealthy: {
                interval: 1,
                http_statuses: [429, 404, 500, 501, 502, 503, 504, 505],
                http_failures: 5,
                timeouts: 3,
              },
            },
            passive: {
              type: 'http',
              healthy: {
                http_statuses: [200, 201, 202],
                successes: 2,
              },
              unhealthy: {
                http_statuses: [429, 500, 503],
                http_failures: 5,
                timeouts: 7,
              },
            },
          },
        },
      },
    ];

    const sections = buildStageCheckSections({
      stageName: 'prod',
      stageAddress: 'https://bkapi.example.com/api/demo/prod/',
      backends,
      aiBackends: [],
      selectedBackendName: 'default',
      getLoadBalanceText,
      t: mockT,
    });

    expect(sections).toHaveLength(3);

    // 基础信息
    expect(sections[0]).toMatchObject({
      key: 'base-info',
      title: '基础信息',
      isHighlighted: false,
      isGrouped: false,
    });
    expect(sections[0].groups).toHaveLength(1);
    expect(sections[0].groups[0].rows).toEqual([
      {
        key: 'stage-name',
        kind: 'field',
        label: '环境名称',
        value: 'prod',
      },
      {
        key: 'stage-address',
        kind: 'field',
        label: '访问地址',
        value: 'https://bkapi.example.com/api/demo/prod/',
        copySource: 'https://bkapi.example.com/api/demo/prod/',
      },
    ]);

    // 无健康检查的当前选中服务：高亮且不分组
    expect(sections[1]).toMatchObject({
      key: 'standard-1',
      title: '后端服务：default',
      isHighlighted: true,
      isGrouped: false,
    });
    expect(sections[1].groups).toHaveLength(1);
    expect(sections[1].groups[0].rows.map(row => row.kind === 'field' ? [row.label, row.value] : [row.title])).toEqual([
      ['后端服务地址', 'https://test.com'],
      ['超时时间', '30秒'],
    ]);

    // 配置健康检查的服务：分组展示（基础配置 + 主动检查 + 被动检查）
    expect(sections[2]).toMatchObject({
      key: 'standard-2',
      title: '后端服务：aaaaaa',
      isHighlighted: false,
      isGrouped: true,
    });
    expect(sections[2].groups.map(group => group.title)).toEqual([
      undefined,
      '健康检查 - 主动检查',
      '健康检查 - 被动检查',
    ]);
    expect(sections[2].groups[0].rows.map(row => row.kind === 'field' ? [row.label, row.value] : [row.title])).toEqual([
      ['负载均衡类型', '轮询（Round-Robin）'],
      ['哈希位置', '--'],
      ['Key', '--'],
      ['后端服务地址', 'http://sss.com'],
      ['后端服务地址', 'http://eee.com'],
      ['超时时间', '30秒'],
    ]);
    expect(sections[2].groups[1].rows.map(row => row.kind === 'field' ? [row.label, row.value] : [row.title])).toEqual([
      ['类型', 'http'],
      ['超时时间(s)', '1'],
      ['并行数量', '10'],
      ['请求路径', '/'],
      ['健康状态'],
      ['间隔时间(s)', '1'],
      ['状态码', '[ 200, 302 ]'],
      ['成功次数', '2'],
      ['不健康状态'],
      ['间隔时间(s)', '1'],
      ['状态码', '[ 429, 404, 500, 501, 502, 503, 504, 505 ]'],
      ['失败次数', '5'],
      ['超时时间(s)', '3'],
    ]);
    expect(sections[2].groups[2].rows.map(row => row.kind === 'field' ? [row.label, row.value] : [row.title])).toEqual([
      ['类型', 'http'],
      ['健康状态'],
      ['状态码', '[ 200, 201, 202 ]'],
      ['成功次数', '2'],
      ['不健康状态'],
      ['状态码', '[ 429, 500, 503 ]'],
      ['失败次数', '5'],
      ['超时时间(s)', '7'],
    ]);
  });

  it('正确处理 https 证书校验、tcp 健康检查字段裁剪、加权轮询权重与模型服务高亮', () => {
    const backends: IStandardStageBackend[] = [
      {
        id: 3,
        name: 'https-tcp-svc',
        kind: 'standard',
        config: {
          timeout: 15,
          loadbalance: 'weighted-roundrobin',
          hosts: [
            {
              scheme: 'https',
              host: 'a.example.com',
              weight: 80,
            },
            {
              scheme: 'https',
              host: 'b.example.com',
              weight: 20,
            },
          ],
          checks: {
            active: {
              type: 'https',
              https_verify_certificate: true,
              timeout: 2,
              concurrency: 5,
              http_path: '/healthz',
            },
            passive: {
              type: 'tcp',
              healthy: {
                successes: 3,
              },
              unhealthy: {
                tcp_failures: 4,
                timeouts: 6,
              },
            },
          },
        },
      },
    ];

    const aiBackends: IAIStageBackend[] = [
      {
        id: 10,
        name: 'deepseek-svc',
        kind: 'ai',
        config: {
          timeout: 60,
          balancerAlgorithm: 'roundrobin',
          fallbackStrategy: ['http_429', 'http_5xx'],
          strategyError: '',
          instances: [
            {
              uid: 'inst-1',
              role: 'primary',
              name: '主节点',
              provider: 'openai',
              endpointScheme: 'https',
              endpoint: 'api.example.com/v1',
              modelsEndpoint: '',
              apiKey: '',
              authHeaderKey: '',
              authHeaderValue: '',
              authError: '',
              model: 'deepseek-chat',
              models: [],
              optionMode: 'table',
              optionRows: [],
              optionsText: '',
              optionsError: '',
              testStatus: 'success',
            },
            {
              uid: 'inst-2',
              role: 'backup',
              name: '备节点',
              provider: 'openai',
              endpointScheme: 'https',
              endpoint: 'backup.example.com/v1',
              modelsEndpoint: '',
              apiKey: '',
              authHeaderKey: '',
              authHeaderValue: '',
              authError: '',
              model: 'deepseek-chat',
              models: [],
              optionMode: 'table',
              optionRows: [],
              optionsText: '',
              optionsError: '',
              testStatus: 'success',
            },
          ],
        },
      },
    ];

    const sections = buildStageCheckSections({
      stageName: 'prod',
      stageAddress: '',
      backends,
      aiBackends,
      selectedBackendName: 'deepseek-svc',
      getLoadBalanceText,
      t: mockT,
    });

    // 地址为空时不附带复制源
    expect(sections[0].groups[0].rows[1]).toEqual({
      key: 'stage-address',
      kind: 'field',
      label: '访问地址',
      value: '--',
      copySource: undefined,
    });

    // 加权轮询包含权重行；https 展示证书校验；tcp 隐藏状态码且失败次数取 tcp_failures
    const standardSection = sections[1];
    expect(standardSection.groups[0].rows).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          label: '权重',
          value: '80',
        }),
        expect.objectContaining({
          label: '权重',
          value: '20',
        }),
      ]),
    );
    expect(standardSection.groups[1].rows).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          label: '是否检查证书',
          value: '是',
        }),
      ]),
    );
    expect(standardSection.groups[2].rows.map(row => row.kind === 'field' ? [row.label, row.value] : [row.title])).toEqual([
      ['类型', 'tcp'],
      ['健康状态'],
      ['成功次数', '3'],
      ['不健康状态'],
      ['失败次数', '4'],
      ['超时时间(s)', '6'],
    ]);

    // 模型服务高亮与字段展示
    const aiSection = sections[2];
    expect(aiSection).toMatchObject({
      key: 'ai-10',
      title: '模型服务：deepseek-svc',
      isHighlighted: true,
      isGrouped: false,
    });
    expect(aiSection.groups[0].rows.map(row => row.kind === 'field' ? row.label : row.title)).toContain('超时时间');
  });
});
