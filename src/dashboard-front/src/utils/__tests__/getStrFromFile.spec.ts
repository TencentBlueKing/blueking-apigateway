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

import { describe, expect, it, vi } from 'vitest';
import { getStrFromFile } from '@/utils/getStrFromFile';

describe('utils/getStrFromFile', () => {
  it('reads an uploaded File without changing Unicode, whitespace or line endings', async () => {
    const content = '  网关 API 😀\r\nname: demo\n';
    const file = new File([content], 'resource.yaml', { type: 'application/yaml' });

    await expect(getStrFromFile(file)).resolves.toBe(content);
  });

  it('reads a Blob as text regardless of its MIME type', async () => {
    const content = '{"name":"demo","enabled":true}';
    const blob = new Blob([content], { type: 'application/octet-stream' });

    await expect(getStrFromFile(blob)).resolves.toBe(content);
  });

  it('resolves an empty file to an empty string', async () => {
    await expect(getStrFromFile(new Blob([]))).resolves.toBe('');
  });

  it('keeps concurrent reads independent', async () => {
    const results = await Promise.all([
      getStrFromFile(new Blob(['first'])),
      getStrFromFile(new Blob(['second'])),
    ]);

    expect(results).toEqual(['first', 'second']);
  });

  it('preserves synchronous FileReader failures', () => {
    const error = new DOMException('The file cannot be read', 'NotReadableError');
    vi.spyOn(FileReader.prototype, 'readAsText').mockImplementation(() => {
      throw error;
    });

    expect(() => getStrFromFile(new Blob(['unreadable']))).toThrow(error);
  });

  it('preserves the real FileReader failure when given a non-Blob input', () => {
    expect(() => getStrFromFile({} as Blob)).toThrow();
  });
});
