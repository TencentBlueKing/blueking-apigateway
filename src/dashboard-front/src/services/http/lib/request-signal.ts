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

let activeRequestSignal: AbortSignal | undefined;

/**
 * 获取当前同步调用栈绑定的请求中止信号（由 useAgRequest 等上层编排写入、http 底层按需读取）
 */
export const getActiveRequestSignal = (): AbortSignal | undefined => activeRequestSignal;

/**
 * 在指定 AbortSignal 上下文中同步执行回调，结束后恢复原上下文（支持嵌套调用与异常安全）
 */
export const runWithRequestSignal = <T>(signal: AbortSignal, fn: () => T): T => {
  const previousSignal = activeRequestSignal;
  activeRequestSignal = signal;
  try {
    return fn();
  }
  finally {
    activeRequestSignal = previousSignal;
  }
};
