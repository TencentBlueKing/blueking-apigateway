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

import { createI18n } from 'vue-i18n';
import Cookie from 'js-cookie';

export type SupportedLocale = 'zh-cn' | 'en';
export interface ILocaleMessageMap {
  [key: string]: string | ILocaleMessageMap
}

// 蓝鲸体系下 blueking_language 可能是 EN / en-US 等变体，需先归一再与注册键匹配
export const normalizeLocale = (raw?: string): SupportedLocale => (
  (raw || '').trim().toLowerCase().startsWith('en') ? 'en' : 'zh-cn'
);

const importLocaleFile = async (target: SupportedLocale): Promise<ILocaleMessageMap> => (
  target === 'en'
    ? (await import('./en.json')).default
    : (await import('./cn.json')).default
);

/**
 * 按需加载指定语言词条，内置单次失败重试与安全降级兜底：
 * 避免瞬时网络抖动导致模块顶层 await 抛错阻断整站启动；降级为空字典时 vue-i18n 会回退展示中文源 key。
 */
export const loadLocaleMessages = async (
  target: SupportedLocale,
  loader: (locale: SupportedLocale) => Promise<ILocaleMessageMap> = importLocaleFile,
): Promise<ILocaleMessageMap> => {
  try {
    return await loader(target);
  }
  catch (firstError) {
    try {
      return await loader(target);
    }
    catch (retryError) {
      console.error(`[locales] Failed to load locale messages for "${target}", falling back to source keys.`, {
        firstError,
        retryError,
      });
      return {};
    }
  }
};

const cookieLocale = normalizeLocale(Cookie.get('blueking_language'));
// 按当前语言仅动态加载对应词条包，避免首屏同时打包并下载中英文两份完整词条；
// 使用模块顶层 await 保证依赖 @/locales 的路由、常量等模块顶层调用 t() 时词条已就绪。
const initialMessages = await loadLocaleMessages(cookieLocale);

const i18n = createI18n({
  legacy: false,
  locale: cookieLocale,
  // 切换语言走写 Cookie + 整页刷新，且 check:i18n 强制双语词条键集合完全同步；
  // 词条 key 本身即为中文原文，英文环境漏键展示字面量亦等价于中文兜底，
  // 因此将 fallbackLocale 与当前语言对齐，避免指向未加载的另一份语言包。
  fallbackLocale: cookieLocale,
  fallbackWarn: false,
  // 生产构建会裁剪 cn.json 中与 key 完全一致且不含插值/转义语法的纯文本条目，
  // 命中缺键时直接回退展示中文源 key；词条完整性由 pnpm check:i18n 静态门禁保证
  missingWarn: false,
  // 部分词条（如删除确认的 <code> 高亮）按设计包含 HTML，
  // 渲染处统一通过 v-bk-xss-html 过滤，这里关闭开发期的 HTML 提示
  warnHtmlMessage: false,
  messages: {
    [cookieLocale]: initialMessages,
  },
});

export const { t, locale } = i18n.global;

export default i18n;
