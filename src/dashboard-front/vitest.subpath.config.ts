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

import { URL, fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';

const rootDir = fileURLToPath(new URL('./', import.meta.url));

/**
 * 生产构建产物（dist/）子路径部署端到端基线测试专用配置：
 * - 与日常 unit / browser 组件测试隔离，仅在显式执行 `pnpm test:subpath` 时运行；
 * - 无需加载 Vue / Vite 插件，直接在 Node 环境下启动本地静态服并驱动无头 Chromium 验证真实构建产物。
 */
export default defineConfig({
  test: {
    root: rootDir,
    environment: 'node',
    include: ['scripts/e2e/**/*.spec.ts'],
    testTimeout: 45_000,
    hookTimeout: 30_000,
    fileParallelism: false,
  },
});
