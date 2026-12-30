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

import type { App, Directive } from 'vue';
import { bkTooltips } from 'bkui-vue';
// bkui-vue/lib/directives/index.js 漏引了 tooltips.less（.bk-popper.dark 的深色边框规则），按需样式下需显式补齐
import 'bkui-vue/lib/directives/tooltips.css';
import overflowTips from './overflow-tips';

const directives: Record<string, Directive> = {
  // 常规提示气泡
  bkTooltips,
  // 文本溢出提示气泡
  overflowTips,
};

export default {
  install(app: App) {
    Object.keys(directives).forEach((key) => {
      app.directive(key, directives[key]);
    });
  },
};
