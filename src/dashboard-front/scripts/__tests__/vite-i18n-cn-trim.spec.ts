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
import { createI18n } from 'vue-i18n';
import { describe, expect, it, vi } from 'vitest';

import {
  createI18nCnTrimPlugin,
  isCnLocaleModuleId,
  trimIdentityCnLocaleMessages,
} from '../vite-i18n-cn-trim.mjs';

const ROOT_DIR = fileURLToPath(new URL('../../', import.meta.url));
const SRC_DIR = path.join(ROOT_DIR, 'src');
const CN_JSON_PATH = path.join(SRC_DIR, 'locales/cn.json');

// 全量扫描 src 源码与校验真实 cn.json 词条在并行调度、磁盘繁忙时耗时明显拉长，放宽单测超时避免误报
vi.setConfig({
  testTimeout: 30_000,
});

function collectSourceFiles(dir: string, out: string[] = []): string[] {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      if (['__tests__', 'assets', 'locales', 'node_modules'].includes(entry.name)) {
        continue;
      }
      collectSourceFiles(fullPath, out);
    }
    else if (/\.(vue|ts|tsx|js|jsx)$/.test(entry.name) && !/\.(test|spec|d)\.[tj]sx?$/.test(entry.name)) {
      out.push(fullPath);
    }
  }
  return out;
}

describe('scripts/vite-i18n-cn-trim', () => {
  it('精准识别 src/locales/cn.json，放行英文词条与第三方 JSON', () => {
    expect(isCnLocaleModuleId('/repo/src/locales/cn.json')).toBe(true);
    expect(isCnLocaleModuleId('C:\\repo\\src\\locales\\cn.json?import')).toBe(true);
    expect(isCnLocaleModuleId('/repo/src/locales/en.json')).toBe(false);
    expect(isCnLocaleModuleId('/repo/node_modules/pkg/src/locales/cn.json')).toBe(false);
    expect(isCnLocaleModuleId('/repo/package.json')).toBe(false);
  });

  it('裁剪纯文本同键词条，保留非同键、消息语法、嵌套对象、空键与点路径冲突键', () => {
    const input = {
      '网关设置': '网关设置',
      '普通.点号': '普通.点号',
      'schema说明': '说明',
      '共 {count} 条': '共 {count} 条',
      'API Gateway | 腾讯蓝鲸智云': 'API Gateway {\'|\'} 腾讯蓝鲸智云',
      '链接 @:网关设置': '链接 @:网关设置',
      '含反斜杠\\文本': '含反斜杠\\文本',
      '': '',
      'nested': {
        item: '嵌套项',
      },
      'nested.item': 'nested.item',
    };

    const trimmed = trimIdentityCnLocaleMessages(input);
    expect(Object.keys(trimmed)).toEqual([
      'schema说明',
      '共 {count} 条',
      'API Gateway | 腾讯蓝鲸智云',
      '链接 @:网关设置',
      '含反斜杠\\文本',
      '',
      'nested',
      'nested.item',
    ]);
  });

  it('插件仅在 build 阶段前置拦截 cn.json 并输出合法 JSON', () => {
    const plugin = createI18nCnTrimPlugin();
    expect(plugin.apply).toBe('build');
    expect(plugin.enforce).toBe('pre');

    const transformHook = typeof plugin.transform === 'function'
      ? plugin.transform
      : plugin.transform?.handler;

    const result = transformHook?.call(
      {} as never,
      JSON.stringify({
        确定: '确定',
        schema说明: '说明',
      }),
      'C:\\repo\\src\\locales\\cn.json',
      {} as never,
    );
    expect(result).toEqual({
      code: JSON.stringify({ schema说明: '说明' }),
      map: null,
    });

    expect(transformHook?.call(
      {} as never,
      JSON.stringify({ 确定: 'OK' }),
      'C:\\repo\\src\\locales\\en.json',
      {} as never,
    )).toBeNull();
  });

  it('对真实 cn.json 裁剪后与全量词条包在 vue-i18n 运行时输出完全一致', () => {
    const fullMessages = JSON.parse(fs.readFileSync(CN_JSON_PATH, 'utf8')) as Record<string, unknown>;
    const trimmedMessages = trimIdentityCnLocaleMessages(fullMessages);

    // 确认裁剪率显著（纯文本同键条目占 90% 以上）
    expect(Object.keys(trimmedMessages).length).toBeLessThan(Object.keys(fullMessages).length * 0.2);

    const fullI18n = createI18n({
      legacy: false,
      locale: 'zh-cn',
      fallbackLocale: 'zh-cn',
      fallbackWarn: false,
      missingWarn: false,
      warnHtmlMessage: false,
      messages: { 'zh-cn': fullMessages as Record<string, string> },
    });
    const trimmedI18n = createI18n({
      legacy: false,
      locale: 'zh-cn',
      fallbackLocale: 'zh-cn',
      fallbackWarn: false,
      missingWarn: false,
      warnHtmlMessage: false,
      messages: { 'zh-cn': trimmedMessages as Record<string, string> },
    });

    // 全量验证所有不含占位符的顶层字符串词条输出 100% 一致
    for (const [key, value] of Object.entries(fullMessages)) {
      if (typeof value !== 'string') {
        continue;
      }
      if (/\{[^'"]+\}/.test(value)) {
        continue;
      }
      expect(trimmedI18n.global.t(key), `词条 ${key} 裁剪前后不一致`).toBe(fullI18n.global.t(key));
    }

    // 抽检具名插值、键值不同与嵌套词条
    expect(trimmedI18n.global.t('由 {user} 于 {time} 发布', {
      user: 'admin',
      time: '2026-01-01',
    })).toBe(fullI18n.global.t('由 {user} 于 {time} 发布', {
      user: 'admin',
      time: '2026-01-01',
    }));
    expect(trimmedI18n.global.t('{count} 项信息变更', { count: 3 }))
      .toBe(fullI18n.global.t('{count} 项信息变更', { count: 3 }));
    expect(trimmedI18n.global.t('schema说明')).toBe('说明');
    expect(trimmedI18n.global.t('API Gateway | 腾讯蓝鲸智云'))
      .toBe(fullI18n.global.t('API Gateway | 腾讯蓝鲸智云'));

    const trafficLabel = fullMessages['bk-traffic-label'] as Record<string, string>;
    for (const subKey of Object.keys(trafficLabel)) {
      const pathKey = `bk-traffic-label.${subKey}`;
      expect(trimmedI18n.global.t(pathKey)).toBe(fullI18n.global.t(pathKey));
    }
  });

  it('源码中不存在依赖词条字典存在性的 te()/$te() 调用（保障裁剪假设成立）', () => {
    const teCalls: string[] = [];
    for (const filePath of collectSourceFiles(SRC_DIR)) {
      const content = fs.readFileSync(filePath, 'utf8');
      if (/(?:\b|i18n\.global\.)\$?te\s*\(/.test(content)) {
        teCalls.push(path.relative(ROOT_DIR, filePath).replace(/\\/g, '/'));
      }
    }
    expect(teCalls).toEqual([]);
  });
});
