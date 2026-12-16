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

// Skill 市场 /backend/skill-marketplace/，登录即可调用
// 只返回使用中（published）的 Skill；已归档、所属网关停用、无权限时返回 404/403

import http from '@/services/http';
import type { ICountAndResults } from '@/services/types/utils.ts';
import type {
  IMarketSkillDetail,
  IMarketSkillListItem,
  ISkillCountsOutput,
  ISkillCountsQuery,
  ISkillFilesOutput,
  ISkillListQuery,
  ISkillTag,
  ISkillTagQuery,
  ISkillVersion,
} from '@/services/types/skill';

const path = '/skill-marketplace';

const skillPath = (skillId: string) => `${path}/skills/${encodeURIComponent(skillId)}/`;

// 指定版本统一放在路径里，不带 versions/{version}/ 就是线上版本
const versionPath = (skillId: string, suffix: string, version?: string) => (
  version
    ? `${skillPath(skillId)}versions/${encodeURIComponent(version)}/${suffix}`
    : `${skillPath(skillId)}${suffix}`
);

export const getSkillList = (params: ISkillListQuery = {}) =>
  http.get<ICountAndResults<IMarketSkillListItem>>(`${path}/skills/`, params);

export const getSkillCounts = (params: ISkillCountsQuery = {}) =>
  http.get<ISkillCountsOutput>(`${path}/skills/-/counts/`, params);

export const getSkillTags = (params: ISkillTagQuery = {}) =>
  http.get<ISkillTag[]>(`${path}/tags/`, params);

export const getSkillDetail = (skillId: string) =>
  http.get<IMarketSkillDetail>(skillPath(skillId), {}, { catchError: true });

export const getSkillVersions = (skillId: string) =>
  http.get<ISkillVersion[]>(`${skillPath(skillId)}versions/`);

export const getSkillFiles = (skillId: string, version?: string) =>
  http.get<ISkillFilesOutput>(versionPath(skillId, 'files/', version));

// 响应为二进制流，http 中间件会按 Content-Disposition 自动触发浏览器下载；
// 失败时响应体是 Blob 包着的 JSON，由调用方解析后提示
export const downloadSkill = (skillId: string, version?: string) =>
  http.get<void>(versionPath(skillId, 'download/', version), {}, {
    responseType: 'blob',
    catchError: true,
  });
