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

// @vitest-environment node
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

import { createIconFontOrderPlugin, rewriteIconFontFace } from '../vite-icon-font.mjs';

const ROOT_DIR = fileURLToPath(new URL('../../', import.meta.url));
const ICON_FONT_CSS_PATH = path.join(ROOT_DIR, 'src/assets/bk_icon_font/style.css');

describe('scripts/vite-icon-font', () => {
  it('真实 bk_icon_font/style.css 改写后优先加载 woff、剔除 svg/eot、补充 font-display 且保持图标规则完整', () => {
    const rawCss = fs.readFileSync(ICON_FONT_CSS_PATH, 'utf8');
    const rewritten = rewriteIconFontFace(rawCss);

    const woffIndex = rewritten.indexOf('url("fonts/iconcool.woff") format("woff")');
    const ttfIndex = rewritten.indexOf('url("fonts/iconcool.ttf") format("truetype")');

    expect(woffIndex).toBeGreaterThan(-1);
    expect(ttfIndex).toBeGreaterThan(woffIndex);
    expect(rewritten).not.toContain('iconcool.svg');
    expect(rewritten).not.toContain('iconcool.eot');
    expect(rewritten).toContain('font-display: swap;');
    // 图标类定义应原样保留
    expect(rewritten).toContain('.apigateway-icon {');
    expect(rewritten).toContain('.icon-ag-close-circle:before {');
    // 幂等性校验：重复改写输出保持一致
    expect(rewriteIconFontFace(rewritten)).toBe(rewritten);
  });

  it('当未来图标包提供 woff2 时自动排在 woff 之前', () => {
    const input = `@font-face {
  font-family: "apigateway";
  src: url("fonts/iconcool.svg#iconcool") format("svg"),
    url("fonts/iconcool.ttf") format("truetype"),
    url("fonts/iconcool.woff") format("woff"),
    url("fonts/iconcool.woff2") format("woff2");
  font-weight: normal;
  font-style: normal;
}`;

    const rewritten = rewriteIconFontFace(input);
    const woff2Index = rewritten.indexOf('iconcool.woff2');
    const woffIndex = rewritten.indexOf('iconcool.woff")');
    const ttfIndex = rewritten.indexOf('iconcool.ttf');

    expect(woff2Index).toBeGreaterThan(-1);
    expect(woffIndex).toBeGreaterThan(woff2Index);
    expect(ttfIndex).toBeGreaterThan(woffIndex);
    expect(rewritten).not.toContain('iconcool.svg');
  });

  it('非 apigateway 字体块与无现代格式的异常块均保持原样，不破坏现有样式', () => {
    const otherFont = `@font-face {
  font-family: "other-font";
  src: url("fonts/other.svg") format("svg"), url("fonts/other.woff") format("woff");
}`;
    expect(rewriteIconFontFace(otherFont)).toBe(otherFont);

    const legacyOnly = `@font-face {
  font-family: "apigateway";
  src: url("fonts/legacy.eot") format("embedded-opentype");
  font-display: swap;
}`;
    expect(rewriteIconFontFace(legacyOnly)).toBe(legacyOnly);
  });

  it('Vite 插件仅转换 src/assets/bk_icon_font/style.css（兼容 Windows 路径与查询参数）', () => {
    const plugin = createIconFontOrderPlugin();
    expect(plugin.enforce).toBe('pre');

    const transformHook = typeof plugin.transform === 'function'
      ? plugin.transform
      : plugin.transform?.handler;
    expect(transformHook).toBeTypeOf('function');

    const rawCss = fs.readFileSync(ICON_FONT_CSS_PATH, 'utf8');
    const unrelatedResult = transformHook?.call({} as never, rawCss, 'C:\\repo\\src\\styles\\common.css', {} as never);
    expect(unrelatedResult).toBeNull();

    const matchedResult = transformHook?.call(
      {} as never,
      rawCss,
      'C:\\repo\\src\\assets\\bk_icon_font\\style.css?direct',
      {} as never,
    );
    expect(matchedResult).toEqual({
      code: rewriteIconFontFace(rawCss),
      map: null,
    });
  });
});
