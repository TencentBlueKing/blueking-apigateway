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
import type { IEventResponse, IPaasEventInstance } from '@/types/programmable';

const { getDeployEventsMock, getFinishedDeployEventsMock, routerReplaceMock } = vi.hoisted(() => ({
  getDeployEventsMock: vi.fn(),
  getFinishedDeployEventsMock: vi.fn(),
  routerReplaceMock: vi.fn(),
}));

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '42' } }),
  useRouter: () => ({ replace: routerReplaceMock }),
}));

vi.mock('@/services/source/gateway/programmable', () => ({
  getDeployEvents: getDeployEventsMock,
  getFinishedDeployEvents: getFinishedDeployEventsMock,
  getProgrammableStageDetail: vi.fn(),
}));

import ReleaseProgrammableEvent from '../ReleaseProgrammableEvent.vue';

type IReleaseProgrammableEventInstance = InstanceType<typeof ReleaseProgrammableEvent>;

const createManyPaasInstances = (status: 'successful' | 'failed'): IPaasEventInstance[] => Array.from(
  { length: 6 },
  (_, phaseIdx) => ({
    display_name: `阶段 ${phaseIdx + 1}`,
    type: `phase_${phaseIdx + 1}`,
    uuid: `phase-uuid-${phaseIdx + 1}`,
    status: phaseIdx === 1 && status === 'failed' ? 'failed' : 'successful',
    start_time: '2026-12-31 09:24:15',
    complete_time: '2026-12-31 09:24:25',
    display_blocks: null,
    steps: Array.from({ length: 5 }, (_, stepIdx) => ({
      name: `step_${phaseIdx}_${stepIdx}`,
      display_name: `步骤 ${phaseIdx + 1}-${stepIdx + 1}`,
      status: phaseIdx === 1 && stepIdx === 4 && status === 'failed' ? 'failed' : 'successful',
      start_time: '2026-12-31 09:24:15',
      complete_time: '2026-12-31 09:24:17',
      skipped: false,
      uuid: `step-uuid-${phaseIdx}-${stepIdx}`,
    })),
  }),
);

const createDeployEventResponse = (status: 'success' | 'failure'): IEventResponse => ({
  stage: {
    id: 7,
    name: 'stag',
  },
  resource_version_display: '1.0.1+stag',
  created_by: 'admin',
  source: 'version_publish',
  status,
  events_template: Array.from({ length: 6 }, (_, idx) => ({
    name: `gateway_step_${idx + 1}`,
    description: `网关发布步骤 ${idx + 1}`,
    step: idx + 1,
  })),
  events: Array.from({ length: 6 }, (_, idx) => ([
    {
      id: idx * 2 + 1,
      publish_id: 100,
      name: `gateway_step_${idx + 1}`,
      step: idx + 1,
      status: 'doing',
      created_time: `2026-12-31 09:25:${String(idx * 2).padStart(2, '0')}`,
      detail: {},
    },
    {
      id: idx * 2 + 2,
      publish_id: 100,
      name: `gateway_step_${idx + 1}`,
      step: idx + 1,
      status: status === 'failure' && idx === 5 ? 'failure' : 'success',
      created_time: `2026-12-31 09:25:${String(idx * 2 + 1).padStart(2, '0')}`,
      detail: status === 'failure' && idx === 5 ? { err_msg: 'build failed' } : {},
    },
  ])).flat(),
  paas_deploy_info: {
    deploy_result: {
      status: status === 'failure' ? 'failed' : 'successful',
      logs: '',
      log: '',
      err_detail: '',
    },
    events_instance: createManyPaasInstances(status === 'failure' ? 'failed' : 'successful'),
    events: Array.from({ length: 60 }, (_, idx) => ({
      id: idx + 1,
      event: 'msg',
      data: JSON.stringify({
        line: `0 info | 09:24:15.${String(idx).padStart(3, '0')} | build log line ${idx + 1} with detailed output\n`,
      }),
    })),
  },
}) as unknown as IEventResponse;

