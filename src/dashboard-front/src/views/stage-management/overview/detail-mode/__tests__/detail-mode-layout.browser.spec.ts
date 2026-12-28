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

/* eslint-disable vue/one-component-per-file -- Browser tests use isolated component hosts. */

// 按 src/main.ts 的生产级联顺序引入全局样式与重置表，真实还原布局与内边距计算
import '@/styles/index.scss';
import '@unocss/reset/tailwind-compat.css';
import { defineComponent, h, reactive, ref } from 'vue';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import { AG_TABLE_CONTEXT_KEY } from '@/components/base/ag-table/context';
import { useEnv } from '@/stores/useEnv';
import { useGateway } from '@/stores/useGateway';
import { useStage } from '@/stores/useStage';

const {
  getLabelListMock,
  getPluginListDataMock,
  getPluginTagsMock,
  getScopeBindingPluginListMock,
  getStageDetailMock,
  getStageListMock,
  getStageVarsMock,
  getVersionDetailMock,
  routerPushMock,
} = vi.hoisted(() => ({
  getLabelListMock: vi.fn(),
  getPluginListDataMock: vi.fn(),
  getPluginTagsMock: vi.fn(),
  getScopeBindingPluginListMock: vi.fn(),
  getStageDetailMock: vi.fn(),
  getStageListMock: vi.fn(),
  getStageVarsMock: vi.fn(),
  getVersionDetailMock: vi.fn(),
  routerPushMock: vi.fn(),
}));

const routeState = reactive<{
  params: Record<string, string>
  path: string
  query: Record<string, string>
}>({
  params: { id: '1' },
  path: '/1/stage/overview',
  query: {},
});

vi.mock('vue-router', () => ({
  useRoute: () => routeState,
  useRouter: () => ({ push: routerPushMock }),
}));

vi.mock('@vueuse/router', () => ({
  useRouteParams: () => ref(1),
}));

vi.mock('@/services/source/gateway/stage', () => ({
  deleteStage: vi.fn(),
  getStageDetail: getStageDetailMock,
  getStageList: getStageListMock,
  getStageVars: getStageVarsMock,
  updateStageStatus: vi.fn(),
  updateStageVars: vi.fn(),
}));

vi.mock('@/services/source/gateway/label', () => ({
  getLabelList: getLabelListMock,
}));

vi.mock('@/services/source/gateway/resource-version', () => ({
  getVersionDetail: getVersionDetailMock,
}));

vi.mock('@/services/source/gateway/plugin', () => ({
  deletePluginConfig: vi.fn(),
  getPluginBindingsList: vi.fn(),
  getPluginConfig: vi.fn(),
  getPluginListData: getPluginListDataMock,
  getPluginTags: getPluginTagsMock,
  getScopeBindingPluginList: getScopeBindingPluginListMock,
}));

// 隐藏态侧滑抽屉不参与主视图几何布局，使用轻量占位避免加载无关编辑器与接口
vi.mock('../../components/CreateStage.vue', () => ({
  default: defineComponent({
    name: 'CreateStageStub',

    setup(_, { expose }) {
      expose({ handleShowSideslider: vi.fn() });
      return () => null;
    },
  }),
}));

vi.mock('../../components/ReleaseProgrammable.vue', () => ({
  default: defineComponent({
    name: 'ReleaseProgrammableStub',

    setup(_, { expose }) {
      expose({ showReleaseSideslider: vi.fn() });
      return () => null;
    },
  }),
}));

vi.mock('@/components/release/release-stage-slider/Index.vue', () => ({
  default: defineComponent({
    name: 'ReleaseStageSliderStub',

    setup(_, { expose }) {
      expose({ showReleaseSideslider: vi.fn() });
      return () => null;
    },
  }),
}));

vi.mock('../components/ResourceDetails.vue', () => ({
  default: defineComponent({
    name: 'ResourceDetailsStub',

    setup(_, { expose }) {
      expose({ showSideslider: vi.fn() });
      return () => null;
    },
  }),
}));

vi.mock('@/components/plugin/plugin-manage/config-editor/Index.vue', () => ({
  default: defineComponent({
    name: 'PluginConfigEditorStub',

    setup(_, { expose }) {
      expose({ clearValidate: vi.fn() });
      return () => null;
    },
  }),
}));

import DetailMode from '../Index.vue';
import PluginManage from '@/components/plugin/plugin-manage/Index.vue';

