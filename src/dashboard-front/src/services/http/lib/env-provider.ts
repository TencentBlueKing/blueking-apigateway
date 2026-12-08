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

/**
 * 运行时环境配置读取钩子：
 * 通过依赖倒置解耦 services/http 与 stores/useEnv 的循环依赖，
 * 由应用启动入口（src/main.ts）或测试环境通过 registerHttpEnvProvider 注入读取器。
 */
export interface IHttpEnvConfig {
  BK_DASHBOARD_CSRF_COOKIE_NAME?: string
  BK_DASHBOARD_FE_URL?: string
}

type HttpEnvProvider = () => IHttpEnvConfig | undefined;

let envProvider: HttpEnvProvider = () => undefined;
let isEnvProviderRegistered = false;
let hasWarnedUnregistered = false;

export const registerHttpEnvProvider = (provider: HttpEnvProvider) => {
  envProvider = provider;
  isEnvProviderRegistered = true;
  hasWarnedUnregistered = false;
};

export const getHttpEnv = (): IHttpEnvConfig => {
  if (!isEnvProviderRegistered && import.meta.env.DEV && !hasWarnedUnregistered) {
    hasWarnedUnregistered = true;
    console.warn('[http/env-provider] 尚未通过 registerHttpEnvProvider 注册环境配置读取器，将回退到默认空配置。');
  }
  return envProvider() ?? {};
};
