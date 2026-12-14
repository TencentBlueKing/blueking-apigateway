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

import { describe, expect, it, vi } from 'vitest';
import {
  IMPORT_TEXT_FILE_ACCEPT,
  getImportTextFileErrorMessage,
  isSupportedImportTextFile,
  readImportTextFile,
} from '../import-file';

describe('views/resource-management/settings/import-file', () => {
  it('暴露统一的文本导入 accept 列表', () => {
    expect(IMPORT_TEXT_FILE_ACCEPT).toBe('.json,.yaml,.yml');
  });

  it('按结尾扩展名大小写不敏感地判断 JSON、YAML、YML 文件', () => {
    expect(isSupportedImportTextFile('api.json')).toBe(true);
    expect(isSupportedImportTextFile('api.yaml')).toBe(true);
    expect(isSupportedImportTextFile('api.yml')).toBe(true);
    expect(isSupportedImportTextFile('API.JSON')).toBe(true);
    expect(isSupportedImportTextFile('Spec.YAML')).toBe(true);
    expect(isSupportedImportTextFile('Config.Yml')).toBe(true);
    expect(isSupportedImportTextFile('petstore.v3.yaml')).toBe(true);
    expect(isSupportedImportTextFile('.openapi.yml')).toBe(true);

    expect(isSupportedImportTextFile('api.json.txt')).toBe(false);
    expect(isSupportedImportTextFile('api.yaml.bak')).toBe(false);
    expect(isSupportedImportTextFile('api.yml.zip')).toBe(false);
    expect(isSupportedImportTextFile('api.json5')).toBe(false);
    expect(isSupportedImportTextFile('docs.zip')).toBe(false);
    expect(isSupportedImportTextFile('docs.tgz')).toBe(false);
    expect(isSupportedImportTextFile('readme.md')).toBe(false);
    expect(isSupportedImportTextFile('json')).toBe(false);
    expect(isSupportedImportTextFile('.json')).toBe(false);
    expect(isSupportedImportTextFile('')).toBe(false);
  });

  it('读取支持的文本文件时返回文件内容（含空文件）', async () => {
    const yamlFile = new File(['openapi: 3.0.0'], 'Spec.YAML', { type: 'text/yaml' });
    const emptyFile = new File([''], 'empty.json', { type: 'application/json' });

    await expect(readImportTextFile(yamlFile)).resolves.toEqual({
      ok: true,
      content: 'openapi: 3.0.0',
    });
    await expect(readImportTextFile(emptyFile)).resolves.toEqual({
      ok: true,
      content: '',
    });
  });

  it('扩展名不合法时直接返回 invalid-type 且不尝试读取文件', async () => {
    const file = new File(['plain'], 'spec.json.txt', { type: 'text/plain' });
    const textSpy = vi.spyOn(file, 'text');

    await expect(readImportTextFile(file)).resolves.toEqual({
      ok: false,
      reason: 'invalid-type',
    });
    expect(textSpy).not.toHaveBeenCalled();
  });

  it('文件读取异步拒绝或同步抛错时均返回 read-failed 而不抛异常', async () => {
    const asyncFailFile = new File(['{}'], 'broken.json', { type: 'application/json' });
    vi.spyOn(asyncFailFile, 'text').mockRejectedValue(new DOMException('Permission denied', 'NotReadableError'));

    await expect(readImportTextFile(asyncFailFile)).resolves.toEqual({
      ok: false,
      reason: 'read-failed',
    });

    const syncFailFile = new File(['openapi: 3.0.0'], 'sync-broken.yml', { type: 'text/yaml' });
    vi.spyOn(syncFailFile, 'text').mockImplementation(() => {
      throw new Error('I/O error');
    });

    await expect(readImportTextFile(syncFailFile)).resolves.toEqual({
      ok: false,
      reason: 'read-failed',
    });
  });

  it('将错误原因映射为统一的国际化提示文案', () => {
    const t = vi.fn((key: string) => key);

    expect(getImportTextFileErrorMessage('invalid-type', t)).toBe('仅支持 .json、.yaml、.yml 格式的文件');
    expect(getImportTextFileErrorMessage('read-failed', t)).toBe('文件读取失败，请检查文件后重新选择');
  });
});
