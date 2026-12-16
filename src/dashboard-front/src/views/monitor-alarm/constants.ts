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

import { t } from '@/locales';

// 告警策略选项
export const ALARM_STRATEGY_OPTIONS = {
  alarmType: [
    {
      name: t('API Gateway 请求后端错误'),
      value: 'resource_backend',
    },
  ],
  alarmSubType: [
    {
      name: t('后端响应状态码 5xx'),
      value: 'status_code_5xx',
    },
    {
      name: t('请求后端响应超时'),
      value: 'gateway_timeout',
    },
    {
      name: t('请求后端 502 错误'),
      value: 'bad_gateway',
    },
  ],
  detectConfig: {
    duration: [
      {
        name: t('5 分钟'),
        value: 5 * 60,
      },
      {
        name: t('10 分钟'),
        value: 10 * 60,
      },
      {
        name: t('30 分钟'),
        value: 30 * 60,
      },
      {
        name: t('60 分钟'),
        value: 60 * 60,
      },
    ],
    method: [
      {
        name: '>',
        value: 'gt',
      },
      {
        name: '>=',
        value: 'gte',
      },
      {
        name: '<',
        value: 'lt',
      },
      {
        name: '<=',
        value: 'lte',
      },
      {
        name: '=',
        value: 'eq',
      },
    ],
  },
  convergeConfig: {
    duration: [
      {
        name: t('24 小时'),
        value: 1440 * 60,
      },
      {
        name: t('12 小时'),
        value: 720 * 60,
      },
      {
        name: t('6 小时'),
        value: 360 * 60,
      },
      {
        name: t('1 小时'),
        value: 60 * 60,
      },
      {
        name: t('30 分钟'),
        value: 30 * 60,
      },
      {
        name: t('15 分钟'),
        value: 15 * 60,
      },
      {
        name: t('5 分钟'),
        value: 5 * 60,
      },
      {
        name: t('0 分钟'),
        value: 0,
      },
    ],
  },
};

// 告警状态
export const ALARM_STATUS = [
  {
    label: t('已接收'),
    value: 'received',
  },
  {
    label: t('已忽略'),
    value: 'skipped',
  },
  {
    label: t('告警成功'),
    value: 'success',
  },
  {
    label: t('告警失败'),
    value: 'failure',
  },
];
