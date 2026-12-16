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

import { type RouteMeta, isNavigationFailure } from 'vue-router';

interface IUseNavigationLayoutOptions {
  defaultCollapse?: boolean
  onRouteMetaChange?: (meta: RouteMeta) => void
  // 返回列表页时只允许透传目标页自己消费的 query，避免详情态参数污染筛选
  backRouteQueryKeys?: Record<string, readonly string[]>
}

export const getRouteParamNames = (path: string) => [
  ...new Set(Array.from(path.matchAll(/:([A-Za-z0-9_]+)/g), match => match[1])),
];

// 左侧导航布局共用的菜单折叠、标题同步与跳转逻辑
export const useNavigationLayout = (options: IUseNavigationLayoutOptions = {}) => {
  const { defaultCollapse = true, onRouteMetaChange, backRouteQueryKeys = {} } = options;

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

  const handleBack = async () => {
    const backRouteName = route.meta?.matchRoute;
    if (
      typeof backRouteName === 'string'
      && backRouteName !== route.name
      && router.hasRoute(backRouteName)
    ) {
      const currentRouteName = route.name;
      const targetRoute = router.getRoutes().find(record => record.name === backRouteName);
      // 仅透传目标路由实际声明的路径参数，避免 Vue Router 丢弃无效参数并告警
      const backParams = Object.fromEntries(
        (targetRoute ? getRouteParamNames(targetRoute.path) : [])
          .filter(key => route.params[key] !== undefined)
          .map(key => [key, route.params[key]]),
      );
      // 只透传目标列表页声明消费的 query，避免把详情态参数写进列表地址
      const backQuery = Object.fromEntries(
        (backRouteQueryKeys[backRouteName] || [])
          .filter(key => route.query[key] !== undefined)
          .map(key => [key, route.query[key]]),
      );
      try {
        const failure = await router.replace({
          name: backRouteName,
          params: backParams,
          query: backQuery,
        });
        if (!isNavigationFailure(failure) || route.name !== currentRouteName) {
          return;
        }
      }
      catch {
        if (route.name !== currentRouteName) {
          return;
        }
      }
    }
    // 导航失败、被守卫取消或没有匹配的列表路由时，回退浏览器历史保证返回按钮始终可用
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
