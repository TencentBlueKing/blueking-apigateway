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

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT_DIR = fileURLToPath(new URL('../', import.meta.url));
const BKUI_PACKAGE_JSON_PATH = path.join(ROOT_DIR, 'node_modules/bkui-vue/package.json');

export const BKUI_COLLAPSE_EXPECTED_VERSION = '3.0.12';
export const BKUI_COLLAPSE_ICONS_VIRTUAL_ID = '\0virtual:bkui-collapse-icons';

/**
 * BkCollapse / BkCollapsePanel 允许使用的内置图标白名单（PascalCase）。
 * 新增 <BkCollapse header-icon="..."> 或 <BkCollapsePanel icon="..."> 时，
 * 若图标名不在本清单中，必须同步补充到此处（scripts/__tests__/vite-bkui-collapse-icons.spec.ts 会强制校验）。
 */
export const BKUI_COLLAPSE_KEEP_ICONS = Object.freeze([
  'AngleDoubleDownLine',
  'AngleDoubleLeft',
  'AngleDoubleRight',
  'AngleDoubleUpLine',
  'AngleDown',
  'AngleDownFill',
  'AngleDownLine',
  'AngleLeft',
  'AngleRight',
  'AngleUp',
  'AngleUpFill',
  'Close',
  'DownShape',
  'DownSmall',
  'LeftShape',
  'Plus',
  'RightShape',
  'UpShape',
]);

/**
 * 与 bkui-vue/lib/collapse 内部的 toCamelCase 转换保持一致：将 kebab-case 图标名转为 PascalCase 导出名
 */
export function kebabToPascalIconName(iconName) {
  return iconName
    .trim()
    .split('-')
    .filter(Boolean)
    .map(segment => segment.charAt(0).toUpperCase() + segment.slice(1))
    .join('');
}

const COLLAPSE_TAG_RE = /<(BkCollapse|bk-collapse|BkCollapsePanel|bk-collapse-panel)\b([^>]*)>/g;
const HEADER_ICON_ATTR_RE = /\b(?:header-icon|headerIcon)\s*=\s*["']([^"']+)["']/;
const PANEL_ICON_ATTR_RE = /\b(?<!header-|header)icon\s*=\s*["']([^"']+)["']/;

/**
 * 扫描 srcDir 下所有 .vue 文件中 BkCollapse / BkCollapsePanel 静态声明的图标属性，
 * 供自动化单测校验全部取值均命中 BKUI_COLLAPSE_KEEP_ICONS 白名单。
 */
export function collectCollapseIconUsages(srcDir) {
  const usages = [];

  function walk(currentDir) {
    for (const entry of fs.readdirSync(currentDir, { withFileTypes: true })) {
      const fullPath = path.join(currentDir, entry.name);
      if (entry.isDirectory()) {
        if (entry.name === 'node_modules' || entry.name === 'dist') {
          continue;
        }
        walk(fullPath);
      }
      else if (entry.name.endsWith('.vue')) {
        const content = fs.readFileSync(fullPath, 'utf8');
        const relPath = path.relative(srcDir, fullPath).replace(/\\/g, '/');
        for (const match of content.matchAll(COLLAPSE_TAG_RE)) {
          const tagName = match[1];
          const attrs = match[2];
          const isPanel = tagName.toLowerCase().includes('panel');
          const attrMatch = isPanel ? attrs.match(PANEL_ICON_ATTR_RE) : attrs.match(HEADER_ICON_ATTR_RE);
          if (attrMatch?.[1]) {
            const iconName = attrMatch[1].trim();
            usages.push({
              file: relPath,
              tag: tagName,
              iconName,
              pascalName: kebabToPascalIconName(iconName),
            });
          }
        }
      }
    }
  }

  walk(srcDir);
  return usages;
}

export function buildCollapseIconsVirtualModule() {
  return [
    'export {',
    ...BKUI_COLLAPSE_KEEP_ICONS.map(icon => `  ${icon},`),
    '} from \'bkui-vue/lib/icon\';',
  ].join('\n');
}

/**
 * bkui-vue@3.0.12 的 Collapse 内部通过 `import * as icons from '../icon'` 动态查找图标，
 * 会将全量 87 个内置图标全部打入产物。本插件在 dev / build / vitest 环境中统一将其定向收窄为白名单集合，
 * 避免开发/测试环境与生产构建行为不一致，并释放未用图标体积。
 */
export function createBkuiCollapseIconTrimPlugin() {
  return {
    name: 'bkui-collapse-icon-trim',
    enforce: 'pre',
    buildStart() {
      if (!fs.existsSync(BKUI_PACKAGE_JSON_PATH)) {
        return;
      }
      const pkg = JSON.parse(fs.readFileSync(BKUI_PACKAGE_JSON_PATH, 'utf8'));
      if (pkg.version !== BKUI_COLLAPSE_EXPECTED_VERSION) {
        this.warn(
          `[bkui-collapse-icon-trim] 检测到 bkui-vue 版本已变为 ${pkg.version}（预期 ${BKUI_COLLAPSE_EXPECTED_VERSION}），`
          + '请确认 lib/collapse/index.js 的 ../icon 导入方式与 BKUI_COLLAPSE_KEEP_ICONS 白名单是否仍兼容。',
        );
      }
    },
    resolveId(source, importer) {
      if (
        source === '../icon'
        && importer
        && importer.replace(/\\/g, '/').endsWith('/bkui-vue/lib/collapse/index.js')
      ) {
        return BKUI_COLLAPSE_ICONS_VIRTUAL_ID;
      }
      return null;
    },
    load(id) {
      if (id !== BKUI_COLLAPSE_ICONS_VIRTUAL_ID) {
        return null;
      }
      return buildCollapseIconsVirtualModule();
    },
  };
}
