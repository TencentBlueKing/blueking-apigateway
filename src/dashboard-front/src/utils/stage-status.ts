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
import type { getStageDetail, getStageList } from '@/services/source/gateway/stage';
import type { IExtractApiReturn } from '@/services/types/utils.ts';

type IStage = IExtractApiReturn<typeof getStageDetail>;

type IStageListItem = IExtractApiReturn<typeof getStageList>[number];

/** 计算环境当前展示状态 */
export const getStageStatus = (stageData?: IStage | IStageListItem | null) => {
  if (stageData?.status === 1) {
    return stageData?.release?.status;
  }
  if (stageData?.release?.status === 'unreleased') { // 未发布
    return 'unreleased';
  }
  return 'delist';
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
