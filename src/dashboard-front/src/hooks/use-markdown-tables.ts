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

import { type Ref, nextTick, onBeforeUnmount, onMounted, onUpdated } from 'vue';
import { type IMarkdownTableEnhancer, enhanceMarkdownTables } from '@/utils/markdown-table';

/**
 * 统一 Markdown 表格增强初始化与清理生命周期：
 * - 挂载与每次组件更新后（DOM 写入完成后）刷新表格结构，避免各接入点手写 nextTick 时序
 * - 根节点被替换时销毁旧增强器并绑定新根节点，根节点清空时自动销毁并隐藏 tooltip
 * - 组件卸载时销毁增强器，解除事件监听与全局 scroll/resize 监听
 */
export const useMarkdownTables = (rootRef: Ref<HTMLElement | null | undefined>) => {
  let enhancer: IMarkdownTableEnhancer | null = null;
  let boundRoot: HTMLElement | null = null;
  let refreshScheduled = false;

  const cleanup = () => {
    enhancer?.destroy();
    enhancer = null;
    boundRoot = null;
  };

  const sync = () => {
    const root = rootRef.value;
    if (!root) {
      cleanup();
      return;
    }
    if (root !== boundRoot) {
      cleanup();
      boundRoot = root;
      enhancer = enhanceMarkdownTables(root);
      return;
    }
    enhancer?.refresh();
  };

  const refresh = () => {
    if (refreshScheduled) return;
    refreshScheduled = true;
    nextTick(() => {
      refreshScheduled = false;
      sync();
    });
  };

  onMounted(refresh);
  onUpdated(refresh);
  onBeforeUnmount(cleanup);

  return { refresh };
};