const STAGE_DETAIL = {
  id: 10,
  name: 'prod',
  description: '正式环境',
  description_en: 'prod stage',
  status: 1,
  created_time: '2026-12-10 10:00:00',
  release: {
    status: 'success',
    created_time: '2026-12-10 10:30:00',
    created_by: 'admin',
  },
  resource_version: {
    id: 101,
    version: '1.0.0',
    schema_version: '2.0',
  },
  publish_id: 1,
  publish_version: '1.0.0',
  publish_validate_msg: '',
  new_resource_version: '',
};

const createDetailModeHost = () => defineComponent({
  name: 'StageDetailModeLayoutHost',

  setup() {
    // 复现 layout/my-gateway（calc(100vh - 105px) => 920 - 105 = 815px）与 overview/Index.vue（padding: 20px 24px）的容器约束
    return () => h('div', {
      class: 'test-scroll-viewport',
      style: 'width: 1200px; height: 815px; overflow-y: auto; padding: 20px 24px; box-sizing: border-box;',
    }, [
      h(DetailMode, {
        stageId: 10,
        stageList: [STAGE_DETAIL],
        stageListVersion: 1,
      }),
    ]);
  },
});

const createResourceAsideHost = () => defineComponent({
  name: 'ResourceAsidePluginHost',

  setup() {
    // 复现 resource-management/settings 右侧面板：外层 .bk-tab-content padding: 0，.plugin-manage-panel padding: 16px 24px
    return () => h('div', {
      class: 'resource-aside-tab-content',
      style: 'width: 720px; padding: 0; box-sizing: border-box;',
    }, [
      h(PluginManage, {
        resourceId: 300,
        class: 'plugin-manage-panel',
        style: 'padding: 16px 24px; height: 600px; box-sizing: border-box;',
      }),
    ]);
  },
});

const findTabHeaderByText = (root: ParentNode, label: string) => (
  [...root.querySelectorAll<HTMLElement>('.bk-tab-header-item')].find(el => el.textContent?.trim() === label)
);

