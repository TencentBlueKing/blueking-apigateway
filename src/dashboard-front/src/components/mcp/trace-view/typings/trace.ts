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

import type { ISpan, Process } from '@/types/trace';

export type CrossRelation = {
  app_code: string
  bk_app_code: number
  bk_biz_id: number
  bk_biz_name: string
  permission: boolean
  trace_id: string
};

export type Link = {
  text: string
  url: string
};

export type TNil = undefined | null;

export type Trace = TraceData & {
  duration: number
  endTime: number
  services: {
    name: string
    numberOfSpans: number
  }[]
  spans: ISpan[]
  startTime: number
  traceName: string
};

export type TraceData = {
  processes?: Record<string, Process>
  request_id: string
  x_request_id: string
  total_latency_ms: number
};

// 定义时间刻度类型
export interface ITimeTick {
  time: number
  percent: number
  label: string
  isLast?: boolean
}
