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

// 网关 Skill /backend/gateways/{gateway_id}/skills/，全部接口都要求网关管理员
// {skill_id} 只接受本网关的 g_{网关名}_ 前缀，否则返回 404

import http from '@/services/http';
import type { ICountAndResults } from '@/services/types/utils.ts';
import type {
  IGatewaySkillListQuery,
  IGatewaySkillTagQuery,
  ISkillBasicInfoInput,
  ISkillCheckInput,
  ISkillCheckOutput,
  ISkillPublishVersionInput,
  ISkillStatusInput,
  ISkillUploadInput,
  ISkillUploadOutput,
  ISkillVersionInput,
  ISkillVersionPayload,
} from '@/services/types/gateway/skill';
import type {
  IGatewaySkillDetail,
  IGatewaySkillListItem,
  ISkillFilesOutput,
  ISkillTag,
  ISkillVersion,
} from '@/services/types/skill';

const path = '/gateways';

const skillsPath = (gatewayId: number) => `${path}/${gatewayId}/skills/`;

const skillPath = (gatewayId: number, skillId: string) =>
  `${skillsPath(gatewayId)}${encodeURIComponent(skillId)}/`;

// 上传、发布新版本都使用 multipart/form-data；tags 重复传同名字段
const buildSkillForm = (data: ISkillVersionPayload) => {
  const form = new FormData();
  form.append('file', data.file);
  form.append('display_name', data.display_name);
  // 空字符串表示没有英文名
  form.append('display_name_en', data.display_name_en || '');
  form.append('description', data.description);
  data.tags.forEach(tag => form.append('tags', tag));
  form.append('version', data.version);
  if (data.overwrite) {
    form.append('overwrite', 'true');
  }
  return form;
};

export const getSkillList = (gatewayId: number, params: IGatewaySkillListQuery = {}) =>
  http.get<ICountAndResults<IGatewaySkillListItem>>(skillsPath(gatewayId), params);

export const getSkillTags = (gatewayId: number, params: IGatewaySkillTagQuery = {}) =>
  http.get<ISkillTag[]>(`${skillsPath(gatewayId)}-/tags/`, params);

export const checkSkill = (gatewayId: number, { file, skill_id }: ISkillCheckInput) => {
  const form = new FormData();
  form.append('file', file);
  if (skill_id !== undefined) {
    form.append('skill_id', skill_id);
  }
  return http.post<ISkillCheckOutput>(`${skillsPath(gatewayId)}-/check/`, form, { catchError: true });
};

// 新建 Skill，或作为本网关同名 Skill 的新版本；成功返回 201
export const uploadSkill = (gatewayId: number, data: ISkillUploadInput) =>
  http.post<ISkillUploadOutput>(skillsPath(gatewayId), buildSkillForm(data), { catchError: true });

// 更新侧滑选了文件时调用，发布新版本
export const publishSkillVersion = (gatewayId: number, skillId: string, data: ISkillPublishVersionInput) =>
  http.post<ISkillUploadOutput>(skillPath(gatewayId, skillId) + 'versions/', buildSkillForm(data), { catchError: true });

export const getSkillDetail = (gatewayId: number, skillId: string) =>
  http.get<IGatewaySkillDetail>(skillPath(gatewayId, skillId), {}, { catchError: true });

// 只改基本信息，不产生新版本；成功返回 204。当前更新交互要求重新上传 Skill 包，页面暂未使用
export const updateSkill = (gatewayId: number, skillId: string, data: ISkillBasicInfoInput) =>
  http.put<void>(skillPath(gatewayId, skillId), data, { catchError: true });

export const getSkillVersions = (gatewayId: number, skillId: string) =>
  http.get<ISkillVersion[]>(`${skillPath(gatewayId, skillId)}versions/`);

// 切换线上版本，成功返回 204
export const setCurrentVersion = (gatewayId: number, skillId: string, data: ISkillVersionInput) =>
  http.put<void>(`${skillPath(gatewayId, skillId)}current-version/`, data, { catchError: true });

export const getSkillFiles = (gatewayId: number, skillId: string, version?: string) =>
  http.get<ISkillFilesOutput>(
    version
      ? `${skillPath(gatewayId, skillId)}versions/${encodeURIComponent(version)}/files/`
      : `${skillPath(gatewayId, skillId)}files/`,
  );

// 已归档的也能下载；响应为二进制流，中间件统一触发下载
export const downloadSkill = (gatewayId: number, skillId: string, version?: string) =>
  http.get<void>(
    version
      ? `${skillPath(gatewayId, skillId)}versions/${encodeURIComponent(version)}/download/`
      : `${skillPath(gatewayId, skillId)}download/`,
    {},
    {
      responseType: 'blob',
      catchError: true,
    },
  );

// 归档、恢复，成功返回 204
export const setSkillStatus = (gatewayId: number, skillId: string, data: ISkillStatusInput) =>
  http.put<void>(`${skillPath(gatewayId, skillId)}status/`, data, { catchError: true });

// 只能删除已归档的 Skill，成功返回 204
export const deleteSkill = (gatewayId: number, skillId: string) =>
  http.delete<void>(skillPath(gatewayId, skillId), {}, { catchError: true });
