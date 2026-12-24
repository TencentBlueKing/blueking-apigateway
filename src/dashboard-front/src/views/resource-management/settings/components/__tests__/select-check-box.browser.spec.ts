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

import { nextTick, ref } from 'vue';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { userEvent } from 'vitest/browser';
import { renderWithApp } from '@/components/__tests__/browser-render';

const {
  createLabelMock,
  deleteLabelMock,
  getLabelListMock,
  updateLabelMock,
  updateResourceLabelsMock,
} = vi.hoisted(() => ({
  createLabelMock: vi.fn(),
  deleteLabelMock: vi.fn(),
  getLabelListMock: vi.fn(),
  updateLabelMock: vi.fn(),
  updateResourceLabelsMock: vi.fn(),
}));

vi.mock('@vueuse/router', () => ({
  useRouteParams: () => ref(10),
  useRouteQuery: () => ref(''),
}));

vi.mock('@/services/source/gateway/label', () => ({
  createLabel: createLabelMock,
  deleteLabel: deleteLabelMock,
  getLabelList: getLabelListMock,
  updateLabel: updateLabelMock,
}));

vi.mock('@/services/source/gateway/resource', () => ({
  updateResourceLabels: updateResourceLabelsMock,
}));

import BaseInfo from '@/views/resource-management/components/BaseInfo.vue';

interface IMountBaseInfoOptions {
  createDelayMs?: number
}

const activeScreens: Array<{ unmount: () => unknown }> = [];

const mountBaseInfo = async (options: IMountBaseInfoOptions = {}) => {
  const { createDelayMs = 30 } = options;
  const labels = [
    {
      id: 1,
      name: 'label',
    },
    {
      id: 2,
      name: 'test',
    },
    {
      id: 3,
      name: 'demo',
    },
  ];
  let nextId = 100;

  getLabelListMock.mockImplementation(async () => [...labels].sort((a, b) => a.name.localeCompare(b.name)));
  createLabelMock.mockImplementation(async (_gwId: number, payload: { name: string }) => {
    if (createDelayMs > 0) {
      await new Promise((resolve) => {
        setTimeout(resolve, createDelayMs);
      });
    }
    nextId += 1;
    const item = {
      id: nextId,
      name: payload.name,
    };
    labels.push(item);
    return item;
  });

  const { screen } = await renderWithApp(BaseInfo, {
    props: {
      detail: {
        name: 'response_format_xml',
        description: '',
        labels: [
          {
            id: 1,
            name: 'label',
          },
          {
            id: 2,
            name: 'test',
          },
        ],
      },
    },
  });
  activeScreens.push(screen);

  await vi.waitFor(() => {
    expect(getLabelListMock).toHaveBeenCalledTimes(1);
  });

  const openDropdown = async () => {
    const trigger = document.querySelector<HTMLElement>('.bk-select-trigger');
    expect(trigger).toBeTruthy();
    await userEvent.click(trigger!);
  };

  const openAddInput = async () => {
    const createBtn = await vi.waitFor(() => {
      const el = document.querySelector<HTMLElement>(
        '.select-check-box-popover-wrapper .custom-extension .cursor-pointer > div',
      );
      expect(el).toBeTruthy();
      return el!;
    });
    await userEvent.click(createBtn);
    const input = await vi.waitFor(() => {
      const el = document.querySelector<HTMLInputElement>(
        '.select-check-box-popover-wrapper .custom-extension input',
      );
      expect(el).toBeTruthy();
      return el!;
    });
    await vi.waitFor(() => {
      expect(document.activeElement).toBe(input);
    });
    await nextTick();
    return input;
  };

  return {
    openAddInput,
    openDropdown,
  };
};

