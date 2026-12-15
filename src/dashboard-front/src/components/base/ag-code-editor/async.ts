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

import { defineAsyncComponent } from 'vue';
import type AgCodeEditor from './Index.vue';

/** AgCodeEditor 暴露给父组件的实例类型（纯类型导入，不触发静态打包 Monaco） */
export type AgCodeEditorInstance = InstanceType<typeof AgCodeEditor>;

/** 供抽屉、弹窗等按需展示场景使用的异步代码编辑器，避免静态拉入 Monaco Chunk */
export default defineAsyncComponent(async () => (await import('./Index.vue')).default);
