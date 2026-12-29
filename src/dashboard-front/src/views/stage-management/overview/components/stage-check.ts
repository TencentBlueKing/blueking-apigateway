/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) Tencent. All rights reserved.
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

import type { getStageBackends } from '@/services/source/gateway/stage';
import type { IExtractApiReturn } from '@/services/types/utils';
import {
  AI_BACKEND_BALANCER_TEXT,
  AI_BACKEND_FALLBACK_TEXT,
  type IAIBackendConfigFormData,
  getAIBackendInstanceLabel,
  shouldShowAIBackendBalancer,
  shouldShowAIBackendFallback,
} from '@/views/model-services/utils/ai-backend-config';

export type IStageBackend = IExtractApiReturn<typeof getStageBackends>[number];
export type IStandardStageBackendConfig = Extract<IStageBackend['config'], { hosts: unknown }>;
export type IAIBackendInstance = IAIBackendConfigFormData['instances'][number];

export interface IStandardStageBackend {
  id: number
  name: string
  kind: 'standard'
  config: IStandardStageBackendConfig
}

export interface IAIStageBackend {
  id: number
  name: string
  kind: 'ai'
  config: IAIBackendConfigFormData
}

export interface ICheckKvRow {
  key: string
  kind: 'field'
  label: string
  value: string
  copySource?: string
}

export interface ICheckSubgroupRow {
  key: string
  kind: 'subgroup'
  title: string
}

export type ICheckTableRow = ICheckKvRow | ICheckSubgroupRow;

export interface ICheckTableGroup {
  key: string
  title?: string
  rows: ICheckTableRow[]
}

export interface ICheckPanelSection {
  key: string
  title: string
  isHighlighted: boolean
  isGrouped: boolean
  groups: ICheckTableGroup[]
}

export type ITranslateFn = (key: string, params?: Record<string, unknown>) => string;

export interface IBuildStageCheckSectionsInput {
  stageName: string
  stageAddress: string
  backends: IStandardStageBackend[]
  aiBackends: IAIStageBackend[]
  selectedBackendName?: string
  getLoadBalanceText: (value: string) => string
  t: ITranslateFn
}

/**
 * 判断标准后端服务是否配置了健康检查（主动或被动任意一项有效即视为已配置）
 */
export const hasStandardHealthChecks = (config?: IStandardStageBackendConfig): boolean => {
  return Boolean(config?.checks?.active || config?.checks?.passive);
};

/**
 * 格式化只读详情中的标量字段值，保留数值 0，空值统一展示为 --
 */
export const formatCheckValue = (value: string | number | undefined | null): string => {
  if (value === undefined || value === null || value === '') {
    return '--';
  }
  return String(value);
};

/**
 * 格式化健康检查 HTTP 状态码列表，展示为 `[ 200, 302 ]` 形式
 */
export const formatHealthCheckStatuses = (statuses?: number[]): string => {
  if (!statuses?.length) {
    return '--';
  }
  return `[ ${statuses.join(', ')} ]`;
};

/**
 * 格式化模型服务实例的摘要展示文案
 */
export const formatAIBackendInstanceSummary = (instance: IAIBackendInstance): string => [
  instance.name.trim(),
  instance.provider,
  `${instance.endpointScheme}://${instance.endpoint}`,
  instance.model || '--',
].filter(Boolean).join(' | ');

const formatHostAddress = (host: {
  scheme?: string
  host?: string
}): string => {
  if (!host.host) {
    return '--';
  }
  return host.scheme ? `${host.scheme}://${host.host}` : host.host;
};

const buildStandardBasicGroup = (
  backend: IStandardStageBackend,
  getLoadBalanceText: (value: string) => string,
  t: ITranslateFn,
): ICheckTableGroup => {
  const rows: ICheckTableRow[] = [];
  const { config } = backend;
  const hosts = config.hosts ?? [];

  if (hosts.length > 1) {
    rows.push(
      {
        key: 'loadbalance',
        kind: 'field',
        label: t('负载均衡类型'),
        value: getLoadBalanceText(config.loadbalance),
      },
      {
        key: 'hash-on',
        kind: 'field',
        label: t('哈希位置'),
        value: config.hash_on || '--',
      },
      {
        key: 'hash-key',
        kind: 'field',
        label: 'Key',
        value: config.key || '--',
      },
    );
  }

  hosts.forEach((host, hostIndex) => {
    const hostKey = `${host.scheme}-${host.host}-${hostIndex}`;
    rows.push({
      key: `host-${hostKey}`,
      kind: 'field',
      label: t('后端服务地址'),
      value: formatHostAddress(host),
    });

    if (config.loadbalance === 'weighted-roundrobin') {
      rows.push({
        key: `weight-${hostKey}`,
        kind: 'field',
        label: t('权重'),
        value: formatCheckValue(host.weight),
      });
    }
  });

  rows.push({
    key: 'timeout',
    kind: 'field',
    label: t('超时时间'),
    value: config.timeout != null ? t('{count}秒', { count: config.timeout }) : '--',
  });

  return {
    key: 'basic',
    rows,
  };
};

