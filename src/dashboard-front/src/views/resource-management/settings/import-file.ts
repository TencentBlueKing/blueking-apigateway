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

export const IMPORT_TEXT_FILE_ACCEPT = '.json,.yaml,.yml';

const IMPORT_TEXT_FILE_EXTENSION_RE = /.+\.(json|yaml|yml)$/i;

export type ImportTextFileErrorReason = 'invalid-type' | 'read-failed';

export interface IImportTextFileReadSuccess {
  ok: true
  content: string
}

export interface IImportTextFileReadFailure {
  ok: false
  reason: ImportTextFileErrorReason
}

export type ImportTextFileReadResult = IImportTextFileReadSuccess | IImportTextFileReadFailure;

/** 判断文件名是否为支持的 JSON / YAML / YML 导入文本扩展名。 */
export function isSupportedImportTextFile(fileName: string): boolean {
  return IMPORT_TEXT_FILE_EXTENSION_RE.test(fileName);
}

/** 校验导入文本文件扩展名并安全读取内容，失败时返回明确错误原因而不抛错。 */
export async function readImportTextFile(file: File): Promise<ImportTextFileReadResult> {
  if (!isSupportedImportTextFile(file.name)) {
    return {
      ok: false,
      reason: 'invalid-type',
    };
  }

  try {
    const content = await file.text();
    return {
      ok: true,
      content,
    };
  }
  catch {
    return {
      ok: false,
      reason: 'read-failed',
    };
  }
}

/** 将导入文本文件失败原因映射为统一的国际化提示文案。 */
export function getImportTextFileErrorMessage(
  reason: ImportTextFileErrorReason,
  t: (key: string) => string,
): string {
  if (reason === 'invalid-type') {
    return t('仅支持 .json、.yaml、.yml 格式的文件');
  }
  return t('文件读取失败，请检查文件后重新选择');
}
