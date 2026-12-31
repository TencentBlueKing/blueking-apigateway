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

// 按 src/main.ts 的生产级联顺序引入全局样式与重置表，真实还原布局与内边距计算
import '@/styles/index.scss';
import '@unocss/reset/tailwind-compat.css';
import { defineComponent, h, shallowRef } from 'vue';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { renderWithApp } from '@/components/__tests__/browser-render';
import type { IReleaseHistoryEventRetrieveOutput } from '@/services/types/gateway/release';

const { getReleaseEventsMock } = vi.hoisted(() => ({
  getReleaseEventsMock: vi.fn(),
}));

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '12' } }),
}));

vi.mock('@/services/source/gateway/release', () => ({
  getReleaseEvents: getReleaseEventsMock,
}));

import PublishEventSlider from '../Index.vue';

type IPublishEventSliderInstance = InstanceType<typeof PublishEventSlider>;

const formatEventTime = (offsetSeconds: number) => {
  const minutes = String(Math.floor(offsetSeconds / 60)).padStart(2, '0');
  const seconds = String(offsetSeconds % 60).padStart(2, '0');
  return `2026-12-31 10:${minutes}:${seconds}`;
};

const createLongEventResponse = (): IReleaseHistoryEventRetrieveOutput => {
  // 48 个步骤在 Windows / Linux 不同字体度量下均远超 820px，稳定触发左侧步骤栏内部滚动
  const stepCount = 48;
  return {
    id: 101,
    stage: {
      id: 1,
      name: 'prod',
    },
    resource_version_display: '2.0.0',
    status: 'success',
    created_time: '2026-12-31 10:00:00',
    created_by: 'admin',
    events_template: Array.from({ length: stepCount }, (_, idx) => ({
      name: `release_step_${idx + 1}`,
      description: `发布步骤 ${idx + 1}`,
      step: idx + 1,
    })),
    events: Array.from({ length: stepCount }, (_, idx) => ([
      {
        id: idx * 2 + 1,
        publish_id: 101,
        name: `release_step_${idx + 1}`,
        step: idx + 1,
        status: 'doing',
        created_time: formatEventTime(idx * 2),
        detail: {},
      },
      {
        id: idx * 2 + 2,
        publish_id: 101,
        name: `release_step_${idx + 1}`,
        step: idx + 1,
        status: 'success',
        created_time: formatEventTime(idx * 2 + 1),
        detail: {},
      },
    ])).flat(),
  } as unknown as IReleaseHistoryEventRetrieveOutput;
};

describe('PublishEventSlider 真实浏览器布局回归', () => {
  beforeEach(() => {
    getReleaseEventsMock.mockReset();
  });

  afterEach(() => {
    document.body.querySelectorAll('.bk-modal').forEach((el) => {
      el.remove();
    });
  });

  it('步骤与日志超长时外层抽屉不出现多余滚动条，且左右两栏各自独立滚动', async () => {
    const warnSpy = vi.spyOn(console, 'warn');
    getReleaseEventsMock.mockResolvedValue(createLongEventResponse());

    const sliderRef = shallowRef<IPublishEventSliderInstance | null>(null);
    const historyIdRef = shallowRef<number | undefined>(undefined);
    const Host = defineComponent({
      setup() {
        return () => h(PublishEventSlider, {
          ref: sliderRef,
          historyId: historyIdRef.value,
        });
      },
    });

    await renderWithApp(Host, {
      global: {
        stubs: { transition: false },
      },
    });
    sliderRef.value!.showSideslider();
    historyIdRef.value = 101;

    // AgCodeEditor 通过 defineAsyncComponent 异步加载 Monaco Editor，CI 并发冷启动可能超过默认的 1s 超时
    await vi.waitFor(() => {
      const sliderEl = document.body.querySelector<HTMLElement>('.publish-event-slider');
      const viewLines = sliderEl?.querySelector<HTMLElement>('.monaco-editor .view-lines');
      expect(sliderEl).not.toBeNull();
      expect(viewLines).not.toBeNull();
      expect((viewLines!.textContent ?? '').replace(/\u00a0/g, ' ')).toContain('release_step_1');
    }, { timeout: 10_000 });

    // 等待 BkModal 内部 useContentResize 的 100ms 延迟初始化定时器完成，并显式触发一次 resize 复测
    await new Promise<void>((resolve) => {
      setTimeout(resolve, 150);
    });
    window.dispatchEvent(new Event('resize'));
    await new Promise<void>((resolve) => {
      requestAnimationFrame(() => resolve());
    });

    const sliderEl = document.body.querySelector<HTMLElement>('.publish-event-slider')!;
    const modalBody = sliderEl.querySelector<HTMLElement>('.bk-modal-body')!;
    const modalContent = sliderEl.querySelector<HTMLElement>('.bk-modal-content')!;
    const logMain = sliderEl.querySelector<HTMLElement>('.log-details-main')!;
    const mainProcess = sliderEl.querySelector<HTMLElement>('.main-process')!;
    const editorBox = sliderEl.querySelector<HTMLElement>('.codemirror')!;
    const verticalScrollbar = sliderEl.querySelector<HTMLElement>('.monaco-editor .scrollbar.vertical')!;
    const verticalSlider = verticalScrollbar.querySelector<HTMLElement>('.slider')!;

    const modalContentStyle = window.getComputedStyle(modalContent);
    expect(modalContentStyle.overflowY).toBe('visible');
    expect(modalContentStyle.scrollbarGutter).toBe('auto');
    expect(modalContent.scrollHeight).toBeLessThanOrEqual(modalContent.clientHeight + 1);
    expect(modalBody.scrollHeight).toBeLessThanOrEqual(modalBody.clientHeight + 1);

    const logMainRect = logMain.getBoundingClientRect();
    expect(logMainRect.bottom).toBeLessThanOrEqual(window.innerHeight + 0.5);
    expect(editorBox.getBoundingClientRect().bottom).toBeLessThanOrEqual(window.innerHeight + 0.5);
    expect(mainProcess.scrollHeight).toBeGreaterThan(mainProcess.clientHeight);
    expect(verticalSlider.getBoundingClientRect().height)
      .toBeLessThan(verticalScrollbar.getBoundingClientRect().height);
    expect(warnSpy).not.toHaveBeenCalled();
  });
});
