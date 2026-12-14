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

import type { ITableColumn } from '@/components/base/ag-table';
import { RESOURCE_TYPE_LIST } from '@/constants';
import { METHOD_THEMES } from '@/enums';
import { useGateway } from '@/stores/useGateway';
import type { IAuthConfig, ILocalImportedResource } from '@/types/resource';
import {
  getAuthTypeLabel,
  getUserAuthMethodLabels,
  isResourcePermEffective,
  parseResourceAuthConfig,
} from '@/utils/auth-config';

type PreviewColumn = ITableColumn<ILocalImportedResource>;

type PreviewColumnOverride = Pick<PreviewColumn, 'title' | 'width' | 'ellipsis'>;

export interface IResourcePreviewColumnsOptions {
  /** 是否为 AI 网关；以 getter 传入以保持响应式 */
  isAiGateway: () => boolean
  /** 前后端路径列的固定宽度；未传时仅设置 minWidth */
  pathWidth?: number
  /** 认证方式列的表头、宽度与省略配置覆盖 */
  authConfig?: PreviewColumnOverride
  /** 是否公开列的表头、宽度与省略配置覆盖 */
  isPublic?: PreviewColumnOverride
}

const getResourceTypeData = (kind?: ILocalImportedResource['kind']) => {
  return RESOURCE_TYPE_LIST.find(item => item.value === kind);
};

export const useResourcePreviewColumns = (options: IResourcePreviewColumnsOptions) => {
  const { t } = useI18n();
  const gatewayStore = useGateway();

  const getAuthConfigText = (authConfig: IAuthConfig | string | null | undefined) => {
    const type = getAuthTypeLabel(authConfig, t, gatewayStore.isResourceAuthV2);
    if (!gatewayStore.isResourceAuthV2) return type;
    const methods = getUserAuthMethodLabels(authConfig, t);
    return methods.length ? `${type}（${methods.join('、')}）` : type;
  };

  const getPermRequiredText = (authConfig: Partial<IAuthConfig> | string | null | undefined) => {
    const auth = parseResourceAuthConfig(authConfig);
    if (!auth) return '--';
    return isResourcePermEffective(auth) ? t('是') : t('否');
  };

  // 未显式设置为 false 时按存量默认值「是」展示
  const getDefaultTrueFlagText = (flag: boolean | null | undefined) => (flag === false ? t('否') : t('是'));

  const pathSizing = options.pathWidth === undefined
    ? { minWidth: 160 }
    : {
      width: options.pathWidth,
      minWidth: 160,
    };

  const renderYesHighlightCell = (text: string) => (
    <span class={{ 'color-#ffb400': text === t('是') }}>
      {text}
    </span>
  );

  return computed<PreviewColumn[]>(() => {
    const isAiGateway = options.isAiGateway();
    const {
      title: authConfigTitle,
      width: authConfigWidth,
      ellipsis: authConfigEllipsis = true,
    } = options.authConfig ?? {};
    const {
      title: isPublicTitle,
      width: isPublicWidth,
      ellipsis: isPublicEllipsis = true,
    } = options.isPublic ?? {};

    return [
      {
        title: t('资源名称'),
        colKey: 'name',
        fixed: 'left',
        width: 160,
        minWidth: 160,
        ellipsis: true,
      },
      ...(isAiGateway
        ? [
          {
            title: t('资源类型'),
            colKey: 'kind',
            minWidth: 100,
            ellipsis: true,
            cell: (_h, { row }) => (
              <bk-tag theme={getResourceTypeData(row.kind)?.theme ?? 'default'}>
                {getResourceTypeData(row.kind)?.label ?? t('普通 API')}
              </bk-tag>
            ),
          },
        ] satisfies PreviewColumn[]
        : []),
      {
        title: authConfigTitle ?? t('认证方式'),
        colKey: 'auth_config',
        ...(authConfigWidth !== undefined ? { width: authConfigWidth } : {}),
        ellipsis: authConfigEllipsis,
        cell: (_h, { row }) => {
          const authText = getAuthConfigText(row?.auth_config);
          return (
            <span
              v-bk-tooltips={{
                content: authText,
                placement: 'top',
              }}
            >
              {authText}
            </span>
          );
        },
      },
      {
        title: t('校验应用权限'),
        colKey: 'resource_perm_required',
        ellipsis: true,
        cell: (_h, { row }) => renderYesHighlightCell(getPermRequiredText(row?.auth_config)),
      },
      {
        title: isPublicTitle ?? t('是否公开'),
        colKey: 'is_public',
        ...(isPublicWidth !== undefined ? { width: isPublicWidth } : {}),
        ellipsis: isPublicEllipsis,
        cell: (_h, { row }) => renderYesHighlightCell(getDefaultTrueFlagText(row.is_public)),
      },
      {
        title: t('允许申请权限'),
        colKey: 'allow_apply_permission',
        ellipsis: true,
        cell: (_h, { row }) => renderYesHighlightCell(getDefaultTrueFlagText(row.allow_apply_permission)),
      },
      {
        title: t('前端请求路径'),
        colKey: 'path',
        ...pathSizing,
        ellipsis: true,
        cell: (_h, { row }) => (
          <span>{row.match_subpath ? row.path_display : row.path}</span>
        ),
      },
      {
        title: t('前端请求方法'),
        colKey: 'method',
        cell: (_h, { row }) => (
          <bk-tag theme={row.method && METHOD_THEMES[row.method]}>
            {row.method}
          </bk-tag>
        ),
      },
      {
        title: isAiGateway ? t('后端/模型服务') : t('后端服务'),
        colKey: 'backend',
        ellipsis: true,
        cell: (_h, { row }) => row.backend?.name ?? 'default',
      },
      ...(!isAiGateway
        ? [
          {
            title: t('后端请求方法'),
            colKey: 'backend_method',
            cell: (_h, { row }) => {
              const method = row.backend?.config?.method ?? row.method;
              return <bk-tag theme={method && METHOD_THEMES[method]}>{method}</bk-tag>;
            },
          },
          {
            title: t('后端请求路径'),
            colKey: 'backend_path',
            ...pathSizing,
            ellipsis: true,
            cell: (_h, { row }) => (
              row.backend?.config?.path ?? row.backend?.path ?? row.path
            ),
          },
        ] satisfies PreviewColumn[]
        : []),
    ];
  });
};
