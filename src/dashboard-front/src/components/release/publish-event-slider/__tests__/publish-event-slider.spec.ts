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

/* eslint-disable vue/one-component-per-file */
import { defineComponent, h } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import type { IReleaseHistoryEventRetrieveOutput } from '@/services/types/gateway/release';
import { useStage } from '@/stores/useStage';

const { getReleaseEventsMock } = vi.hoisted(() => ({
  getReleaseEventsMock: vi.fn(),
}));

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '12' } }),
}));

vi.mock('@/services/source/gateway/release', () => ({
  getReleaseEvents: getReleaseEventsMock,
}));

vi.mock('@/components/base/ag-code-editor/async', () => ({
  default: defineComponent({
    name: 'AgCodeEditorStub',

    props: {
      modelValue: {
        type: String,
        default: '',
      },

      readOnly: Boolean,
    },

    template: '<pre data-test="code-editor">{{ modelValue }}</pre>',
  }),
}));

import PublishEventSlider from '../Index.vue';

enableAutoUnmount(afterEach);

const createEventResponse = (
  status: 'doing' | 'success' | 'failure',
  stageName = 'prod',
): IReleaseHistoryEventRetrieveOutput => ({
  id: 101,
  stage: {
    id: 1,
    name: stageName,
  },
  resource_version_display: '1.0.0',
  status,
  created_time: '2026-12-30 10:00:00',
  created_by: 'admin',
  events: [
    {
      id: 1,
      publish_id: 101,
      name: 'validate_configuration',
      step: 1,
      status: status === 'doing' ? 'doing' : status,
      created_time: '2026-12-30 10:00:01',
      detail: {},
    },
  ],
  events_template: [
    {
      name: 'validate_configuration',
      description: '配置校验',
      step: 1,
    },
  ],
} as unknown as IReleaseHistoryEventRetrieveOutput);

const mountSlider = (historyId = 101) => {
  const pinia = createPinia();
  setActivePinia(pinia);

  const BkSidesliderStub = defineComponent({
    name: 'BkSidesliderStub',
    props: { isShow: Boolean },

    setup(props, { slots }) {
      return () => (props.isShow
        ? h('div', { 'data-test': 'slider' }, [slots.header?.(), slots.default?.()])
        : null);
    },
  });

  const wrapper = mount(PublishEventSlider, {
    props: { historyId },
    global: {
      plugins: [pinia, i18n],
      stubs: {
        BkSideslider: BkSidesliderStub,
        BkTag: { template: '<span data-test="status-tag"><slot /></span>' },
        Divider: { template: '<span />' },
        Timeline: { template: '<div data-test="timeline" />' },
      },
    },
  });

  return {
    wrapper,
    stageStore: useStage(),
  };
};

