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

import { describe, expect, it, vi } from 'vitest';

vi.mock('@/locales', () => ({ t: (key: string) => key }));

import { getStageCardStatus, getStageStatus, getStageStatusText, isStageDeploying } from '@/utils/stage-status';

describe('utils/stage-status', () => {
  it('按环境启停与发布状态推导展示状态', () => {
    expect(getStageStatus({
      status: 1,
      release: { status: 'success' },
    } as Parameters<typeof getStageStatus>[0])).toBe('success');
    expect(getStageStatus({
      status: 0,
      release: { status: 'unreleased' },
    } as Parameters<typeof getStageStatus>[0])).toBe('unreleased');
    expect(getStageStatus({
      status: 0,
      release: { status: 'success' },
    } as Parameters<typeof getStageStatus>[0])).toBe('delist');
    expect(getStageStatus({
      status: 1,
      release: { status: 'pending' },
    } as Parameters<typeof getStageStatus>[0])).toBe('doing');
    expect(getStageStatus(null)).toBe('delist');
  });

  it('兼容可编程网关 paasInfo 与 latest_deployment 的部署状态推导', () => {
    const programmableDeploying = {
      status: 0,
      release: { status: 'unreleased' },
      paasInfo: {
        status: '',
        latest_deployment: { status: 'pending' },
      },
    } as Parameters<typeof getStageStatus>[0];
    const programmableFailedLatest = {
      status: 1,
      release: { status: 'success' },
      paasInfo: {
        status: 'success',
        latest_deployment: { status: 'failure' },
      },
    } as Parameters<typeof getStageStatus>[0];
    const programmableDelisted = {
      status: 0,
      release: { status: 'success' },
      paasInfo: {
        status: 'success',
        latest_deployment: { status: '' },
      },
    } as Parameters<typeof getStageStatus>[0];

    expect(isStageDeploying(programmableDeploying, true)).toBe(true);
    expect(getStageStatus(programmableDeploying, true)).toBe('doing');
    expect(getStageCardStatus(programmableDeploying, true)).toBe('doing');

    expect(isStageDeploying(programmableFailedLatest, true)).toBe(false);
    expect(getStageStatus(programmableFailedLatest, true)).toBe('failure');
    expect(getStageCardStatus(programmableFailedLatest, true)).toBe('failure');

    expect(getStageStatus(programmableDelisted, true)).toBe('delist');
    expect(getStageCardStatus(programmableDelisted, true)).toBe('unreleased');
  });

  it('按状态码返回对应文案，未知状态返回空字符串', () => {
    expect(getStageStatusText('success')).toBe('已上线');
    expect(getStageStatusText('successful')).toBe('已上线');
    expect(getStageStatusText('failure')).toBe('发布失败');
    expect(getStageStatusText('fail')).toBe('发布失败');
    expect(getStageStatusText('failed')).toBe('发布失败');
    expect(getStageStatusText('unreleased')).toBe('未发布');
    expect(getStageStatusText('delist')).toBe('已下架');
    expect(getStageStatusText('doing')).toBe('');
    expect(getStageStatusText(undefined)).toBe('');
  });
});