describe('ReleaseProgrammableEvent 真实浏览器布局与按钮样式回归', () => {
  let lateStyleEl: HTMLStyleElement | null = null;

  beforeEach(() => {
    getDeployEventsMock.mockReset();
    getFinishedDeployEventsMock.mockReset();
    routerReplaceMock.mockReset();
  });

  afterEach(() => {
    lateStyleEl?.remove();
    lateStyleEl = null;
    document.body.querySelectorAll('.bk-modal').forEach((el) => {
      el.remove();
    });
  });

  const injectLateBkButtonStyle = () => {
    // 复现生产中异步加载 bkui-vue/lib/table/table.less 时，内联的 .bk-button(32px/14px) 后置注入到 head 的级联顺序
    lateStyleEl = document.createElement('style');
    lateStyleEl.dataset.test = 'late-bk-button-override';
    lateStyleEl.textContent = '.bk-button { height: 32px; font-size: 14px; }';
    document.head.appendChild(lateStyleEl);
  };

  const mountSlider = async (status: 'success' | 'failure') => {
    const sliderRef = shallowRef<IReleaseProgrammableEventInstance | null>(null);
    const Host = defineComponent({
      setup() {
        return () => h(ReleaseProgrammableEvent, {
          ref: sliderRef,
          deployId: 'deploy-001',
          history: { status } as IEventResponse,
        });
      },
    });

    await renderWithApp(Host, {
      global: {
        stubs: { transition: false },
      },
    });
    injectLateBkButtonStyle();
    sliderRef.value!.showSideslider();

    // AgCodeEditor 通过 defineAsyncComponent 异步加载 Monaco Editor，CI 并发冷启动可能超过默认的 1s 超时
    await vi.waitFor(() => {
      const sliderEl = document.body.querySelector<HTMLElement>('.release-programmable-event-slider');
      const viewLines = sliderEl?.querySelector<HTMLElement>('.monaco-editor .view-lines');
      expect(sliderEl).not.toBeNull();
      expect(viewLines).not.toBeNull();
      expect((viewLines!.textContent ?? '').replace(/\u00a0/g, ' ')).toContain('build log line ');
    }, { timeout: 10_000 });

    // 等待 BkModal 内部 useContentResize 的 100ms 延迟初始化定时器完成，并显式触发一次 resize 复测
    await new Promise<void>((resolve) => {
      setTimeout(resolve, 150);
    });
    window.dispatchEvent(new Event('resize'));
    await new Promise<void>((resolve) => {
      requestAnimationFrame(() => resolve());
    });

    return {
      sliderRef,
      sliderEl: document.body.querySelector<HTMLElement>('.release-programmable-event-slider')!,
    };
  };

  it('发布失败分支：外层抽屉不出现多余滚动条，失败重试按钮维持 26px/12px，且双栏在视口内各自独立滚动', async () => {
    const warnSpy = vi.spyOn(console, 'warn');
    getDeployEventsMock.mockResolvedValue(createDeployEventResponse('failure'));

    const { sliderEl } = await mountSlider('failure');

    const modalBody = sliderEl.querySelector<HTMLElement>('.bk-modal-body')!;
    const modalContent = sliderEl.querySelector<HTMLElement>('.bk-modal-content')!;
    const logMain = sliderEl.querySelector<HTMLElement>('.log-details-main')!;
    const mainProcess = sliderEl.querySelector<HTMLElement>('.main-process')!;
    const verticalScrollbar = sliderEl.querySelector<HTMLElement>('.monaco-editor .scrollbar.vertical')!;
    const verticalSlider = verticalScrollbar.querySelector<HTMLElement>('.slider')!;
    const retryBtn = [...sliderEl.querySelectorAll<HTMLButtonElement>('.deploy-status-alert-wrapper button')]
      .find(btn => btn.textContent?.includes('失败重试'));

    // 1. 失败重试按钮采用 size="small"（.bk-button.bk-button-small），即使后置注入 .bk-button 也不被覆盖为 32px
    expect(retryBtn).not.toBeUndefined();
    expect(retryBtn!.classList.contains('bk-button-small')).toBe(true);
    const retryBtnStyle = window.getComputedStyle(retryBtn!);
    expect(retryBtnStyle.height).toBe('26px');
    expect(retryBtnStyle.fontSize).toBe('12px');

    // 2. 外层 .bk-modal-content 与 .bk-modal-body 均无纵向溢出与外层滚动条
    const modalContentStyle = window.getComputedStyle(modalContent);
    expect(modalContentStyle.overflowY).toBe('visible');
    expect(modalContentStyle.scrollbarGutter).toBe('auto');
    expect(modalContent.scrollHeight).toBeLessThanOrEqual(modalContent.clientHeight + 1);
    expect(modalBody.scrollHeight).toBeLessThanOrEqual(modalBody.clientHeight + 1);

    // 3. 主内容区完整收敛在视口内并保留底部内边距，且左右两栏各自具备内部滚动能力
    const logMainRect = logMain.getBoundingClientRect();
    const editorRect = sliderEl.querySelector<HTMLElement>('.codemirror')!.getBoundingClientRect();
    expect(logMainRect.bottom).toBeLessThanOrEqual(window.innerHeight + 0.5);
    expect(window.innerHeight - editorRect.bottom).toBeGreaterThanOrEqual(15);
    expect(mainProcess.scrollHeight).toBeGreaterThan(mainProcess.clientHeight);
    expect(verticalSlider.getBoundingClientRect().height)
      .toBeLessThan(verticalScrollbar.getBoundingClientRect().height);
    expect(warnSpy).not.toHaveBeenCalled();
  });

  it('发布成功分支：去调试按钮维持 26px/12px，外层抽屉无多余滚动条，且关闭抽屉不触发额外请求或告警', async () => {
    const warnSpy = vi.spyOn(console, 'warn');
    getDeployEventsMock.mockResolvedValue(createDeployEventResponse('success'));

    const { sliderEl } = await mountSlider('success');

    const modalContent = sliderEl.querySelector<HTMLElement>('.bk-modal-content')!;
    const debugBtn = [...sliderEl.querySelectorAll<HTMLButtonElement>('.deploy-status-alert-wrapper button')]
      .find(btn => btn.textContent?.includes('去调试'));

    expect(debugBtn).not.toBeUndefined();
    expect(debugBtn!.classList.contains('bk-button-small')).toBe(true);
    const debugBtnStyle = window.getComputedStyle(debugBtn!);
    expect(debugBtnStyle.height).toBe('26px');
    expect(debugBtnStyle.fontSize).toBe('12px');

    const modalContentStyle = window.getComputedStyle(modalContent);
    expect(modalContentStyle.overflowY).toBe('visible');
    expect(modalContentStyle.scrollbarGutter).toBe('auto');
    expect(modalContent.scrollHeight).toBeLessThanOrEqual(modalContent.clientHeight + 1);

    // 关闭抽屉后不再产生额外请求或组件解析告警
    const callsBeforeClose = getDeployEventsMock.mock.calls.length;
    sliderEl.querySelector<HTMLElement>('.bk-sideslider-close')!.click();
    await vi.waitFor(() => {
      const wrapper = sliderEl.querySelector<HTMLElement>('.bk-modal-wrapper');
      expect(wrapper?.style.display).toBe('none');
    });
    expect(getDeployEventsMock.mock.calls.length).toBe(callsBeforeClose);
    expect(warnSpy).not.toHaveBeenCalled();
  });
});