describe('环境概览详情模式页签对齐与滚动条浏览器回归', () => {
  beforeEach(() => {
    routeState.params = { id: '1' };
    routeState.path = '/1/stage/overview';
    routeState.query = {};
    localStorage.clear();

    getStageDetailMock.mockResolvedValue(STAGE_DETAIL);
    getStageListMock.mockResolvedValue([STAGE_DETAIL]);
    getLabelListMock.mockResolvedValue([]);
    getVersionDetailMock.mockResolvedValue({
      id: 101,
      version: '1.0.0',
      resources: [
        {
          id: 1001,
          name: 'get_users',
          method: 'GET',
          path: '/users/',
          is_public: true,
          gateway_label_ids: [],
          plugins: [],
          proxy: {
            backend: {
              id: 1,
              name: 'default',
            },
          },
          contexts: {
            resource_auth: {
              config: '{"auth_verified_required": true, "app_verified_required": true}',
            },
          },
        },
      ],
    });
    getScopeBindingPluginListMock.mockResolvedValue([
      {
        code: 'bk-request-body-limit',
        name: '限制请求体大小',
        config_id: 201,
        config: {
          max_body_size: 123,
        },
      },
    ]);
    getPluginListDataMock.mockResolvedValue({ results: [] });
    getPluginTagsMock.mockResolvedValue({ tags: [] });
    getStageVarsMock.mockResolvedValue({
      vars: {
        env_host: 'api.example.com',
      },
    });
  });

  it('3 个页签内容左缘统一对齐 20px（与页签标题齐平），插件管理页签头部高度正常且少量插件不触发多余滚动条', async () => {
    const { pinia, screen } = await renderWithApp(createDetailModeHost(), {
      global: {
        provide: {
          [AG_TABLE_CONTEXT_KEY as symbol]: {
            getNoticeHeight: () => 0,
          },
        },
      },
    });

    try {
      const gatewayStore = useGateway(pinia);
      gatewayStore.setApigwId(1);
      gatewayStore.setCurrentGateway({
        id: 1,
        name: 'demo-gateway',
        status: 1,
        kind: 0,
      });
      const envStore = useEnv(pinia);
      envStore.env.BK_API_RESOURCE_URL_TMPL = 'https://example.test/{api_name}/{stage_name}/{resource_path}';
      const stageStore = useStage(pinia);
      stageStore.curStageData = STAGE_DETAIL;

      const viewportEl = screen.container.querySelector<HTMLElement>('.test-scroll-viewport')!;
      const tabWrapperEl = screen.container.querySelector<HTMLElement>('.tab-wrapper')!;
      const tabContentEl = tabWrapperEl.querySelector<HTMLElement>('.bk-tab-content')!;

      // 等待 Tab 1「资源信息」加载完成，核对容器左内边距与搜索框/表格左缘齐平在 20px
      await vi.waitFor(() => {
        expect(tabContentEl.querySelector('.bk-input')).not.toBeNull();
        expect(tabContentEl.querySelector('.primary-table-wrapper')).not.toBeNull();
      });

      const tabWrapperRect = tabWrapperEl.getBoundingClientRect();
      const firstTabHeader = findTabHeaderByText(tabWrapperEl, '资源信息')!;
      const expectedLeft = tabWrapperRect.left + 20;

      expect(getComputedStyle(tabContentEl).paddingLeft).toBe('20px');
      expect(getComputedStyle(firstTabHeader).paddingLeft).toBe('20px');

      const resourceSearchRect = tabContentEl.querySelector<HTMLElement>('.bk-input')!.getBoundingClientRect();
      const resourceTableRect = tabContentEl.querySelector<HTMLElement>('.primary-table-wrapper')!.getBoundingClientRect();
      expect(Math.abs(resourceSearchRect.left - expectedLeft)).toBeLessThanOrEqual(1);
      expect(Math.abs(resourceTableRect.left - expectedLeft)).toBeLessThanOrEqual(1);

      // 切换至 Tab 2「插件管理」
      findTabHeaderByText(tabWrapperEl, '插件管理')!.click();

      await vi.waitFor(() => {
        expect(tabContentEl.querySelector('.binding-info .bk-alert')).not.toBeNull();
        expect(tabContentEl.querySelector('.binding-info .add-plugin-btn')).not.toBeNull();
        expect(tabContentEl.querySelector('.binding-plugins .bk-collapse-header')).not.toBeNull();
        expect(tabContentEl.querySelector('.binding-plugins .config-display-table')).not.toBeNull();
      });

      const bindingInfoEl = tabContentEl.querySelector<HTMLElement>('.binding-info')!;
      const alertEl = bindingInfoEl.querySelector<HTMLElement>('.bk-alert')!;
      const addBtnEl = bindingInfoEl.querySelector<HTMLElement>('.add-plugin-btn')!;
      const collapseHeaderEl = bindingInfoEl.querySelector<HTMLElement>('.bk-collapse-header')!;
      const collapseIconEl = bindingInfoEl.querySelector<HTMLElement>('.bk-collapse-icon')!;
      const collapseTitleEl = bindingInfoEl.querySelector<HTMLElement>('.bk-collapse-title')!;
      const pluginIconEl = collapseTitleEl.querySelector<HTMLElement>('.plugin-icon')!;
      const pluginIconUseEl = pluginIconEl.querySelector('use')!;
      const configTableEl = bindingInfoEl.querySelector<HTMLElement>('.config-display-table')!;
      const firstHeaderCellEl = configTableEl.querySelector<HTMLElement>('thead th:first-of-type')!;
      const firstBodyCellEl = configTableEl.querySelector<HTMLElement>('tbody td:first-child')!;

      const alertRect = alertEl.getBoundingClientRect();
      const addBtnRect = addBtnEl.getBoundingClientRect();
      const collapseHeaderRect = collapseHeaderEl.getBoundingClientRect();
      const collapseIconRect = collapseIconEl.getBoundingClientRect();
      const collapseTitleRect = collapseTitleEl.getBoundingClientRect();
      const pluginIconRect = pluginIconEl.getBoundingClientRect();
      const configTableRect = configTableEl.getBoundingClientRect();

      // 1. 提示条、添加按钮与折叠箭头左缘均对齐 20px 基准线
      expect(Math.abs(alertRect.left - expectedLeft)).toBeLessThanOrEqual(1);
      expect(Math.abs(addBtnRect.left - expectedLeft)).toBeLessThanOrEqual(1);
      expect(Math.abs(collapseIconRect.left - expectedLeft)).toBeLessThanOrEqual(1);

      // 2. 折叠头部仅清除水平 padding，仍保持 bkui 默认 46px 高度且图标完整居中于头部内
      const collapseHeaderStyle = getComputedStyle(collapseHeaderEl);
      expect(collapseHeaderStyle.paddingLeft).toBe('0px');
      expect(collapseHeaderStyle.paddingRight).toBe('0px');
      expect(collapseHeaderRect.height).toBeGreaterThanOrEqual(45);
      expect(collapseHeaderRect.height).toBeLessThanOrEqual(47);
      expect(collapseIconRect.top).toBeGreaterThanOrEqual(collapseHeaderRect.top);
      expect(collapseIconRect.bottom).toBeLessThanOrEqual(collapseHeaderRect.bottom);
      expect(pluginIconUseEl.getAttribute('xlink:href')).toBe('#icon-ag-plugin-bk-request-body-limit');
      expect(Math.abs(pluginIconRect.width - 20)).toBeLessThanOrEqual(1);
      expect(Math.abs(pluginIconRect.height - 20)).toBeLessThanOrEqual(1);
      expect(pluginIconRect.top).toBeGreaterThanOrEqual(collapseHeaderRect.top);
      expect(pluginIconRect.bottom).toBeLessThanOrEqual(collapseHeaderRect.bottom);

      // 3. 展开的参数表格左缘与折叠标题齐平、右缘与提示条齐平，且首列（键）左对齐
      expect(Math.abs(configTableRect.left - collapseTitleRect.left)).toBeLessThanOrEqual(1);
      expect(Math.abs(configTableRect.right - alertRect.right)).toBeLessThanOrEqual(1);
      expect(getComputedStyle(firstHeaderCellEl).textAlign).toBe('left');
      expect(getComputedStyle(firstBodyCellEl).textAlign).toBe('left');

      // 4. 移除 .binding-info 的 480px 最小高度后，单插件场景外层容器不触发多余垂直滚动条
      expect(getComputedStyle(bindingInfoEl).minHeight).toBe('0px');
      expect(viewportEl.scrollHeight).toBeLessThanOrEqual(viewportEl.clientHeight + 1);

      // 切换至 Tab 3「变量管理」
      findTabHeaderByText(tabWrapperEl, '变量管理')!.click();

      await vi.waitFor(() => {
        expect(tabContentEl.querySelector('.title')).not.toBeNull();
        expect(tabContentEl.querySelector('.variable-table')).not.toBeNull();
      });

      const varTitleRect = tabContentEl.querySelector<HTMLElement>('.title')!.getBoundingClientRect();
      const varTableRect = tabContentEl.querySelector<HTMLElement>('.variable-table')!.getBoundingClientRect();
      expect(Math.abs(varTitleRect.left - expectedLeft)).toBeLessThanOrEqual(1);
      expect(Math.abs(varTableRect.left - expectedLeft)).toBeLessThanOrEqual(1);
    }
    finally {
      await screen.unmount();
    }
  });

  it('资源配置侧边栏宿主下，PluginManage 接收外部 16px 24px 内边距后内容与页签边界精确对齐', async () => {
    routeState.path = '/1/resource/setting';

    const { pinia, screen } = await renderWithApp(createResourceAsideHost());

    try {
      const gatewayStore = useGateway(pinia);
      gatewayStore.setApigwId(1);
      gatewayStore.setCurrentGateway({
        id: 1,
        name: 'demo-gateway',
        status: 1,
        kind: 0,
      });

      await vi.waitFor(() => {
        expect(screen.container.querySelector('.binding-info .bk-alert')).not.toBeNull();
        expect(screen.container.querySelector('.binding-info .add-plugin-btn')).not.toBeNull();
      });

      const asideContentEl = screen.container.querySelector<HTMLElement>('.resource-aside-tab-content')!;
      const pluginRootEl = screen.container.querySelector<HTMLElement>('.plugin-container')!;
      const alertEl = screen.container.querySelector<HTMLElement>('.binding-info .bk-alert')!;
      const addBtnEl = screen.container.querySelector<HTMLElement>('.binding-info .add-plugin-btn')!;

      expect(pluginRootEl.classList.contains('plugin-manage-panel')).toBe(true);
      const asideRect = asideContentEl.getBoundingClientRect();
      const alertRect = alertEl.getBoundingClientRect();
      const addBtnRect = addBtnEl.getBoundingClientRect();
      expect(Math.abs(alertRect.top - (asideRect.top + 16))).toBeLessThanOrEqual(1);
      expect(Math.abs(alertRect.left - (asideRect.left + 24))).toBeLessThanOrEqual(1);
      expect(Math.abs(addBtnRect.left - (asideRect.left + 24))).toBeLessThanOrEqual(1);
    }
    finally {
      await screen.unmount();
    }
  });
});
