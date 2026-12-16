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

import type { IMCPServerWithUIState } from '@/types/mcp-server';
import type {
  IChangelog,
  IGatewayRef,
  IGatewaySkillDetail,
  IGatewaySkillListItem,
  IMarketSkillDetail,
  IMarketSkillListItem,
  ISkillApiRef,
  ISkillFile,
  SkillStatus,
  SkillType,
} from '@/services/types/skill';

export type {
  IChangelog,
  IGatewayRef,
  ISkillApiRef,
  ISkillFile,
  ISkillVersion,
  SkillStatus,
  SkillType,
} from '@/services/types/skill';

// 市场详情页统一使用的视图模型，屏蔽市场接口与网关接口、列表与详情的字段差异
export interface IMarketSkillView {
  skillId: string
  kind: SkillType
  status: SkillStatus
  title: string
  // 包内声明的 name，即下载包名与解压目录名
  name: string
  // 线上版本号
  version: string
  englishName: string | null
  description: string
  tags: string[]
  // 所属网关，内置 Skill 为 null
  gateway: IGatewayRef | null
  relatedGateways: IGatewayRef[]
  // 线上版本的发布信息
  publishedAt: string
  publishedBy: string
  changelog: IChangelog | null
  stage: string | null
  apis: ISkillApiRef[]
  versionCount: number
  downloadCount: number
  // 免登录下载地址，拼 npx 命令用；已归档时为 null
  publicDownloadUrl: string | null
  createdBy: string
  createdTime: string
  updatedBy: string
  updatedTime: string
  files: ISkillFile[]
}

export const isEnglishLocale = (locale: string) => locale.toLowerCase().startsWith('en');

// 网关接口返回中英文名原值，市场接口已按界面语言返回 display_name
export const getSkillDisplayName = (
  skill: {
    display_name: string
    display_name_en?: string | null
  },
  locale: string,
) => (
  isEnglishLocale(locale) && skill.display_name_en
    ? skill.display_name_en
    : skill.display_name
);

const normalizeApiGateway = (api: ISkillApiRef): IGatewayRef => ({
  name: api.gateway_name,
  display_name: api.gateway_name,
});

// 网关 Skill 的 ID 为 g_{网关名}_{name}，网关接口不返回所属网关时从中还原
export const getSkillGatewayName = (skill: {
  skill_id: string
  name: string
}) => {
  const suffix = `_${skill.name}`;
  return skill.skill_id.startsWith('g_') && skill.skill_id.endsWith(suffix)
    ? skill.skill_id.slice(2, -suffix.length)
    : '';
};

// 详情未返回 related_gateways 时，从线上版本调用的接口反推，至少能展示所属网关
const collectRelatedGateways = (
  skill: IMarketSkillDetail | IGatewaySkillDetail,
  apis: ISkillApiRef[],
  gateway: IGatewayRef | null,
): IGatewayRef[] => {
  if (skill.related_gateways?.length) {
    return skill.related_gateways;
  }
  const gatewayMap = new Map<string, IGatewayRef>();
  if (gateway) {
    gatewayMap.set(gateway.name, gateway);
  }
  apis.forEach((api) => {
    const gateway = gatewayMap.get(api.gateway_name);
    if (gateway) {
      return;
    }
    gatewayMap.set(api.gateway_name, normalizeApiGateway(api));
  });
  return [...gatewayMap.values()];
};

export const skillView = (
  skill: IMarketSkillListItem | IMarketSkillDetail | IGatewaySkillListItem | IGatewaySkillDetail,
  locale = 'zh-cn',
): IMarketSkillView => {
  const isDetail = 'current_version' in skill;
  const detail = isDetail ? (skill as IMarketSkillDetail | IGatewaySkillDetail) : null;
  const listItem = isDetail ? null : (skill as IMarketSkillListItem | IGatewaySkillListItem);
  const gatewayItem = skill as IGatewaySkillListItem;
  const currentVersion = detail?.current_version;
  const apis = detail?.apis ?? [];
  const gatewayName = getSkillGatewayName(skill);
  const gateway = (skill as IMarketSkillListItem).gateway
    ?? (gatewayName
      ? {
        name: gatewayName,
        display_name: gatewayName,
      }
      : null);

  return {
    skillId: skill.skill_id,
    kind: (skill as IMarketSkillListItem).type ?? 'gateway',
    status: gatewayItem.status ?? 'published',
    title: getSkillDisplayName(gatewayItem, locale) || skill.name,
    name: skill.name,
    version: currentVersion?.version ?? listItem?.version ?? '',
    englishName: gatewayItem.display_name_en ?? null,
    description: skill.description,
    tags: skill.tags || [],
    gateway,
    relatedGateways: detail
      ? collectRelatedGateways(detail, apis, gateway)
      : ((listItem as IMarketSkillListItem | null)?.related_gateways ?? []),
    publishedAt: currentVersion?.published_time ?? (listItem as IMarketSkillListItem | null)?.published_time ?? '',
    publishedBy: currentVersion?.published_by ?? '',
    changelog: currentVersion?.changelog ?? null,
    stage: detail?.stage ?? null,
    apis,
    versionCount: detail?.version_count ?? 0,
    downloadCount: skill.download_count || 0,
    publicDownloadUrl: detail?.public_download_url ?? null,
    createdBy: (detail as IGatewaySkillDetail)?.created_by ?? '',
    createdTime: (detail as IGatewaySkillDetail)?.created_time ?? '',
    updatedBy: gatewayItem.updated_by ?? '',
    updatedTime: gatewayItem.updated_time ?? '',
    files: [],
  };
};

// 将 Skill 转换为 McpServerCard 的视图模型，使两个市场复用同一张卡片组件。
// 差异部分（标题高亮、来源标签、网关数、下载等）通过卡片插槽覆盖。
export const skillToServerCard = (skill: IMarketSkillListItem, locale = 'zh-cn'): IMCPServerWithUIState => ({
  id: 0,
  title: getSkillDisplayName(skill, locale) || skill.name,
  name: `ID: ${skill.skill_id}`,
  description: skill.description,
  stage: {
    id: 0,
    name: '',
  },
  categories: (skill.tags || []).map((tag, index) => ({
    id: index,
    name: tag,
    display_name: tag,
  })),
  labels: [],
  resource_names: [],
  tool_names: [],
  tools_count: 0,
  prompts_count: 0,
  is_public: true,
  is_official: skill.type === 'platform',
  is_featured: skill.is_featured ?? false,
  status: 0,
  url: '',
  protocol_type: '',
  download_count: skill.download_count || 0,
  related_gateways: skill.related_gateways || [],
  // 卡片底部展示「发布于 x 前」，Skill 使用线上版本的发布时间
  updated_time: skill.published_time,
});
