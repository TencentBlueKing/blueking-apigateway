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

import { createPinia } from 'pinia';
import { createMemoryHistory, createRouter } from 'vue-router';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getSkillDetail, getSkillFiles, getSkillVersions } from '@/services/source/gateway/skill';
import type { IGatewaySkillDetail, ISkillFilesOutput, ISkillVersion } from '@/services/types/skill';
import { useGateway } from '@/stores/useGateway';
import SkillDetail from '../Index.vue';

vi.mock('@/services/source/gateway/skill', () => ({
  downloadSkill: vi.fn(),
  getSkillDetail: vi.fn(),
  getSkillFiles: vi.fn(),
  getSkillVersions: vi.fn(),
  setCurrentVersion: vi.fn(),
  setSkillStatus: vi.fn(),
}));

vi.mock('@/views/mcp-server/skill/components/UploadSlider.vue', () => ({
  default: {
    name: 'UploadSlider',
    template: '<div data-test="upload-slider" />',
  },
}));

// 详情页只关心传入 MarketDetail 的 files 与版本加载态，用轻量桩替代真实页签内容
vi.mock('@/views/agent/components/MarketDetail.vue', () => ({
  default: {
    name: 'MarketDetail',
    props: ['skill', 'versions', 'versionsLoading', 'initialTab', 'canRollback', 'showKind', 'selectedVersion', 'filesLoading'],
    emits: ['version-change', 'download-version', 'download-zip', 'rollback', 'back-to-current'],
    template: `
      <div>
        <div data-test="file-paths">{{ (skill?.files ?? []).map((file) => file.path).join(",") }}</div>
        <div data-test="files-loading">{{ String(Boolean(filesLoading)) }}</div>
        <div data-test="selected-version">{{ selectedVersion }}</div>
      </div>
    `,
  },
}));

vi.mock('vue-i18n', async importOriginal => ({
  ...await importOriginal<typeof import('vue-i18n')>(),
  useI18n: () => ({
    t: (key: string) => key,
  }),
}));

enableAutoUnmount(afterEach);

const createDetail = (): IGatewaySkillDetail => ({
  skill_id: 'g_demo_demo-skill',
  name: 'demo-skill',
  display_name: 'Demo Skill',
  display_name_en: null,
  description: '演示 Skill',
  tags: [],
  status: 'published',
  current_version: {
    version: '1.0.2',
    is_current: true,
    changelog: null,
    published_by: 'admin',
    published_time: '',
  },
  stage: 'prod',
  apis: [],
  version_count: 2,
  download_url: '',
  public_download_url: null,
  download_count: 0,
  created_by: 'admin',
  created_time: '',
  updated_by: 'admin',
  updated_time: '',
});

const createVersions = (): ISkillVersion[] => ([
  {
    version: '1.0.2',
    is_current: true,
    changelog: null,
    published_by: 'admin',
    published_time: '',
  },
  {
    version: '1.0.1',
    is_current: false,
    changelog: null,
    published_by: 'admin',
    published_time: '',
  },
]);

const createFiles = (version: string, path: string): ISkillFilesOutput => ({
  name: 'demo-skill',
  version,
  files: [{
    path,
    content: '# demo',
  }],
});

interface IDeferred<T> {
  promise: Promise<T>
  resolve: (value: T) => void
  reject: (reason?: unknown) => void
}

const createDeferred = <T>(): IDeferred<T> => {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return {
    promise,
    resolve,
    reject,
  };
};

const pendingRequests = new Map<string, IDeferred<ISkillFilesOutput>>();

const mountSkillDetail = async () => {
  vi.mocked(getSkillDetail).mockResolvedValue(createDetail());
  vi.mocked(getSkillVersions).mockResolvedValue(createVersions());
  vi.mocked(getSkillFiles).mockImplementation((_gatewayId, _skillId, version) => {
    // 未指定版本时返回线上版本内容；指定版本时挂起，由用例控制返回顺序
    if (!version) return Promise.resolve(createFiles('1.0.2', 'current.md'));
    const deferred = createDeferred<ISkillFilesOutput>();
    pendingRequests.set(version, deferred);
    return deferred.promise;
  });

  const pinia = createPinia();
  useGateway(pinia).setApigwId(12);

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{
      path: '/:skillId',
      name: 'McpSkillDetail',
      component: { template: '<div />' },
    }],
  });
  await router.push('/g_demo_demo-skill');
  await router.isReady();

  const wrapper = mount(SkillDetail, {
    global: {
      plugins: [pinia, router],
      directives: { 'bk-tooltips': {} },
      stubs: {
        BkLoading: {
          props: ['loading'],
          template: '<div><slot /></div>',
        },
      },
    },
  });

  await flushPromises();

  return wrapper;
};

