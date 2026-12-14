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

import type { AxiosResponse } from 'axios';

// 延迟释放 Object URL 的时长：点击下载后立即 revoke 会让部分浏览器拿不到内容而下载失败，
// 又不能长期不释放（会占住 Blob 内存），因此保留 1 秒后再回收
const BLOB_URL_REVOKE_DELAY_MS = 1000;

/**
 * 将 Blob 内容下载为本地文件
 * @param blob 文件内容
 * @param filename 保存的文件名
 */
export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), BLOB_URL_REVOKE_DELAY_MS);
}

/**
 * 导出下载公共方法
 * @param response 接口返回值
 */
export function downloadFile(response: AxiosResponse) {
  const contentDisposition = response.headers['content-disposition'] ?? '';
  const filename = (contentDisposition.match(/filename="(\S+?)"/) || [])[1] ?? '';
  downloadBlob(new Blob([response.data]), filename);
}