const buildActiveCheckGroup = (
  active: NonNullable<NonNullable<IStandardStageBackendConfig['checks']>['active']>,
  t: ITranslateFn,
): ICheckTableGroup => {
  const isTcp = active.type === 'tcp';
  const rows: ICheckTableRow[] = [
    {
      key: 'active-type',
      kind: 'field',
      label: t('类型'),
      value: formatCheckValue(active.type),
    },
  ];

  if (active.type === 'https') {
    rows.push({
      key: 'active-https-verify',
      kind: 'field',
      label: t('是否检查证书'),
      value: active.https_verify_certificate ? t('是') : t('否'),
    });
  }

  rows.push(
    {
      key: 'active-timeout',
      kind: 'field',
      label: t('超时时间(s)'),
      value: formatCheckValue(active.timeout),
    },
    {
      key: 'active-concurrency',
      kind: 'field',
      label: t('并行数量'),
      value: formatCheckValue(active.concurrency),
    },
  );

  if (!isTcp) {
    rows.push({
      key: 'active-http-path',
      kind: 'field',
      label: t('健康检查.请求路径'),
      value: formatCheckValue(active.http_path),
    });
  }

  if (active.healthy) {
    rows.push(
      {
        key: 'active-healthy-header',
        kind: 'subgroup',
        title: t('健康状态'),
      },
      {
        key: 'active-healthy-interval',
        kind: 'field',
        label: t('间隔时间(s)'),
        value: formatCheckValue(active.healthy.interval),
      },
    );

    if (!isTcp) {
      rows.push({
        key: 'active-healthy-statuses',
        kind: 'field',
        label: t('状态码'),
        value: formatHealthCheckStatuses(active.healthy.http_statuses),
      });
    }

    rows.push({
      key: 'active-healthy-successes',
      kind: 'field',
      label: t('成功次数'),
      value: formatCheckValue(active.healthy.successes),
    });
  }

  if (active.unhealthy) {
    rows.push(
      {
        key: 'active-unhealthy-header',
        kind: 'subgroup',
        title: t('不健康状态'),
      },
      {
        key: 'active-unhealthy-interval',
        kind: 'field',
        label: t('间隔时间(s)'),
        value: formatCheckValue(active.unhealthy.interval),
      },
    );

    if (!isTcp) {
      rows.push({
        key: 'active-unhealthy-statuses',
        kind: 'field',
        label: t('状态码'),
        value: formatHealthCheckStatuses(active.unhealthy.http_statuses),
      });
    }

    rows.push(
      {
        key: 'active-unhealthy-failures',
        kind: 'field',
        label: t('失败次数'),
        value: formatCheckValue(isTcp ? active.unhealthy.tcp_failures : active.unhealthy.http_failures),
      },
      {
        key: 'active-unhealthy-timeouts',
        kind: 'field',
        label: t('超时时间(s)'),
        value: formatCheckValue(active.unhealthy.timeouts),
      },
    );
  }

  return {
    key: 'active-check',
    title: `${t('健康检查')} - ${t('主动检查')}`,
    rows,
  };
};

