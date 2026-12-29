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

import { type VNode, h } from 'vue';

type SkillTranslate = (key: string, params?: Record<string, string>) => string;

const OVERWRITE_USER_PLACEHOLDER = '__BK_USER_DISPLAY_NAME__';

export interface ISkillOverwriteVersionInfo {
  published_by?: string
  published_time?: string
}

/**
 * 构建版本覆盖确认弹窗的副标题。开启展示名渲染时返回可渲染 VNode 的函数，
 * 由 bk-user-display-name 按用户 ID 渲染成员 display_name；否则回退为用户名纯文本。
 */
export const buildSkillOverwriteSubTitle = (
  versionItem: ISkillOverwriteVersionInfo,
  isEnableDisplayName: boolean,
  t: SkillTranslate,
): string | (() => VNode) => {
  const { published_by: publishedBy, published_time: publishedTime } = versionItem;
  if (!publishedBy || !publishedTime) {
    return t('覆盖后，这个版本原有的内容会被这次上传的文件替换，并成为线上版本，覆盖后无法恢复');
  }
  const buildText = (user: string) => t(
    '覆盖后，{time} 由 {user} 发布的内容会被这次上传的文件替换，并成为线上版本，覆盖后无法恢复',
    {
      time: publishedTime,
      user,
    },
  );
  if (!isEnableDisplayName) {
    return buildText(publishedBy);
  }
  return () => {
    const text = buildText(OVERWRITE_USER_PLACEHOLDER);
    const segments = text.split(OVERWRITE_USER_PLACEHOLDER);
    // 翻译缺失 {user} 占位符时回退展示用户名，避免泄漏内部占位符
    if (segments.length === 1) {
      return h('span', buildText(publishedBy));
    }
    const children: (string | VNode)[] = [];
    segments.forEach((segment, index) => {
      if (segment) {
        children.push(segment);
      }
      if (index < segments.length - 1) {
        children.push(h('bk-user-display-name', { 'user-id': publishedBy }));
      }
    });
    return h('span', children);
  };
};
