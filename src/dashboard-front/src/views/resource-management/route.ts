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
import type { RouteRecordRaw } from 'vue-router';
import { t } from '@/locales';

const route: RouteRecordRaw[] = [
  {
    path: 'resource',
    name: 'ResourceManagement',
    redirect: { name: 'ResourceSetting' },
    meta: {
      title: t('资源管理'),
      permission: 'resource',
    },
    children: [
      {
        path: 'setting',
        name: 'ResourceSetting',
        component: () => import('./settings/Index.vue'),
        meta: { title: t('资源配置') },
      },
      {
        path: 'edit/:resourceId',
        name: 'ResourceEdit',
        component: () => import('./settings/edit/Index.vue'),
        meta: {
          title: t('编辑资源'),
          standardTitle: t('编辑普通 API'),
          aiTitle: t('编辑模型代理 API'),
          matchRoute: 'ResourceSetting',
          showBackIcon: true,
          showPageName: true,
        },
      },
      {
        path: 'create',
        name: 'ResourceCreate',
        component: () => import('./settings/edit/Index.vue'),
        meta: {
          title: t('新建资源'),
          standardTitle: t('新建普通 API'),
          aiTitle: t('新建模型代理 API'),
          matchRoute: 'ResourceSetting',
          showBackIcon: true,
        },
      },
      {
        path: 'clone/:resourceId',
        name: 'ResourceClone',
        component: () => import('./settings/edit/Index.vue'),
        meta: {
          title: t('克隆资源'),
          standardTitle: t('克隆普通 API'),
          aiTitle: t('克隆模型代理 API'),
          matchRoute: 'ResourceSetting',
          showBackIcon: true,
        },
      },
      {
        path: 'import',
        name: 'ResourceImport',
        component: () => import('./settings/import/Index.vue'),
        meta: {
          title: t('导入资源配置'),
          matchRoute: 'ResourceSetting',
          topMenu: 'home',
          showBackIcon: true,
          hideHeaderBorder: true,
        },
      },
      {
        path: 'import-doc',
        name: 'ResourceImportDoc',
        component: () => import('./settings/import-doc/Index.vue'),
        meta: {
          title: t('导入资源文档'),
          matchRoute: 'ResourceSetting',
          topMenu: 'home',
          showBackIcon: true,
        },
      },
      {
        path: 'version',
        name: 'ResourceVersion',
        component: () => import('./versions/Index.vue'),
        meta: {
          title: t('资源版本'),
          hideHeaderBorder: true,
        },
      },
    ],
  },
];

export default function getResourceManagementRoutes() {
  return route;
}