describe('components/release/publish-event-slider', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      value: 'visible',
    });
    getReleaseEventsMock.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('抽屉关闭时不请求；打开后 doing 状态按 2s 串行轮询，直到 success 自动停轮并派发 release-success', async () => {
    getReleaseEventsMock
      .mockResolvedValueOnce(createEventResponse('doing'))
      .mockResolvedValueOnce(createEventResponse('doing'))
      .mockResolvedValueOnce(createEventResponse('success'));

    const { wrapper, stageStore } = mountSlider(101);
    await flushPromises();
    expect(getReleaseEventsMock).not.toHaveBeenCalled();

    // 打开抽屉：立即拉取首次事件，doing 状态保持 2s 串行轮询
    (wrapper.vm as unknown as { showSideslider: () => void }).showSideslider();
    await flushPromises();

    expect(getReleaseEventsMock).toHaveBeenCalledTimes(1);
    expect(getReleaseEventsMock).toHaveBeenLastCalledWith(12, 101);
    expect(stageStore.isDoing).toBe(true);
    expect(wrapper.emitted('release-success')).toBeUndefined();

    // 2s 后进行第 2 次轮询，仍为 doing
    vi.advanceTimersByTime(2_000);
    await flushPromises();
    expect(getReleaseEventsMock).toHaveBeenCalledTimes(2);
    expect(stageStore.isDoing).toBe(true);

    // 再过 2s 后第 3 次返回 success：自动停止轮询并派发 release-success
    vi.advanceTimersByTime(2_000);
    await flushPromises();
    expect(getReleaseEventsMock).toHaveBeenCalledTimes(3);
    expect(stageStore.isDoing).toBe(false);
    expect(wrapper.emitted('release-success')).toHaveLength(1);

    // 停止后继续推进时间不再发起请求
    vi.advanceTimersByTime(10_000);
    await flushPromises();
    expect(getReleaseEventsMock).toHaveBeenCalledTimes(3);
  });

  it('进行中关闭抽屉自动停止轮询并派发 release-doing，快速切换 historyId 丢弃过期响应', async () => {
    let resolveStale!: (val: IReleaseHistoryEventRetrieveOutput) => void;
    let resolveFresh!: (val: IReleaseHistoryEventRetrieveOutput) => void;
    getReleaseEventsMock
      .mockImplementationOnce(() => new Promise((res) => {
        resolveStale = res;
      }))
      .mockImplementationOnce(() => new Promise((res) => {
        resolveFresh = res;
      }));

    const { wrapper } = mountSlider(101);
    (wrapper.vm as unknown as { showSideslider: () => void }).showSideslider();
    await flushPromises();
    expect(getReleaseEventsMock).toHaveBeenCalledWith(12, 101);

    // 快速切换到新的 historyId
    await wrapper.setProps({ historyId: 202 });
    await flushPromises();
    expect(getReleaseEventsMock).toHaveBeenCalledWith(12, 202);

    // 先返回新记录，再迟到返回旧记录：旧记录不得覆盖新记录的环境名
    resolveFresh(createEventResponse('doing', 'stag'));
    await flushPromises();
    expect(wrapper.text()).toContain('stag');

    resolveStale(createEventResponse('success', 'stale-prod'));
    await flushPromises();
    expect(wrapper.text()).toContain('stag');
    expect(wrapper.text()).not.toContain('stale-prod');
    expect(wrapper.emitted('release-success')).toBeUndefined();

    // doing 期间关闭抽屉：停止后续轮询并派发 release-doing
    wrapper.findComponent({ name: 'BkSidesliderStub' }).vm.$emit('update:isShow', false);
    await flushPromises();
    expect(wrapper.emitted('release-doing')).toHaveLength(1);

    vi.advanceTimersByTime(10_000);
    await flushPromises();
    expect(getReleaseEventsMock).toHaveBeenCalledTimes(2);
  });

  it('首包即 success 时不抖动 doing 且正常派发 release-success；重开同一已成功记录不再重复派发，切新记录后正常派发', async () => {
    getReleaseEventsMock
      .mockResolvedValueOnce(createEventResponse('success', 'prod'))
      .mockResolvedValueOnce(createEventResponse('success', 'prod'))
      .mockResolvedValueOnce(createEventResponse('success', 'stag'));

    const { wrapper, stageStore } = mountSlider(101);
    const setDoingSpy = vi.spyOn(stageStore, 'setDoing');

    // 快速发布：首包直接返回 success，只置 doing=false（不先置 true 抖动），并派发一次 release-success
    (wrapper.vm as unknown as { showSideslider: () => void }).showSideslider();
    await flushPromises();
    expect(setDoingSpy).toHaveBeenCalledExactlyOnceWith(false);
    expect(wrapper.emitted('release-success')).toHaveLength(1);

    // 关闭抽屉（沿用原有逻辑在关闭时派发一次）后再重开同一 historyId=101：拉取后不再重复派发 release-success
    wrapper.findComponent({ name: 'BkSidesliderStub' }).vm.$emit('update:isShow', false);
    await flushPromises();
    expect(wrapper.emitted('release-success')).toHaveLength(2);

    (wrapper.vm as unknown as { showSideslider: () => void }).showSideslider();
    await flushPromises();
    expect(getReleaseEventsMock).toHaveBeenCalledTimes(2);
    expect(wrapper.emitted('release-success')).toHaveLength(2);

    // 切换到新的 historyId=202 并返回 success：正常派发 release-success
    await wrapper.setProps({ historyId: 202 });
    await flushPromises();
    expect(getReleaseEventsMock).toHaveBeenCalledTimes(3);
    expect(wrapper.emitted('release-success')).toHaveLength(3);
  });
});
