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
import type { DateValue } from '@blueking/date-picker';

// @blueking/date-picker 的常用时间选项：id 为组件可直接解析的选择值
interface ICommonDateOption {
  name: string
  id: DateValue
}

export const REPORT_COMMON_DATE_OPTIONS: ICommonDateOption[] = [
  {
    name: t('近 5 分钟'),
    id: ['now-5m', 'now'],
  },
  {
    name: t('近 15 分钟'),
    id: ['now-15m', 'now'],
  },
  {
    name: t('近 30 分钟'),
    id: ['now-30m', 'now'],
  },
  {
    name: t('近 1 小时'),
    id: ['now-1h', 'now'],
  },
  {
    name: t('近 6 小时'),
    id: ['now-6h', 'now'],
  },
  {
    name: t('近 12 小时'),
    id: ['now-12h', 'now'],
  },
  {
    name: t('近 24 小时'),
    id: ['now-24h', 'now'],
  },
  {
    name: t('近 7 天'),
    id: ['now-7d', 'now'],
  },
  {
    name: t('近 30 天'),
    id: ['now-30d', 'now'],
  },
  {
    name: t('近 180 天'),
    id: ['now-180d', 'now'],
  },
  {
    name: t('今天'),
    id: ['now/d', 'now/d'],
  },
  {
    name: t('今天（至今）'),
    id: ['now/d', 'now'],
  },
  {
    name: t('昨天'),
    id: ['now-1d/d', 'now-1d/d'],
  },
  {
    name: t('前天'),
    id: ['now-2d/d', 'now-2d/d'],
  },
  {
    name: t('本周'),
    id: ['now/w', 'now/w'],
  },
  {
    name: t('本周（至今）'),
    id: ['now/w', 'now'],
  },
  {
    name: t('上周'),
    id: ['now-1w/w', 'now-1w/w'],
  },
  {
    name: t('本月'),
    id: ['now/M', 'now/M'],
  },
  {
    name: t('本月（至今）'),
    id: ['now/M', 'now'],
  },
  {
    name: t('上月'),
    id: ['now-1M/M', 'now-1M/M'],
  },
  {
    name: t('上月（至今）'),
    id: ['now-1M/M', 'now'],
  },
];
