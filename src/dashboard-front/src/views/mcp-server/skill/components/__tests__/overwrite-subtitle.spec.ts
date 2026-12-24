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

import { type VNode } from 'vue';
import { describe, expect, it } from 'vitest';
import { buildSkillOverwriteSubTitle } from '../overwrite-subtitle';

describe('Skill 版本覆盖确认副标题', () => {
  const translate = (key: string, params?: Record<string, string>) => {
    if (!params) return key;
    return key.replace(/\{(\w+)\}/g, (_match, name: string) => params[name] ?? '');
  };
  const version = {
    published_by: '45ka8tw5i23x5f7',
    published_time: '2026-12-28 11:36:38 +0800',
  };
  const getUserNodes = (vnode: VNode) => (vnode.children as (string | VNode)[])
    .filter((child): child is VNode => typeof child !== 'string' && child.type === 'bk-user-display-name');

  it('未开启展示名渲染时返回包含用户名的纯文本', () => {
    const subTitle = buildSkillOverwriteSubTitle(version, false, translate);
    expect(subTitle).toBe(
      '覆盖后，2026-12-28 11:36:38 +0800 由 45ka8tw5i23x5f7 发布的内容会被这次上传的文件替换，并成为线上版本，覆盖后无法恢复',
    );
  });

  it('开启展示名渲染时通过 bk-user-display-name 渲染成员展示名', () => {
    const subTitle = buildSkillOverwriteSubTitle(version, true, translate);
    expect(typeof subTitle).toBe('function');
    const vnode = (subTitle as () => VNode)();
    expect(vnode.type).toBe('span');

    const userNodes = getUserNodes(vnode);
    expect(userNodes).toHaveLength(1);
    expect(userNodes[0].props).toEqual({ 'user-id': '45ka8tw5i23x5f7' });
    const textContent = (vnode.children as (string | VNode)[])
      .map(child => (typeof child === 'string' ? child : ''))
      .join('');
    expect(textContent).not.toContain('__BK_USER_DISPLAY_NAME__');
  });

  it('翻译缺失占位符时回退纯文本且不泄漏内部占位符', () => {
    const subTitle = buildSkillOverwriteSubTitle(version, true, () => '覆盖后文案不含用户占位符');
    const result = (subTitle as () => VNode)();
    expect(result.type).toBe('span');
    expect(result.children).toBe('覆盖后文案不含用户占位符');
  });

  it('翻译出现多个占位符时全部替换为展示名组件', () => {
    const subTitle = buildSkillOverwriteSubTitle(version, true, (_key, params) => `${params?.user}-${params?.user}`);
    const vnode = (subTitle as () => VNode)();
    expect(getUserNodes(vnode)).toHaveLength(2);
  });

  it('缺少发布信息时返回兜底文案', () => {
    const subTitle = buildSkillOverwriteSubTitle({ published_by: 'admin' }, true, translate);
    expect(subTitle).toBe('覆盖后，这个版本原有的内容会被这次上传的文件替换，并成为线上版本，覆盖后无法恢复');
  });
});