const buildPassiveCheckGroup = (
  passive: NonNullable<NonNullable<IStandardStageBackendConfig['checks']>['passive']>,
  t: ITranslateFn,
): ICheckTableGroup => {
  const isTcp = passive.type === 'tcp';
  const rows: ICheckTableRow[] = [
    {
      key: 'passive-type',
      kind: 'field',
      label: t('类型'),
      value: formatCheckValue(passive.type),
    },
  ];

  if (passive.healthy) {
    rows.push({
      key: 'passive-healthy-header',
      kind: 'subgroup',
      title: t('健康状态'),
    });

    if (!isTcp) {
      rows.push({
        key: 'passive-healthy-statuses',
        kind: 'field',
        label: t('状态码'),
        value: formatHealthCheckStatuses(passive.healthy.http_statuses),
      });
    }

    rows.push({
      key: 'passive-healthy-successes',
      kind: 'field',
      label: t('成功次数'),
      value: formatCheckValue(passive.healthy.successes),
    });
  }

  if (passive.unhealthy) {
    rows.push({
      key: 'passive-unhealthy-header',
      kind: 'subgroup',
      title: t('不健康状态'),
    });

    if (!isTcp) {
      rows.push({
        key: 'passive-unhealthy-statuses',
        kind: 'field',
        label: t('状态码'),
        value: formatHealthCheckStatuses(passive.unhealthy.http_statuses),
      });
    }

    rows.push(
      {
        key: 'passive-unhealthy-failures',
        kind: 'field',
        label: t('失败次数'),
        value: formatCheckValue(isTcp ? passive.unhealthy.tcp_failures : passive.unhealthy.http_failures),
      },
      {
        key: 'passive-unhealthy-timeouts',
        kind: 'field',
        label: t('超时时间(s)'),
        value: formatCheckValue(passive.unhealthy.timeouts),
      },
    );
  }

  return {
    key: 'passive-check',
    title: `${t('健康检查')} - ${t('被动检查')}`,
    rows,
  };
};

const buildAIBackendGroup = (
  backend: IAIStageBackend,
  t: ITranslateFn,
): ICheckTableGroup => {
  const { config } = backend;
  const rows: ICheckTableRow[] = config.instances.map((instance, instanceIndex) => ({
    key: `instance-${instance.uid}`,
    kind: 'field',
    label: getAIBackendInstanceLabel(config, instanceIndex),
    value: formatAIBackendInstanceSummary(instance),
  }));

  if (shouldShowAIBackendBalancer(config)) {
    rows.push({
      key: 'balancer-algorithm',
      kind: 'field',
      label: t('负载均衡算法'),
      value: AI_BACKEND_BALANCER_TEXT[config.balancerAlgorithm] || '--',
    });
  }

  if (shouldShowAIBackendFallback(config)) {
    rows.push({
      key: 'fallback-strategy',
      kind: 'field',
      label: t('故障切换条件'),
      value: config.fallbackStrategy.map(item => AI_BACKEND_FALLBACK_TEXT[item]).join('、') || t('不重试'),
    });
  }

  rows.push({
    key: 'timeout',
    kind: 'field',
    label: t('超时时间'),
    value: config.timeout != null ? t('{count}秒', { count: config.timeout }) : '--',
  });

  return {
    key: 'ai-basic',
    rows,
  };
};

/**
 * 构建“查看环境”侧栏只读折叠分组数据
 */
export const buildStageCheckSections = ({
  stageName,
  stageAddress,
  backends,
  aiBackends,
  selectedBackendName = '',
  getLoadBalanceText,
  t,
}: IBuildStageCheckSectionsInput): ICheckPanelSection[] => {
  const sections: ICheckPanelSection[] = [
    {
      key: 'base-info',
      title: t('基础信息'),
      isHighlighted: false,
      isGrouped: false,
      groups: [
        {
          key: 'base-info-group',
          rows: [
            {
              key: 'stage-name',
              kind: 'field',
              label: t('环境名称'),
              value: formatCheckValue(stageName),
            },
            {
              key: 'stage-address',
              kind: 'field',
              label: t('访问地址'),
              value: formatCheckValue(stageAddress),
              copySource: stageAddress || undefined,
            },
          ],
        },
      ],
    },
  ];

  backends.forEach((backend) => {
    const isGrouped = hasStandardHealthChecks(backend.config);
    const groups: ICheckTableGroup[] = [
      buildStandardBasicGroup(backend, getLoadBalanceText, t),
    ];

    if (backend.config.checks?.active) {
      groups.push(buildActiveCheckGroup(backend.config.checks.active, t));
    }

    if (backend.config.checks?.passive) {
      groups.push(buildPassiveCheckGroup(backend.config.checks.passive, t));
    }

    sections.push({
      key: `standard-${backend.id || backend.name}`,
      title: t('后端服务：{name}', { name: backend.name }),
      isHighlighted: Boolean(selectedBackendName && backend.name === selectedBackendName),
      isGrouped,
      groups,
    });
  });

  aiBackends.forEach((backend) => {
    sections.push({
      key: `ai-${backend.id || backend.name}`,
      title: t('模型服务：{name}', { name: backend.name }),
      isHighlighted: Boolean(selectedBackendName && backend.name === selectedBackendName),
      isGrouped: false,
      groups: [buildAIBackendGroup(backend, t)],
    });
  });

  return sections;
};
