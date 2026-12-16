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
import http from '@/services/http';
import type { ICreateChatInput, ICreateChatOutput, ISendChatInput } from '@/services/types/external/chat.ts';
import { useEnv } from '@/stores/useEnv';

// 拉群
export const createChat = (data: ICreateChatInput) => {
  const envStore = useEnv();
  return http.post<ICreateChatOutput>(envStore.env.CREATE_CHAT_API, data);
};

// 发消息
export const sendChat = (data: ISendChatInput) => {
  const envStore = useEnv();
  return http.post<unknown>(envStore.env.SEND_CHAT_API, data);
};
