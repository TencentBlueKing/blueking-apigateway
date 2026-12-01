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

import type { RouteMeta } from 'vue-router';

interface IUseNavigationLayoutOptions {
  defaultCollapse?: boolean
  onRouteMetaChange?: (meta: RouteMeta) => void
}

// 左侧导航布局共用的菜单折叠、标题同步与跳转逻辑
export const useNavigationLayout = (options: IUseNavigationLayoutOptions = {}) => {
  const { defaultCollapse = true, onRouteMetaChange } = options;

  const route = useRoute();
  const router = useRouter();

  const collapse = ref(defaultCollapse);
  const activeMenuKey = ref('');
  const headerTitle = ref('');

  watch(
    () => route.meta,
    (meta) => {
      activeMenuKey.value = meta.matchRoute as string;
      headerTitle.value = meta.title as string;
      onRouteMetaChange?.(meta);
    },
    {
      immediate: true,
      deep: true,
    },
  );

  const handleCollapse = (value: boolean) => {
    collapse.value = !value;
  };

  const handleGoPage = (routeName: string) => {
    router.push({ name: routeName });
  };

  const handleBack = () => {
    router.back();
  };

  return {
    collapse,
    activeMenuKey,
    headerTitle,
    handleCollapse,
    handleGoPage,
    handleBack,
  };
};
