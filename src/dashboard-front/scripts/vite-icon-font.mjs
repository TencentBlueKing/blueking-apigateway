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

const ICON_FONT_STYLE_SUFFIX = '/src/assets/bk_icon_font/style.css';
const FONT_FACE_BLOCK_RE = /@font-face\s*\{[^}]*\}/g;
const APIGATEWAY_FAMILY_RE = /font-family\s*:\s*['"]?apigateway['"]?\s*;/i;
const SRC_DECL_RE = /(src\s*:\s*)([^;]+)(;)/i;
const FONT_ENTRY_RE = /url\([^)]+\)(?:\s+format\(\s*['"]([^'"]+)['"]\s*\))?/gi;
const FONT_DISPLAY_RE = /font-display\s*:/i;

// 浏览器基线（Chrome 111+ / Edge 111+ / Safari 16.2+ / Firefox 113+）均原生支持 woff2 / woff / truetype，
// 优先使用压缩率最高的格式，并剔除历史兼容用的 svg（341 kB）与 eot（66 kB）字体引用
const MODERN_FORMAT_PRIORITY = {
  woff2: 0,
  woff: 1,
  truetype: 2,
};

function detectModernFormat(entry, explicitFormat) {
  const normalized = explicitFormat?.trim().toLowerCase();
  if (normalized) {
    return normalized in MODERN_FORMAT_PRIORITY ? normalized : null;
  }

  const urlMatch = entry.match(/url\(\s*['"]?([^'")\s?#]+)/i);
  const pathPart = urlMatch?.[1]?.toLowerCase() ?? '';
  if (pathPart.endsWith('.woff2')) {
    return 'woff2';
  }
  if (pathPart.endsWith('.woff')) {
    return 'woff';
  }
  if (pathPart.endsWith('.ttf')) {
    return 'truetype';
  }
  return null;
}

/**
 * 在不手改图标生成物（src/assets/bk_icon_font/style.css）的前提下，
 * 重排 apigateway 图标字体的 @font-face 加载顺序并注入 font-display: swap：
 * 1. 按 woff2 -> woff -> truetype 排序，避免现代浏览器跳过 woff 而下载更大的 ttf
 * 2. 剔除过时的 svg / embedded-opentype (eot) 引用，避免构建产物输出冗余字体文件
 */
export function rewriteIconFontFace(css) {
  return css.replace(FONT_FACE_BLOCK_RE, (block) => {
    if (!APIGATEWAY_FAMILY_RE.test(block)) {
      return block;
    }

    let updated = block.replace(SRC_DECL_RE, (fullMatch, prefix, value, suffix) => {
      const candidates = [];
      let order = 0;

      for (const match of value.matchAll(FONT_ENTRY_RE)) {
        const entry = match[0].trim();
        const format = detectModernFormat(entry, match[1]);
        if (format !== null) {
          candidates.push({
            entry,
            priority: MODERN_FORMAT_PRIORITY[format],
            order: order++,
          });
        }
      }

      // 若上游生成格式发生不可预期变更导致未匹配到现代字体，保持原样避免破坏图标显示
      if (candidates.length === 0) {
        return fullMatch;
      }

      candidates.sort((a, b) => a.priority - b.priority || a.order - b.order);
      return `${prefix}${candidates.map(item => item.entry).join(',\n    ')}${suffix}`;
    });

    if (!FONT_DISPLAY_RE.test(updated)) {
      updated = updated.replace(/\}\s*$/, '  font-display: swap;\n}');
    }

    return updated;
  });
}

export function createIconFontOrderPlugin() {
  return {
    name: 'apigw-icon-font-order',
    // 需在 Vite 内置 CSS 资源解析前执行，避免 svg/eot 被收集进最终构建产物
    enforce: 'pre',
    transform(code, id) {
      const cleanId = id.split('?')[0].replace(/\\/g, '/');
      if (!cleanId.endsWith(ICON_FONT_STYLE_SUFFIX)) {
        return null;
      }

      const rewritten = rewriteIconFontFace(code);
      if (rewritten === code) {
        return null;
      }

      return {
        code: rewritten,
        map: null,
      };
    },
  };
}
