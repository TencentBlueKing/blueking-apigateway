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

import { Message } from 'bkui-vue';
import type { UploadRequestOptions } from 'bkui-vue/lib/upload/upload.type';
import { getImportTextFileErrorMessage, readImportTextFile } from './import-file';

interface IUseImportTextFileOptions {
  /** 文本读取成功回调；调用方可在异步步骤（如 nextTick）前后通过 isCurrent() 校验本次读取是否仍有效。 */
  onSuccess: (content: string, isCurrent: () => boolean) => Promise<void> | void
}

const UPLOAD_SUCCESS_RESULT = {
  code: 0,
  data: null,
} as const;

/** 封装资源/文档文本导入的上传处理：统一序号失效、卸载清理、错误提示及 BkUpload 响应协议。 */
export function useImportTextFile(options: IUseImportTextFileOptions) {
  const { t } = useI18n();
  let fileReadSeq = 0;

  const invalidatePendingRead = () => {
    fileReadSeq += 1;
  };

  onBeforeUnmount(() => {
    invalidatePendingRead();
  });

  const handleTextFileUpload = async ({ file }: UploadRequestOptions) => {
    const currentSeq = ++fileReadSeq;
    const isCurrent = () => currentSeq === fileReadSeq;

    const result = await readImportTextFile(file);
    if (!isCurrent()) {
      return UPLOAD_SUCCESS_RESULT;
    }

    if (!result.ok) {
      const message = getImportTextFileErrorMessage(result.reason, t);
      Message({
        theme: 'error',
        message,
      });
      return {
        code: -1,
        message,
      };
    }

    await options.onSuccess(result.content, isCurrent);
    return UPLOAD_SUCCESS_RESULT;
  };

  return {
    handleTextFileUpload,
    invalidatePendingRead,
  };
}
