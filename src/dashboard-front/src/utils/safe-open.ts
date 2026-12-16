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

/** 允许在新窗口打开的协议白名单，阻断 javascript:、data: 等危险协议 */
const SAFE_EXTERNAL_PROTOCOLS = new Set(['http:', 'https:']);

/**
 * 判断 url 是否可安全地在新窗口打开：仅允许 http/https 协议。
 * 相对路径（如站内路由 href）也视为安全，交由浏览器按当前 origin 解析。
 */
export const isSafeExternalUrl = (url?: string): boolean => {
  if (!url) return false;
  try {
    const parsed = new URL(url, window.location.origin);
    return SAFE_EXTERNAL_PROTOCOLS.has(parsed.protocol);
  }
  catch {
    return false;
  }
};

/**
 * 安全地在新窗口打开外链：
 * - 校验协议仅允许 http/https，避免 javascript: 等危险协议
 * - 强制 noopener,noreferrer，防止新窗口通过 window.opener 反向控制当前页
 */
export const openExternalLink = (url?: string, target = '_blank'): Window | null => {
  if (!isSafeExternalUrl(url)) return null;
  return window.open(url, target, 'noopener,noreferrer');
};
