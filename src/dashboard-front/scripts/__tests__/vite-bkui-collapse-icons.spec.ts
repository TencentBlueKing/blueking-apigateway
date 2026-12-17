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

import {
  BKUI_COLLAPSE_EXPECTED_VERSION,
  BKUI_COLLAPSE_ICONS_VIRTUAL_ID,
  BKUI_COLLAPSE_KEEP_ICONS,
  buildCollapseIconsVirtualModule,
  collectCollapseIconUsages,
  createBkuiCollapseIconTrimPlugin,
  kebabToPascalIconName,
} from '../vite-bkui-collapse-icons.mjs';

const ROOT_DIR = fileURLToPath(new URL('../../', import.meta.url));
const SRC_DIR = path.join(ROOT_DIR, 'src');
const BKUI_PACKAGE_JSON_PATH = path.join(ROOT_DIR, 'node_modules/bkui-vue/package.json');
const BKUI_COLLAPSE_ENTRY_PATH = path.join(ROOT_DIR, 'node_modules/bkui-vue/lib/collapse/index.js');

describe('scripts/vite-bkui-collapse-icons', () => {
  it('当前仓库所有 BkCollapse / BkCollapsePanel 图标属性均命中白名单且含默认 AngleRight', () => {
    const keepSet = new Set(BKUI_COLLAPSE_KEEP_ICONS);
    // BkCollapse 默认图标为 angle-right -> AngleRight，必须始终在白名单内
    expect(keepSet.has(kebabToPascalIconName('angle-right'))).toBe(true);

    const usages = collectCollapseIconUsages(SRC_DIR);
    expect(usages.length).toBeGreaterThan(0);

    const missing = usages.filter(item => !keepSet.has(item.pascalName));
    expect(missing).toEqual([]);
  });

  it('已安装的 bkui-vue 版本与 lib/collapse/index.js 的 ../icon 导入契约与裁剪插件匹配', () => {
    const pkg = JSON.parse(fs.readFileSync(BKUI_PACKAGE_JSON_PATH, 'utf8'));
    expect(pkg.version).toBe(BKUI_COLLAPSE_EXPECTED_VERSION);

    const collapseSource = fs.readFileSync(BKUI_COLLAPSE_ENTRY_PATH, 'utf8');
    expect(collapseSource).toContain('from "../icon"');
  });

  it('插件仅拦截 bkui-vue/lib/collapse/index.js 的 ../icon 导入，并输出仅包含白名单图标的虚拟模块', () => {
    const plugin = createBkuiCollapseIconTrimPlugin();
    expect(plugin.enforce).toBe('pre');
    // dev / build / vitest 共用同一插件行为，不局限于 apply: 'build'
    expect(plugin.apply).toBeUndefined();

    const resolveIdHook = typeof plugin.resolveId === 'function'
      ? plugin.resolveId
      : plugin.resolveId?.handler;
    const loadHook = typeof plugin.load === 'function'
      ? plugin.load
      : plugin.load?.handler;

    expect(resolveIdHook?.call(
      {} as never,
      '../icon',
      'C:\\repo\\node_modules\\bkui-vue\\lib\\collapse\\index.js',
      {} as never,
    )).toBe(BKUI_COLLAPSE_ICONS_VIRTUAL_ID);

    // 其他组件或非 ../icon 路径不拦截
    expect(resolveIdHook?.call(
      {} as never,
      '../icon',
      'C:\\repo\\node_modules\\bkui-vue\\lib\\button\\index.js',
      {} as never,
    )).toBeNull();
    expect(resolveIdHook?.call(
      {} as never,
      '../shared',
      'C:\\repo\\node_modules\\bkui-vue\\lib\\collapse\\index.js',
      {} as never,
    )).toBeNull();

    const virtualCode = loadHook?.call({} as never, BKUI_COLLAPSE_ICONS_VIRTUAL_ID, {} as never);
    expect(virtualCode).toBe(buildCollapseIconsVirtualModule());
    expect(virtualCode).toContain('RightShape,');
    expect(virtualCode).toContain('AngleRight,');
    expect(virtualCode).not.toContain('Weixin');
    expect(loadHook?.call({} as never, '\0other', {} as never)).toBeNull();
  });
});
