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
import { resolveApproverTagsProps } from '../common/approver-display';

describe('views/personal-workbench/common/approver-display', () => {
  it('审批人与处理人均为空时返回 null', () => {
    expect(resolveApproverTagsProps(undefined, true)).toBeNull();
    expect(resolveApproverTagsProps({}, true)).toBeNull();
    expect(resolveApproverTagsProps({
      approvers: [],
      handled_by: '',
    }, false)).toBeNull();
  });

  it('存在非空 approvers 时无论展示名开关如何均按纯文本展示（后端已转换展示名）', () => {
    const row = { approvers: ['张三', '李四'] };

    expect(resolveApproverTagsProps(row, true)).toEqual({
      data: ['张三', '李四'],
      isEnableDisplayName: false,
    });
    expect(resolveApproverTagsProps(row, false)).toEqual({
      data: ['张三', '李四'],
      isEnableDisplayName: false,
    });
  });

  it('无 approvers 回退 handled_by 时按 feature flag 决定是否启用展示名', () => {
    expect(resolveApproverTagsProps({ handled_by: 'alice' }, true)).toEqual({
      data: ['alice'],
      isEnableDisplayName: true,
    });
    expect(resolveApproverTagsProps({ handled_by: 'alice' }, false)).toEqual({
      data: ['alice'],
      isEnableDisplayName: false,
    });
  });

  it('approvers 为空数组且存在 handled_by 时正确回退到 handled_by 并同步展示名判定', () => {
    expect(resolveApproverTagsProps({
      approvers: [],
      handled_by: 'bob',
    }, true)).toEqual({
      data: ['bob'],
      isEnableDisplayName: true,
    });
    expect(resolveApproverTagsProps({
      approvers: [],
      handled_by: 'bob',
    }, false)).toEqual({
      data: ['bob'],
      isEnableDisplayName: false,
    });
  });
});
