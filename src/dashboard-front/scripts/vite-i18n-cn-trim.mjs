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

export const CN_LOCALE_SUFFIX = '/src/locales/cn.json';
// vue-i18n 消息编译元字符（命名/位置插值、复数管道、链接消息与转义），
// 缺键回退时仅返回字面 key 而不触发编译，因此含这些字符的条目必须保留在词条字典中
export const I18N_MESSAGE_SYNTAX_RE = /[{}\\|@]/;

/**
 * 判断模块路径是否指向项目中文词条源文件 src/locales/cn.json。
 */
export function isCnLocaleModuleId(id) {
  const cleanId = id.split('?', 1)[0].replace(/\\/g, '/');
  if (cleanId.includes('/node_modules/')) {
    return false;
  }
  return cleanId.toLowerCase().endsWith(CN_LOCALE_SUFFIX);
}

/**
 * 判断 cn.json 顶层词条是否必须在生产构建产物中保留。
 *
 * @param {string} key 词条 key
 * @param {unknown} value 词条值
 * @param {Set<string>} nestedRootKeys 顶层嵌套对象键集合，用于规避点号 key 与嵌套路径冲突
 */
export function shouldKeepCnEntry(key, value, nestedRootKeys) {
  if (typeof value !== 'string') {
    return true;
  }
  if (!key || key !== value) {
    return true;
  }
  if (I18N_MESSAGE_SYNTAX_RE.test(value)) {
    return true;
  }
  // 若扁平 key 含点号且首段命中顶层嵌套对象，删除后 vue-i18n 会按点路径解析到嵌套对象，必须保留
  if (key.includes('.') && nestedRootKeys.has(key.split('.')[0])) {
    return true;
  }
  return false;
}

/**
 * 裁剪 cn.json 中“与 key 完全一致且不含消息语法”的纯文本条目：
 * 源码仍保留完整词条并与 en.json 逐行对齐，生产构建产物仅保留必须查表的词条，
 * 其余纯中文条目由 vue-i18n 缺键直接回退源 key，大幅缩减中文首屏语言包体积。
 */
export function trimIdentityCnLocaleMessages(messages) {
  const nestedRootKeys = new Set();
  for (const [key, value] of Object.entries(messages)) {
    if (typeof value !== 'string') {
      nestedRootKeys.add(key);
    }
  }

  const trimmed = {};
  for (const [key, value] of Object.entries(messages)) {
    if (shouldKeepCnEntry(key, value, nestedRootKeys)) {
      trimmed[key] = value;
    }
  }
  return trimmed;
}

/**
 * Vite 生产构建插件：在内置 JSON 转换前裁剪 src/locales/cn.json 的纯同键词条。
 */
export function createI18nCnTrimPlugin() {
  return {
    name: 'i18n-cn-trim',
    apply: 'build',
    enforce: 'pre',
    transform(code, id) {
      if (!isCnLocaleModuleId(id)) {
        return null;
      }
      const parsed = JSON.parse(code);
      const trimmed = trimIdentityCnLocaleMessages(parsed);
      return {
        code: JSON.stringify(trimmed),
        map: null,
      };
    },
  };
}
