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
import { highlightCode } from '../highlight';

describe('src/utils/highlight 按需语言注册与回退逻辑', () => {
  it('已注册语言（json / yaml / diff / dockerfile 等）正常输出高亮标签', () => {
    const jsonHtml = highlightCode('{"ok": true}', 'json');
    expect(jsonHtml).toContain('hljs-attr');

    const diffHtml = highlightCode('+added\n-removed', 'diff');
    expect(diffHtml).toContain('hljs-addition');

    const dockerHtml = highlightCode('FROM node:24-alpine\nRUN echo hi', 'dockerfile');
    expect(dockerHtml).toContain('hljs-keyword');
  });

  it('显式标注未注册语言时按纯文本转义回退，避免在有限语言集内误判错高亮', () => {
    const raw = 'def greet(name): <item>puts name</item>';
    const html = highlightCode(raw, 'ruby', true);
    expect(html).not.toContain('hljs-');
    expect(html).toContain('&#60;item>');
  });

  it('未标注语言时按 fallbackToAuto 控制自动识别或纯文本转义，并处理空串与超长文本', () => {
    expect(highlightCode('')).toBe('');

    const plain = highlightCode('<tag>&"val"</tag>', undefined, false);
    expect(plain).toBe('&#60;tag>&#38;&#34;val&#34;&#60;/tag>');

    const auto = highlightCode('{"name": "apigw", "enabled": true}', undefined, true);
    expect(auto).toContain('hljs-');

    const huge = 'a'.repeat(100_001);
    expect(highlightCode(huge, 'json', true)).toBe(huge);
  });
});