describe('views/resource-management/settings/components/SelectCheckBox browser regression', () => {
  afterEach(async () => {
    while (activeScreens.length) {
      const screen = activeScreens.pop();
      await screen?.unmount();
    }
    document.querySelectorAll('.bk-popover, .bk-message').forEach(node => node.remove());
    vi.clearAllMocks();
  });

  it('小键盘 NumpadEnter 新增标签完成后再次点击新建，输入框应为空（不残留上次标签名）', async () => {
    const { openDropdown, openAddInput } = await mountBaseInfo({ createDelayMs: 60 });
    await openDropdown();

    const firstInput = await openAddInput();
    expect(firstInput.value).toBe('');

    await userEvent.type(firstInput, 'bbb');
    await userEvent.keyboard('{NumpadEnter}');

    await vi.waitFor(() => {
      expect(createLabelMock).toHaveBeenCalledTimes(1);
      expect(createLabelMock).toHaveBeenLastCalledWith(10, { name: 'bbb' });
      expect(
        document.querySelector('.select-check-box-popover-wrapper .custom-extension input'),
      ).toBeNull();
    });

    const secondInput = await openAddInput();
    expect(secondInput.value).toBe('');
  });

  it('主键盘 Enter 在快速响应场景下新增标签完成后再次点击新建，输入框应为空', async () => {
    const { openDropdown, openAddInput } = await mountBaseInfo({ createDelayMs: 0 });
    await openDropdown();

    const firstInput = await openAddInput();
    await userEvent.type(firstInput, 'aaa{Enter}');

    await vi.waitFor(() => {
      expect(createLabelMock).toHaveBeenCalledTimes(1);
      expect(createLabelMock).toHaveBeenLastCalledWith(10, { name: 'aaa' });
      expect(
        document.querySelector('.select-check-box-popover-wrapper .custom-extension input'),
      ).toBeNull();
    });

    const secondInput = await openAddInput();
    expect(secondInput.value).toBe('');

    await userEvent.type(secondInput, 'bbb{Enter}');
    await vi.waitFor(() => {
      expect(createLabelMock).toHaveBeenCalledTimes(2);
      expect(createLabelMock).toHaveBeenLastCalledWith(10, { name: 'bbb' });
      expect(
        document.querySelector('.select-check-box-popover-wrapper .custom-extension input'),
      ).toBeNull();
    });

    const thirdInput = await openAddInput();
    expect(thirdInput.value).toBe('');
  });

  it('未提交输入时收起下拉再重新展开新建，输入框应为空；新建接口失败时应保留输入便于修改重试', async () => {
    const { openDropdown, openAddInput } = await mountBaseInfo({ createDelayMs: 20 });
    await openDropdown();

    // 1. 输入内容后直接点击外部收起下拉面板
    const draftInput = await openAddInput();
    await userEvent.type(draftInput, 'draft-label');
    await userEvent.click(document.body);

    await vi.waitFor(() => {
      expect(
        document.querySelector('.select-check-box-popover-wrapper .custom-extension input'),
      ).toBeNull();
    });

    // 重新展开并点击“新建标签”，草稿不应残留
    await openDropdown();
    const reopenedInput = await openAddInput();
    expect(reopenedInput.value).toBe('');

    // 2. 新建接口失败时保留输入内容，修改后再次提交可成功并清空
    createLabelMock.mockRejectedValueOnce(new Error('label already exists'));
    await userEvent.type(reopenedInput, 'dup{Enter}');

    await vi.waitFor(() => {
      expect(createLabelMock).toHaveBeenCalledTimes(1);
    });
    await nextTick();
    expect(
      document.querySelector<HTMLInputElement>('.select-check-box-popover-wrapper .custom-extension input')?.value,
    ).toBe('dup');

    await userEvent.type(reopenedInput, '2{Enter}');
    await vi.waitFor(() => {
      expect(createLabelMock).toHaveBeenCalledTimes(2);
      expect(createLabelMock).toHaveBeenLastCalledWith(10, { name: 'dup2' });
      expect(
        document.querySelector('.select-check-box-popover-wrapper .custom-extension input'),
      ).toBeNull();
    });

    const afterRetryInput = await openAddInput();
    expect(afterRetryInput.value).toBe('');
  });
});
