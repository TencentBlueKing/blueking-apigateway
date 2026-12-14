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

import { t } from '@/locales';
import type { IStageDetailWithPaasInfo, IStageWithPaasInfo } from '@/types/stage';

type IStageStatusInput = IStageDetailWithPaasInfo | IStageWithPaasInfo;

const DEPLOYING_STATUSES = new Set(['doing', 'pending']);

/** 判断环境当前是否处于部署/发布进行中（含普通网关与可编程网关） */
export const isStageDeploying = (
  stageData?: IStageStatusInput | null,
  isProgrammableGateway = false,
): boolean => {
  if (!stageData) {
    return false;
  }

  if (isProgrammableGateway || stageData.paasInfo) {
    const candidates = [
      stageData.paasInfo?.latest_deployment?.status,
      stageData.paasInfo?.status,
      stageData.release?.status,
    ];
    return candidates.some(status => Boolean(status && DEPLOYING_STATUSES.has(status)));
  }

  return Boolean(stageData.release?.status && DEPLOYING_STATUSES.has(stageData.release.status));
};

/** 计算环境当前展示状态（供顶栏、详情模式及插件禁用态使用） */
export const getStageStatus = (
  stageData?: IStageStatusInput | null,
  isProgrammableGateway = false,
) => {
  if (isStageDeploying(stageData, isProgrammableGateway)) {
    return 'doing';
  }
  if (stageData?.status === 1) {
    if (isProgrammableGateway || stageData.paasInfo) {
      return stageData.paasInfo?.latest_deployment?.status
        || stageData.paasInfo?.status
        || stageData.release?.status;
    }
    return stageData.release?.status;
  }
  if (stageData?.release?.status === 'unreleased') { // 未发布
    return 'unreleased';
  }
  return 'delist';
};

/** 计算环境卡片展示状态（卡片中未发布与已下架统一归为 unreleased 占位） */
export const getStageCardStatus = (
  stageData?: IStageStatusInput | null,
  isProgrammableGateway = false,
): string => {
  if (!stageData) {
    return '';
  }
  if (isStageDeploying(stageData, isProgrammableGateway)) {
    return 'doing';
  }
  // 未发布或已下架
  if (stageData.status === 0 || stageData.release?.status === 'unreleased') {
    return 'unreleased';
  }
  if (isProgrammableGateway || stageData.paasInfo) {
    return stageData.paasInfo?.latest_deployment?.status
      || stageData.paasInfo?.status
      || stageData.release?.status
      || '';
  }
  return stageData.release?.status || '';
};

/** 获取环境状态对应的展示文案 */
export const getStageStatusText = (status?: string) => {
  switch (status) {
    case 'success':
    case 'successful':
      return t('已上线');
    case 'failure':
    case 'fail':
    case 'failed':
      return t('发布失败');
    case 'unreleased':
      return t('未发布');
    case 'delist':
      return t('已下架');
    default:
      return '';
  }
};
