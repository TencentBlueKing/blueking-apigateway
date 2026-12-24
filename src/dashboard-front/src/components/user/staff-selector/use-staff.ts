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

import { defineStore } from 'pinia';
import { unionBy } from 'lodash-es';
import { useEnv } from '@/stores/useEnv';

export const STAFF_JSONP_TIMEOUT = 15_000;

interface IStaffItem {
  id?: number | string
  english_name: string
  chinese_name: string
  username: string
  display_name: string
}

interface IStaffJsonpResponse {
  data: {
    results: IStaffItem[]
  }
  result: boolean
}

export const useStaff = defineStore('useStaff', {
  state: () => ({
    fetching: false,
    list: shallowRef<IStaffItem[]>([]),
  }),
  actions: {
    /**
     * 异步获取员工数据
     * @param name - 可选参数，员工姓名，用于模糊查询
     */
    async fetchStaffs(name?: string) {
      const envStore = useEnv();

      // 启用 bk-user-web 或未就绪组件 API 地址时不发起 ESB JSONP 请求，避免拼出相对路径 404
      if (this.fetching || envStore.useBkUserWeb || !envStore.env.BK_COMPONENT_API_URL?.trim()) {
        return;
      }

      this.fetching = true;
      const params: Record<string, string> = {
        app_code: 'bk-magicbox',
        page: '1',
        page_size: '200',
        callback: 'callbackStaff',
      };
      if (name) {
        params.fuzzy_lookups = name;
      }
      const scriptTag = document.createElement('script');
      scriptTag.setAttribute('type', 'text/javascript');
      scriptTag.setAttribute('src', `${envStore.userSelectorAPI}?${new URLSearchParams(params)}`);

      const headTag = document.getElementsByTagName('head')[0];
      const jsonpWindow = window as unknown as Record<string, ((payload: IStaffJsonpResponse) => void) | undefined>;

      let settled = false;
      let timeoutTimer: ReturnType<typeof setTimeout> | null = null;

      const callback = ({ data, result }: IStaffJsonpResponse) => {
        if (settled) return;
        if (result && Array.isArray(data?.results)) {
          this.list = unionBy(this.list, data.results, 'id');
        }
        cleanup();
      };

      const cleanup = () => {
        if (settled) return;
        settled = true;
        if (timeoutTimer !== null) {
          clearTimeout(timeoutTimer);
          timeoutTimer = null;
        }
        this.fetching = false;
        scriptTag.onload = null;
        scriptTag.onerror = null;
        if (scriptTag.parentNode === headTag) {
          headTag.removeChild(scriptTag);
        }
        if (jsonpWindow[params.callback] === callback) {
          delete jsonpWindow[params.callback];
        }
      };

      jsonpWindow[params.callback] = callback;
      // 脚本加载成功但未触发 JSONP 回调（如返回非 JSONP 内容或回调名不匹配）时同步收口
      scriptTag.onload = () => {
        if (!settled) {
          cleanup();
        }
      };
      scriptTag.onerror = cleanup;
      timeoutTimer = setTimeout(cleanup, STAFF_JSONP_TIMEOUT);
      headTag.appendChild(scriptTag);
    },
  },
});
