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

import type { Ref } from 'vue';
import type { GlobalConfigProvider } from 'tdesign-vue-next';
import cnConfig from 'tdesign-vue-next/es/locale/zh_CN';
import type enConfig from 'tdesign-vue-next/es/locale/en_US';

type TDesignRawLocale = typeof cnConfig | typeof enConfig;
type TDesignEnLocaleLoader = () => Promise<{ default: typeof enConfig }>;

/** 将 TDesign 只读语言包拷贝为可传给 ConfigProvider 的可变对象 */
const normalizeTDesignLocaleConfig = (config: TDesignRawLocale): GlobalConfigProvider => ({
  ...config,
  datePicker: {
    ...config.datePicker,
    months: [...config.datePicker.months],
    weekdays: [...config.datePicker.weekdays],
    quarters: [...config.datePicker.quarters],
  },
  rate: {
    ...config.rate,
    rateText: [...config.rate.rateText],
  },
});

// ConfigProvider 内部已静态依赖 TDesign 默认中文包，同步复用不产生额外 chunk；
// 且切回中文时需显式传入完整中文包以覆盖 TDesign ConfigProvider 内部的就地 mergeWith 状态。
const zhLocaleConfig = normalizeTDesignLocaleConfig(cnConfig);

const enLocaleConfig = shallowRef<GlobalConfigProvider | null>(null);
let enLocalePromise: Promise<GlobalConfigProvider> | null = null;

const defaultEnLocaleLoader: TDesignEnLocaleLoader = () => import('tdesign-vue-next/es/locale/en_US');
let enLocaleLoader: TDesignEnLocaleLoader = defaultEnLocaleLoader;

/** 仅在英文界面下按需懒加载 TDesign 英文语言包，并发调用自动去重且加载失败可重试 */
export const loadTDesignEnLocale = (): Promise<GlobalConfigProvider> => {
  if (enLocaleConfig.value) {
    return Promise.resolve(enLocaleConfig.value);
  }
  if (!enLocalePromise) {
    enLocalePromise = enLocaleLoader()
      .then((mod) => {
        const normalized = normalizeTDesignLocaleConfig(mod.default);
        enLocaleConfig.value = normalized;
        return normalized;
      })
      .catch((error) => {
        enLocalePromise = null;
        throw error;
      });
  }
  return enLocalePromise;
};

/**
 * @internal 仅供单元测试重置模块级缓存状态与加载器
 */
export const resetTDesignLocaleCache = (customLoader?: TDesignEnLocaleLoader) => {
  enLocaleConfig.value = null;
  enLocalePromise = null;
  enLocaleLoader = customLoader ?? defaultEnLocaleLoader;
};

/** 按当前应用语言返回 TDesign 全局语言配置，默认中文不拉取英文包 */
export const useTDesignLocale = (localeRef: Readonly<Ref<string>>) => {
  watch(
    localeRef,
    (lang) => {
      if (lang === 'zh-cn') {
        return;
      }
      loadTDesignEnLocale().catch((error) => {
        // 加载失败时记录告警并回退默认中文语言包，下次切回英文时重新尝试加载
        console.warn('[ag-table] Failed to load TDesign en_US locale, falling back to zh_CN.', error);
      });
    },
    { immediate: true },
  );

  // 按当前语言实时派生配置：即使在途英文请求在切回中文后才返回，也只写入模块级缓存，不会覆盖中文展示
  const localeConfig = computed<GlobalConfigProvider>(() => (
    localeRef.value === 'zh-cn'
      ? zhLocaleConfig
      : (enLocaleConfig.value ?? zhLocaleConfig)
  ));

  return {
    localeConfig,
  };
};
