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

export interface IApproverDisplayRow {
  approvers?: string[]
  handled_by?: string
}

export interface IApproverTagsProps {
  data: string[]
  isEnableDisplayName: boolean
}

/**
 * 解析个人工作台“审批人”列的标签数据与展示名开关。
 * 后端待办/申请接口的 approvers 已转换为展示名；已办接口回退原始 handled_by 时，按 feature flag 渲染展示名。
 */
export const resolveApproverTagsProps = (
  row: IApproverDisplayRow | undefined,
  isEnableDisplayName: boolean,
): IApproverTagsProps | null => {
  const approvers = row?.approvers ?? [];
  if (approvers.length > 0) {
    return {
      data: approvers,
      isEnableDisplayName: false,
    };
  }

  const handledBy = row?.handled_by;
  if (handledBy) {
    return {
      data: [handledBy],
      isEnableDisplayName,
    };
  }

  return null;
};