type ISkillDetailWrapper = Awaited<ReturnType<typeof mountSkillDetail>>;

const changeVersion = async (wrapper: ISkillDetailWrapper, version: string) => {
  wrapper.findComponent({ name: 'MarketDetail' }).vm.$emit('version-change', version);
  await flushPromises();
};

const getFilePaths = (wrapper: ISkillDetailWrapper) => wrapper.get('[data-test="file-paths"]').text();

describe('Skill 网关详情切换历史版本', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    pendingRequests.clear();
  });

  it('迟到的旧版本成功响应不覆盖新版本内容', async () => {
    const wrapper = await mountSkillDetail();
    expect(getFilePaths(wrapper)).toBe('current.md');
    expect(getSkillFiles).toHaveBeenLastCalledWith(12, 'g_demo_demo-skill', undefined);

    await changeVersion(wrapper, '1.0.1');
    await changeVersion(wrapper, '1.0.2');
    expect(getSkillFiles).toHaveBeenLastCalledWith(12, 'g_demo_demo-skill', '1.0.2');

    pendingRequests.get('1.0.2')!.resolve(createFiles('1.0.2', 'newer.md'));
    await flushPromises();
    expect(getFilePaths(wrapper)).toBe('newer.md');

    pendingRequests.get('1.0.1')!.resolve(createFiles('1.0.1', 'older.md'));
    await flushPromises();
    expect(getFilePaths(wrapper)).toBe('newer.md');
  });

  it('迟到的旧版本失败响应不清空新版本内容', async () => {
    const wrapper = await mountSkillDetail();

    await changeVersion(wrapper, '1.0.1');
    await changeVersion(wrapper, '1.0.3');

    pendingRequests.get('1.0.3')!.resolve(createFiles('1.0.3', 'selected.md'));
    await flushPromises();
    expect(getFilePaths(wrapper)).toBe('selected.md');

    pendingRequests.get('1.0.1')!.reject(new Error('旧版本请求失败'));
    await flushPromises();
    expect(getFilePaths(wrapper)).toBe('selected.md');
  });

  it('所选版本返回前不把旧版本内容当成新版本展示', async () => {
    const wrapper = await mountSkillDetail();
    expect(getFilePaths(wrapper)).toBe('current.md');

    wrapper.findComponent({ name: 'MarketDetail' }).vm.$emit('version-change', '1.0.1');
    await flushPromises();

    expect(getFilePaths(wrapper)).toBe('');
    expect(wrapper.get('[data-test="files-loading"]').text()).toBe('true');
    expect(wrapper.get('[data-test="selected-version"]').text()).toBe('1.0.1');

    pendingRequests.get('1.0.1')!.resolve(createFiles('1.0.1', 'older.md'));
    await flushPromises();
    expect(getFilePaths(wrapper)).toBe('older.md');
    expect(wrapper.get('[data-test="files-loading"]').text()).toBe('false');
  });

  it('回到线上版本时清空版本筛选并重新拉取线上版本内容', async () => {
    const wrapper = await mountSkillDetail();

    await changeVersion(wrapper, '1.0.1');
    pendingRequests.get('1.0.1')!.resolve(createFiles('1.0.1', 'older.md'));
    await flushPromises();
    expect(getFilePaths(wrapper)).toBe('older.md');

    wrapper.findComponent({ name: 'MarketDetail' }).vm.$emit('back-to-current');
    await flushPromises();

    expect(wrapper.get('[data-test="selected-version"]').text()).toBe('');
    expect(getFilePaths(wrapper)).toBe('current.md');
    expect(getSkillFiles).toHaveBeenLastCalledWith(12, 'g_demo_demo-skill', undefined);
  });
});
