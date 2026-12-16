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

import { enableAutoUnmount, mount } from '@vue/test-utils';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { IMarketSkillView, ISkillVersion } from '@/types/skill';
import MarketDetail from '../MarketDetail.vue';

vi.mock('vue-i18n', async importOriginal => ({
  ...await importOriginal<typeof import('vue-i18n')>(),
  useI18n: () => ({
    t: (key: string) => key,
  }),
}));

enableAutoUnmount(afterEach);

const createSkillView = (overrides: Partial<IMarketSkillView> = {}): IMarketSkillView => ({
  skillId: 'g_demo_demo-skill',
  kind: 'gateway',
  status: 'published',
  title: 'Demo Skill',
  name: 'demo-skill',
  version: '1.0.2',
  englishName: null,
  description: '演示 Skill',
  tags: [],
  gateway: null,
  relatedGateways: [],
  publishedAt: '',
  publishedBy: '',
  changelog: null,
  stage: null,
  apis: [],
  versionCount: 2,
  downloadCount: 0,
  publicDownloadUrl: null,
  createdBy: '',
  createdTime: '',
  updatedBy: '',
  updatedTime: '',
  files: [{
    path: 'SKILL.md',
    content: '# demo',
  }],
  ...overrides,
} as IMarketSkillView);

const createVersion = (version: string, isCurrent = false): ISkillVersion => ({
  version,
  is_current: isCurrent,
  changelog: null,
  published_by: 'admin',
  published_time: '',
});

const mountMarketDetail = (
  options: {
    initialTab?: 'files' | 'versions'
    selectedVersion?: string
  } = {},
) => mount(MarketDetail, {
  props: {
    skill: createSkillView(),
    versions: [createVersion('1.0.2', true), createVersion('1.0.1')],
    initialTab: options.initialTab ?? 'files',
    selectedVersion: options.selectedVersion ?? '',
  },
  global: {
    stubs: {
      BkResizeLayout: { template: '<div><slot name="aside" /><slot name="main" /></div>' },
      SkillBasicInfo: true,
      SkillGetGuide: {
        props: ['skill', 'viewingVersion'],
        emits: ['download-zip'],
        template: '<button data-test="guide-download" type="button" @click="$emit(\'download-zip\')">zip</button>',
      },
      SkillFiles: {
        props: ['skill', 'loading'],
        template: '<div data-test="skill-files" :data-loading="String(Boolean(loading))" />',
      },
      SkillVersionTable: {
        props: ['versions', 'selectedVersion'],
        emits: ['view', 'rollback', 'download'],
        template: `
          <div data-test="skill-versions" :data-selected-version="selectedVersion">
            <button data-test="view-version" type="button" @click="$emit('view', { version: '1.0.1', is_current: false })">v1.0.1</button>
            <button data-test="view-current" type="button" @click="$emit('view', { version: '1.0.2', is_current: true })">v1.0.2</button>
          </div>
        `,
      },
    },
  },
});

describe('MarketDetail 历史版本点击', () => {
  it('点击历史版本号后切回内容页签并抛出所选版本', async () => {
    const wrapper = mountMarketDetail({ initialTab: 'versions' });

    expect(wrapper.find('[data-test="skill-versions"]').exists()).toBe(true);
    expect(wrapper.find('[data-test="skill-files"]').exists()).toBe(false);

    await wrapper.get('[data-test="view-version"]').trigger('click');

    expect(wrapper.find('[data-test="skill-files"]').exists()).toBe(true);
    expect(wrapper.find('[data-test="skill-versions"]').exists()).toBe(false);
    expect(wrapper.emitted('version-change')).toEqual([['1.0.1']]);
  });

  it('默认停留在内容页签时不渲染历史版本表格', () => {
    const wrapper = mountMarketDetail();

    expect(wrapper.find('[data-test="skill-files"]').exists()).toBe(true);
    expect(wrapper.find('[data-test="skill-versions"]').exists()).toBe(false);
    expect(wrapper.emitted('version-change')).toBeUndefined();
  });
});

describe('MarketDetail 历史版本标识与安装区版本口径', () => {
  it('查看历史版本时展示版本标识，点击可回到线上版本', async () => {
    const wrapper = mountMarketDetail({ selectedVersion: '1.0.1' });

    expect(wrapper.get('.version-notice').text()).toContain('正在查看历史版本 v{version}');

    await wrapper.get('.version-back-btn').trigger('click');
    expect(wrapper.emitted('back-to-current')).toEqual([[]]);
  });

  it('查看线上版本时不展示版本标识', () => {
    const wrapper = mountMarketDetail();

    expect(wrapper.find('.version-notice').exists()).toBe(false);
  });

  it('历史版本列表能拿到正在查看的版本号，便于标出该版本', () => {
    const wrapper = mountMarketDetail({
      initialTab: 'versions',
      selectedVersion: '1.0.1',
    });

    expect(wrapper.get('[data-test="skill-versions"]').attributes('data-selected-version')).toBe('1.0.1');
  });

  it('把文件加载状态透传给内容区', () => {
    const wrapper = mountMarketDetail();

    expect(wrapper.get('[data-test="skill-files"]').attributes('data-loading')).toBe('false');
  });

  it('查看历史版本时下载 ZIP 包使用当前查看的版本', async () => {
    const historyWrapper = mountMarketDetail({ selectedVersion: '1.0.1' });

    await historyWrapper.get('[data-test="guide-download"]').trigger('click');
    expect(historyWrapper.emitted('download-version')).toEqual([['1.0.1']]);
    expect(historyWrapper.emitted('download-zip')).toBeUndefined();
  });

  it('查看线上版本时下载 ZIP 包仍走线上版本', async () => {
    const wrapper = mountMarketDetail();

    await wrapper.get('[data-test="guide-download"]').trigger('click');
    expect(wrapper.emitted('download-zip')).toEqual([[]]);
    expect(wrapper.emitted('download-version')).toBeUndefined();
  });
});

describe('MarketDetail 点击当前版本', () => {
  it('已在线上版本时点击当前版本不再重复请求文件', async () => {
    const wrapper = mountMarketDetail({ initialTab: 'versions' });

    await wrapper.get('[data-test="view-current"]').trigger('click');

    expect(wrapper.find('[data-test="skill-files"]').exists()).toBe(true);
    expect(wrapper.emitted('version-change')).toBeUndefined();
  });

  it('查看历史版本时点击当前版本回到线上版本', async () => {
    const wrapper = mountMarketDetail({
      initialTab: 'versions',
      selectedVersion: '1.0.1',
    });

    await wrapper.get('[data-test="view-current"]').trigger('click');

    expect(wrapper.emitted('version-change')).toEqual([['']]);
  });
});
