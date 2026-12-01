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
import { getEnv } from '@/services/source/basic';

type EnvType = Awaited<ReturnType<typeof getEnv>>;

export const useEnv = defineStore('useEnv', {
  state: (): { env: EnvType } => ({
    env: {
      BK_ANALYSIS_SCRIPT_SRC: '',
      BK_APIGATEWAY_VERSION: '',
      BK_APISIX_DOC_URL: '',
      BK_APISIX_URL: '',
      BK_API_RESOURCE_URL_TMPL: '',
      BK_APP_CODE: '',
      BK_COMPONENT_API_URL: '',
      BK_DASHBOARD_COOKIE_DOMAIN: '',
      BK_DASHBOARD_CSRF_COOKIE_DOMAIN: '',
      BK_DASHBOARD_CSRF_COOKIE_NAME: '',
      BK_DASHBOARD_FE_URL: '',
      BK_DASHBOARD_URL: '',
      BK_DEFAULT_TEST_APP_CODE: '',
      BK_DOCS_URL_PREFIX: '',
      BK_LOGIN_URL: '',
      BK_PAAS_APP_REPO_URL_TMPL: '',
      PAAS_APP_CREATE_LINK: '',
      PAAS_DEVELOPER_CENTER_LINK: '',
      BK_SHARED_RES_URL: '',
      BK_USER_WEB_API_URL: '',
      CREATE_CHAT_API: '',
      EDITION: '',
      USE_BK_USER_WEB: false,
      BK_SDK_LANGUAGES: [],
      SEND_CHAT_API: '',
      BK_USER_PERSONAL_CENTER_LINK: '',
      CLI: {
        DETAIL_URL: '',
        USER_KEY: '',
        USER_KEY_EXPIRE_DAYS: 0,
        ACCESS_TOKEN_EXPIRE_DAYS: 0,
        BK_API_URL_TMPL: '',
        GIT_REPO_URL: '',
        NPM_INSTALL_CMD: '',
        SKILL_NPM_INSTALL_CMD: '',
        OVERVIEW: [],
      },
      HELPER: {
        name: '',
        href: '',
      },
      DOC_LINKS: {
        // 使用指南
        GUIDE: '',
        // “请求流水查询规则”
        QUERY_USE: '',
        // 蓝鲸用户认证
        USER_VERIFY: '',
        // API资源模板变量
        TEMPLATE_VARS: '',
        // 路由匹配规则
        ROUTE_MATCH_RULES: '',
        // 网关认证
        AUTH: '',
        // 个人token查看文档
        AUTH_PERSONAL_TOKEN: '',
        // Swagger说明文档
        SWAGGER: '',
        // 跨域资源共享(CORS)
        CORS: '',
        // 断路器
        BREAKER: '',
        // 频率控制
        RATELIMIT: '',
        // JWT
        JWT: '',
        // 用户类型
        USER_TYPE: '',
        // API网关错误码
        ERROR_CODE: '',
        // 组件频率控制
        COMPONENT_RATE_LIMIT: '',
        // 如何开发和发布组件
        COMPONENT_CREATE_API: '',
        // 文档导入详情
        IMPORT_RESOURCE_DOCS: '',
        // 实例类型
        INSTANCE_TYPE: '',
        // 调用API
        USER_API: '',
        // 升级到 1.13 的指引说明
        UPGRADE_TO_113_TIP: '',
        // mcp 权限申请指引
        MCP_SERVER_PERMISSION_APPLY: '',
        // 个人令牌
        PERSONAL_TOKEN: '',
        // 负载均衡帮助文档
        LOADBALANCE: '',
        PLUGIN_AI_PROXY: '',
        PLUGIN_AI_RATE_LIMITING: '',
        PLUGIN_API_BREAKER: '',
        PLUGIN_BK_ACCESS_TOKEN_SOURCE: '',
        PLUGIN_BK_CORS: '',
        PLUGIN_BK_HEADER_REWRITE: '',
        PLUGIN_BK_IP_RESTRICTION: '',
        PLUGIN_BK_MOCK: '',
        PLUGIN_BK_RATE_LIMIT: '',
        PLUGIN_BK_REQUEST_BODY_LIMIT: '',
        PLUGIN_BK_USERNAME_REQUIRED: '',
        PLUGIN_BK_USER_RESTRICTION: '',
        PLUGIN_FAULT_INJECTION: '',
        PLUGIN_PROXY_CACHE: '',
        PLUGIN_REDIRECT: '',
        PLUGIN_REQUEST_VALIDATION: '',
        PLUGIN_RESPONSE_REWRITE: '',
        PLUGIN_URI_BLOCKER: '',
        PLUGIN_BK_OAUTH2_PROTECTED_RESOURCE: '',
        PLUGIN_BK_OAUTH2_VERIFY: '',
        PLUGIN_BK_OAUTH2_AUDIENCE_VALIDATE: '',
        PLUGIN_BK_QUERY_STRING_REWRITE: '',
      },
    },
  }),
  getters: {
    userSelectorAPI: state => `${state.env.BK_COMPONENT_API_URL}/api/c/compapi/v2/usermanage/fs_list_users/`,
    tenantUserDisplayAPI: state => state.env.BK_USER_WEB_API_URL,
    // 是否使用 bk-user-web 查询/展示用户；由后端按版本、多租户、ESB 部署状态综合下发
    useBkUserWeb: state => !!state.env.USE_BK_USER_WEB,
  },
  actions: {
    /**
     * 查询环境变量信息
     */
    async fetchEnv() {
      const result = await getEnv();
      this.env = Object.assign(this.env, result ?? {});
      return this.env;
    },
  },
});
