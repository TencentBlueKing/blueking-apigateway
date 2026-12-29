/*
 * TencentBlueKing is pleased to support the open source community by making
 * 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
 * Copyright (C) 2026 Tencent. All rights reserved.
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

import type {
  IMCPServerCreateInputSLZ,
  IMCPServerUpdateInputSLZ,
} from '@/services/types/gateway/mcp-server/server';
import type {
  IMCPFormData,
  IMCPServerCategory,
  IMCPServerPrompt,
  IMCPToolSelections,
} from '@/types/mcp-server';

/** MCP Server 创建/编辑抽屉提交所需的页面状态 */
export interface IMCPServerSubmitSource {
  formData: IMCPFormData
  toolSelections: readonly Pick<IMCPToolSelections, 'name' | 'tool_name'>[]
  promptSelections: readonly IMCPServerPrompt[]
  categoriesList: readonly IMCPServerCategory[]
  hiddenCategoriesList: readonly IMCPServerCategory[]
  isPromptEnabled: boolean
}

interface IMCPServerResourceConfig {
  resource_names: string[]
  tool_names: string[]
  category_ids: number[]
  prompts?: IMCPServerCreateInputSLZ['prompts']
}

/** 组装创建与编辑共用的资源、Prompt 与分类配置 */
const buildResourceConfig = (source: IMCPServerSubmitSource): IMCPServerResourceConfig => {
  const {
    formData,
    toolSelections,
    promptSelections,
    categoriesList,
    hiddenCategoriesList,
    isPromptEnabled,
  } = source;

  // 同一批 toolSelections 按索引生成，资源名与工具名顺序保持一致
  const resourceNames = toolSelections.map(item => item.name);
  const toolNames = toolSelections.map(item => item.tool_name ?? item.name);

  // 已选分类按名称映射为 ID，并保留接口返回但不在可视分类列表中的隐藏分类
  const visibleCategoryIds = categoriesList
    .filter(category => formData.categories.includes(category.name))
    .map(category => category.id);
  const categoryIds = Array.from(new Set([
    ...visibleCategoryIds,
    ...hiddenCategoriesList.map(category => category.id),
  ]));

  const config: IMCPServerResourceConfig = {
    resource_names: resourceNames,
    tool_names: toolNames,
    category_ids: categoryIds,
  };

  // 提示模板功能关闭时不提交 prompts，避免把未启用的选择带到后端
  if (isPromptEnabled) {
    config.prompts = [...promptSelections];
  }

  return config;
};

/** 构建创建 MCPServer 的提交体 */
export const buildMcpServerCreatePayload = (
  source: IMCPServerSubmitSource,
  serverName: string,
): IMCPServerCreateInputSLZ => {
  const { formData } = source;

  return {
    name: serverName,
    title: formData.title,
    description: formData.description,
    stage_id: formData.stage_id,
    is_public: formData.is_public,
    oauth2_public_client_enabled: formData.oauth2_public_client_enabled,
    oauth2_personal_client_enabled: formData.oauth2_personal_client_enabled,
    raw_response_enabled: formData.raw_response_enabled,
    permission_auto_approve_enabled: formData.permission_auto_approve_enabled,
    labels: formData.labels,
    protocol_type: formData.protocol_type,
    ...buildResourceConfig(source),
  };
};

/** 构建编辑 MCPServer 的提交体，仅包含 PATCH 接口允许变更的字段 */
export const buildMcpServerUpdatePayload = (
  source: IMCPServerSubmitSource,
): IMCPServerUpdateInputSLZ => {
  const { formData } = source;

  return {
    ...buildResourceConfig(source),
    title: formData.title,
    description: formData.description,
    is_public: formData.is_public,
    oauth2_public_client_enabled: formData.oauth2_public_client_enabled,
    oauth2_personal_client_enabled: formData.oauth2_personal_client_enabled,
    raw_response_enabled: formData.raw_response_enabled,
    permission_auto_approve_enabled: formData.permission_auto_approve_enabled,
    protocol_type: formData.protocol_type,
    labels: formData.labels,
  };
};
