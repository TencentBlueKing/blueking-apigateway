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
import { splitByKeyword } from '@/utils/highlight-keyword';

describe('utils/highlight-keyword', () => {
  it('关键字为空或未命中时返回单个非高亮片段', () => {
    expect(splitByKeyword('网关列表', '')).toEqual([{
      text: '网关列表',
      highlight: false,
    }]);
    expect(splitByKeyword('网关列表', '不存在的关键字')).toEqual([{
      text: '网关列表',
      highlight: false,
    }]);
    expect(splitByKeyword('', 'abc')).toEqual([{
      text: '',
      highlight: false,
    }]);
  });

  it('大小写不敏感匹配，且命中片段保留原文大小写', () => {
    expect(splitByKeyword('getServerToolDoc', 'tool')).toEqual([
      {
        text: 'getServer',
        highlight: false,
      },
      {
        text: 'Tool',
        highlight: true,
      },
      {
        text: 'Doc',
        highlight: false,
      },
    ]);
  });

  it('多次命中与首尾命中都不抛错', () => {
    expect(splitByKeyword('abcABCabc', 'ABC')).toEqual([
      {
        text: 'abc',
        highlight: true,
      },
      {
        text: 'ABC',
        highlight: true,
      },
      {
        text: 'abc',
        highlight: true,
      },
    ]);
    expect(splitByKeyword('Tool 与 Tool', 'tool')).toEqual([
      {
        text: 'Tool',
        highlight: true,
      },
      {
        text: ' 与 ',
        highlight: false,
      },
      {
        text: 'Tool',
        highlight: true,
      },
    ]);
  });

  it('关键字含正则元字符时按字面量匹配，不抛 SyntaxError 也不误命中', () => {
    expect(splitByKeyword('a(b)*c.d', '(b)*')).toEqual([
      {
        text: 'a',
        highlight: false,
      },
      {
        text: '(b)*',
        highlight: true,
      },
      {
        text: 'c.d',
        highlight: false,
      },
    ]);
    expect(splitByKeyword('命中 [x] 与 [x]', '[x]')).toEqual([
      {
        text: '命中 ',
        highlight: false,
      },
      {
        text: '[x]',
        highlight: true,
      },
      {
        text: ' 与 ',
        highlight: false,
      },
      {
        text: '[x]',
        highlight: true,
      },
    ]);
    expect(splitByKeyword('金额$100 与 $200', '$')).toEqual([
      {
        text: '金额',
        highlight: false,
      },
      {
        text: '$',
        highlight: true,
      },
      {
        text: '100 与 ',
        highlight: false,
      },
      {
        text: '$',
        highlight: true,
      },
      {
        text: '200',
        highlight: false,
      },
    ]);
  });

  it('支持中文关键字与连续命中', () => {
    expect(splitByKeyword('网关-网关A', '网关')).toEqual([
      {
        text: '网关',
        highlight: true,
      },
      {
        text: '-',
        highlight: false,
      },
      {
        text: '网关',
        highlight: true,
      },
      {
        text: 'A',
        highlight: false,
      },
    ]);
  });

  it('关键字为元字符反斜杠时正常工作', () => {
    expect(splitByKeyword('a\\b', '\\')).toEqual([
      {
        text: 'a',
        highlight: false,
      },
      {
        text: '\\',
        highlight: true,
      },
      {
        text: 'b',
        highlight: false,
      },
    ]);
  });
});
