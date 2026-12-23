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

import { defineComponent, h } from 'vue';
import { createPinia, setActivePinia } from 'pinia';
import { flushPromises, mount } from '@vue/test-utils';
import { Radio, Tag } from 'bkui-vue';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import bkuiPlugin from '@/plugins/bkui';
import { useEnv } from '@/stores/useEnv';
import { useGateway } from '@/stores/useGateway';
import { useUserInfo } from '@/stores/useUserInfo';

const {
  backMock,
  checkRepoAuthorizationMock,
  createGatewayMock,
  getEnvVarsMock,
  messageMock,
  patchGatewayMock,
  pushMock,
  routeState,
  usePopInfoBoxMock,
} = vi.hoisted(() => ({
  backMock: vi.fn(),
  checkRepoAuthorizationMock: vi.fn(),
  createGatewayMock: vi.fn().mockResolvedValue({ id: 88 }),
  getEnvVarsMock: vi.fn().mockResolvedValue({
    BK_PAAS_APP_REPO_URL_TMPL: 'https://git.example.com/group/{{gateway_name}}.git',
  }),
  messageMock: vi.fn(),
  patchGatewayMock: vi.fn().mockResolvedValue({}),
  pushMock: vi.fn(),
  routeState: {
    query: {} as Record<string, string>,
  },
  usePopInfoBoxMock: vi.fn(),
}));

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>();
  return {
    ...actual,
    useRoute: () => routeState,
    useRouter: () => ({
      back: backMock,
      push: pushMock,
    }),
  };
});

vi.mock('bkui-vue', async (importOriginal) => {
  const actual = await importOriginal<typeof import('bkui-vue')>();
  return {
    ...actual,
    Message: messageMock,
  };
});

vi.mock('@/services/source/gateway/gateway', () => ({
  checkNameAvailable: vi.fn().mockResolvedValue({ is_available: true }),
  checkRepoAuthorization: checkRepoAuthorizationMock,
  createGateway: createGatewayMock,
  patchGateway: patchGatewayMock,
}));

vi.mock('@/services/source/platform/setting', () => ({
  getEnvVars: getEnvVarsMock,
}));

vi.mock('@/hooks/use-gateway-display-name-check', () => ({
  useGatewayDisplayNameCheck: () => ({
    checkDisplayName: vi.fn().mockResolvedValue(true),
  }),
}));

vi.mock('@/utils/pop-info-box', () => ({
  popInfoBox: usePopInfoBoxMock,
}));

import CreateGateway from '../CreateGateway.vue';

const BkFormStub = defineComponent({
  name: 'BkFormStub',
  inheritAttrs: false,

  setup(_, { slots, expose }) {
    expose({
      validate: () => Promise.resolve(true),
      clearValidate: () => undefined,
    });
    return () => h('form', slots.default?.());
  },
});

const createDeferred = <T>() => {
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

const mountCreateGateway = (options: {
  edition?: string
  from?: string
  kind?: number
  repository?: string
  realForm?: boolean
} = {}) => {
  const pinia = createPinia();
  setActivePinia(pinia);

  const envStore = useEnv();
  envStore.env.EDITION = options.edition ?? 'te';

  const userStore = useUserInfo();
  userStore.info = {
    ...userStore.info,
    username: 'admin',
    tenant_id: 'default',
  };

  routeState.query = options.from ? { from: options.from } : {};

  if (options.from === 'basic-info') {
    const gatewayStore = useGateway();
    gatewayStore.setCurrentGateway({
      id: 9,
      name: 'prog-gw',
      display_name: 'Prog Gateway',
      description: 'desc',
      maintainers: ['admin'],
      developers: ['dev'],
      is_public: true,
      kind: options.kind ?? 1,
      extra_info: {
        language: 'python',
        repository: options.repository ?? 'https://git.example.com/custom/existing-repo.git',
      },
      oauth2_app_enabled: false,
      bk_app_codes: [],
      related_app_codes: [],
    });
  }

  return mount(CreateGateway, {
    global: {
      plugins: options.realForm ? [pinia, i18n, bkuiPlugin] : [pinia, i18n],
      components: options.realForm
        ? {}
        : {
          BkRadioGroup: Radio.Group,
          BkRadioButton: Radio.Button,
          BkTag: Tag,
        },
      stubs: {
        AgIcon: { template: '<i />' },
        BkAlert: {
          template: '<div class="bk-alert-stub"><slot name="title" /><slot /></div>',
        },
        BkButton: {
          props: ['loading', 'theme'],
          emits: ['click'],
          template: '<button type="button" @click="$emit(\'click\', $event)"><slot /></button>',
        },
        ...(options.realForm
          ? {}
          : {
            BkForm: BkFormStub,
            BkFormItem: {
              props: ['label', 'property', 'required'],
              template: '<div class="bk-form-item-stub" :data-property="property"><slot /></div>',
            },
            BkInput: {
              inheritAttrs: false,
              props: ['modelValue', 'disabled', 'prefix', 'type'],
              emits: ['update:modelValue'],
              template: '<input :value="modelValue" :disabled="disabled" @input="$emit(\'update:modelValue\', $event.target.value)" />',
            },
          }),
        BkOption: { template: '<div />' },
        BkPopConfirm: { template: '<div><slot /></div>' },
        BkSelect: { template: '<div />' },
        BkSwitcher: { template: '<div />' },
        BkTagInput: { template: '<div />' },
        BkTimeline: { template: '<div />' },
        UserSelector: { template: '<div />' },
      },
    },
  });
};

const selectGatewayKind = async (wrapper: ReturnType<typeof mountCreateGateway>, index: 0 | 1 | 2) => {
  const kindItems = wrapper.findAll('.type-wrapper .item');
  await kindItems[index].trigger('click');
};

const setGatewayName = async (wrapper: ReturnType<typeof mountCreateGateway>, name: string) => {
  const nameInput = wrapper.find('[data-property="name"] input');
  await nameInput.setValue(name);
};

const findGoToAuthTrigger = (wrapper: ReturnType<typeof mountCreateGateway>) =>
  wrapper.findAll('.bk-alert-stub span').find(el => el.text().includes('去授权'));

const findRetryAuthTrigger = (wrapper: ReturnType<typeof mountCreateGateway>) =>
  wrapper.findAll('.bk-alert-stub span').find(el => el.text().trim() === '重新检测');

const findConfirmButton = (wrapper: ReturnType<typeof mountCreateGateway>) =>
  wrapper.findAll('button').find(btn => btn.text().trim() === '确定');

describe('home/CreateGateway 代码仓库授权与轮询', () => {
  let openSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    vi.useFakeTimers();
    openSpy = vi.spyOn(window, 'open').mockImplementation(() => null);
    backMock.mockClear();
    checkRepoAuthorizationMock.mockReset();
    createGatewayMock.mockClear();
    getEnvVarsMock.mockClear();
    messageMock.mockClear();
    patchGatewayMock.mockClear();
    pushMock.mockClear();
    usePopInfoBoxMock.mockClear();
  });

  afterEach(() => {
    openSpy.mockRestore();
    vi.useRealTimers();
  });

  it.each([0, 1, 2] as const)('EE 从可编程网关切换到选项 %i 后只提交当前类型需要的 Git 信息', async (index) => {
    const wrapper = mountCreateGateway({ edition: 'ee' });
    await flushPromises();
    await selectGatewayKind(wrapper, 2);
    await setGatewayName(wrapper, 'demo-gw');
    const repository = 'https://git.example.com/repo.git';
    await wrapper.get('[data-property="programmable_gateway_git_info.repository"] input').setValue(repository);
    await selectGatewayKind(wrapper, index);
    await findConfirmButton(wrapper)!.trigger('click');
    await flushPromises();
    expect(createGatewayMock).toHaveBeenCalledTimes(1);
    const [payload] = createGatewayMock.mock.calls[0];
    if (index === 2) {
      expect(payload.programmable_gateway_git_info.repository).toBe(repository);
      expect(payload.extra_info.repository).toBe(repository);
    }
    else {
      expect(payload).not.toHaveProperty('programmable_gateway_git_info');
      expect(payload.extra_info).toBeUndefined();
    }
    wrapper.unmount();
  });

  it('EE 仓库地址校验拒绝内嵌凭据、查询、片段和非法端口', async () => {
    const wrapper = mountCreateGateway({ edition: 'ee' });
    await selectGatewayKind(wrapper, 2);
    type GitRule = { validator: (value: string) => boolean };
    const rules = wrapper.getComponent(BkFormStub).vm.$attrs.rules as Record<string, GitRule[]>;
    const { validator } = rules['programmable_gateway_git_info.repository'][1];
    expect(validator('https://git.example.com:8443/group/repo.git')).toBe(true);
    expect(validator('http://[fd12::1]:8080/repo.git')).toBe(true);
    for (const url of [
      'https://user@git.example.com/repo.git',
      'https://git.example.com/repo?query=.git',
      'https://git.example.com/repo#fragment.git',
      'https://git.example.com:0/repo.git',
      'https://git.example.com:65536/repo.git',
      'https://git.example.com:/repo.git',
      'https://git.example.com/repo',
      'https://example.git',
    ]) {
      expect(validator(url), url).toBe(false);
    }
    wrapper.unmount();
  });

  it('连续输入网关 ID 只触发一次授权检测，点击去授权后仅保留单定时器并在授权成功后停止轮询', async () => {
    checkRepoAuthorizationMock
      .mockResolvedValueOnce({
        authorized: false,
        address: 'https://auth.example.com/oauth',
        message: '',
        auth_docs: '',
      })
      .mockResolvedValueOnce({
        authorized: false,
        address: 'https://auth.example.com/oauth',
        message: '',
        auth_docs: '',
      })
      .mockResolvedValueOnce({
        authorized: true,
        address: '',
        message: '',
        auth_docs: '',
      });

    const wrapper = mountCreateGateway({ edition: 'te' });
    await flushPromises();

    // 选择可编程网关（卡片顺序：0=API 网关，1=AI 网关，2=可编程网关）
    await selectGatewayKind(wrapper, 2);
    await setGatewayName(wrapper, 'd');
    await setGatewayName(wrapper, 'de');
    await setGatewayName(wrapper, 'demo-gw');
    await flushPromises();

    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(1);
    const repoInput = wrapper.find('[data-property="extra_info.repository"] input');
    expect((repoInput.element as HTMLInputElement).value).toBe('https://git.example.com/group/demo-gw.git');
    expect(wrapper.text()).toContain('代码仓库未授权');

    // 反复点击“去授权”只保留一个活跃定时器
    const goToAuth = findGoToAuthTrigger(wrapper)!;
    await goToAuth.trigger('click');
    await goToAuth.trigger('click');
    expect(openSpy).toHaveBeenCalledTimes(2);
    expect(openSpy).toHaveBeenCalledWith('https://auth.example.com/oauth', '_blank', 'noopener,noreferrer');

    // 第一个 3 秒轮询仍未授权
    await vi.advanceTimersByTimeAsync(3000);
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).toContain('代码仓库未授权');

    // 第二个 3 秒轮询授权成功，提示消失并停止后续轮询
    await vi.advanceTimersByTimeAsync(3000);
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(3);
    expect(wrapper.text()).not.toContain('代码仓库未授权');

    await vi.advanceTimersByTimeAsync(9000);
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(3);

    wrapper.unmount();
  });

  it('慢请求期间采用串行轮询，避免请求并发重叠', async () => {
    const slowPoll = createDeferred<{
      authorized: boolean
      address: string
      message: string
      auth_docs: string
    }>();

    checkRepoAuthorizationMock
      .mockResolvedValueOnce({
        authorized: false,
        address: 'https://auth.example.com/oauth',
        message: '',
        auth_docs: '',
      })
      .mockReturnValueOnce(slowPoll.promise)
      .mockResolvedValueOnce({
        authorized: true,
        address: '',
        message: '',
        auth_docs: '',
      });

    const wrapper = mountCreateGateway({ edition: 'te' });
    await flushPromises();

    await selectGatewayKind(wrapper, 2);
    await setGatewayName(wrapper, 'slow-gw');
    await flushPromises();

    await findGoToAuthTrigger(wrapper)!.trigger('click');

    // 触发第 1 次轮询请求，请求耗时超过 3 秒时不叠加新请求
    await vi.advanceTimersByTimeAsync(3000);
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(2);

    await vi.advanceTimersByTimeAsync(6000);
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(2);

    // 上一次请求返回未授权后，再隔 3 秒发起下一次
    slowPoll.resolve({
      authorized: false,
      address: 'https://auth.example.com/oauth',
      message: '',
      auth_docs: '',
    });
    await flushPromises();

    await vi.advanceTimersByTimeAsync(2999);
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(2);

    await vi.advanceTimersByTimeAsync(1);
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(3);

    wrapper.unmount();
  });

  it('切换为非可编程网关时停止轮询并丢弃在途旧响应，切回后重新检测', async () => {
    const inFlightPoll = createDeferred<{
      authorized: boolean
      address: string
      message: string
      auth_docs: string
    }>();

    checkRepoAuthorizationMock
      .mockResolvedValueOnce({
        authorized: false,
        address: 'https://auth.example.com/oauth',
        message: '',
        auth_docs: '',
      })
      .mockReturnValueOnce(inFlightPoll.promise)
      .mockResolvedValueOnce({
        authorized: true,
        address: '',
        message: '',
        auth_docs: '',
      });

    const wrapper = mountCreateGateway({ edition: 'te' });
    await flushPromises();

    await selectGatewayKind(wrapper, 2);
    await setGatewayName(wrapper, 'switch-gw');
    await flushPromises();

    await findGoToAuthTrigger(wrapper)!.trigger('click');

    // 进入在途轮询请求期间切回普通网关
    await vi.advanceTimersByTimeAsync(3000);
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(2);

    await selectGatewayKind(wrapper, 0);

    // 旧请求返回未授权不会重启轮询
    inFlightPoll.resolve({
      authorized: false,
      address: 'https://auth.example.com/oauth',
      message: '',
      auth_docs: '',
    });
    await flushPromises();

    await vi.advanceTimersByTimeAsync(9000);
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(2);

    // 切回可编程网关后重新检测最新授权状态
    await selectGatewayKind(wrapper, 2);
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(3);
    expect(wrapper.text()).not.toContain('代码仓库未授权');

    wrapper.unmount();
  });

  it('清空网关 ID、点击取消以及组件卸载后均停止轮询', async () => {
    checkRepoAuthorizationMock.mockResolvedValue({
      authorized: false,
      address: 'https://auth.example.com/oauth',
      message: '',
      auth_docs: '',
    });

    const wrapper = mountCreateGateway({ edition: 'te' });
    await flushPromises();

    await selectGatewayKind(wrapper, 2);
    await setGatewayName(wrapper, 'clear-gw');
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(1);

    // 清空网关 ID 停止轮询并隐藏提示
    await findGoToAuthTrigger(wrapper)!.trigger('click');
    await setGatewayName(wrapper, '');
    await vi.advanceTimersByTimeAsync(6000);
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).not.toContain('代码仓库未授权');

    // 重新输入后触发新检测并开启轮询，随后点击取消重置状态并停止轮询
    await setGatewayName(wrapper, 'cancel-gw');
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(2);

    await findGoToAuthTrigger(wrapper)!.trigger('click');
    const cancelBtn = wrapper.findAll('button').find(btn => btn.text().trim() === '取消')!;
    await cancelBtn.trigger('click');
    await vi.advanceTimersByTimeAsync(6000);
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(2);
    expect(backMock).toHaveBeenCalledTimes(1);

    // 卸载组件停止轮询
    await selectGatewayKind(wrapper, 2);
    await setGatewayName(wrapper, 'unmount-gw');
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(3);

    await findGoToAuthTrigger(wrapper)!.trigger('click');
    wrapper.unmount();
    await vi.advanceTimersByTimeAsync(6000);
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(3);
  });

  it('非 TE 版本、非可编程网关与编辑模式均不调用仓库授权接口，且编辑态不覆盖已有仓库地址', async () => {
    // 1. EE 版本新建可编程网关
    const eeWrapper = mountCreateGateway({ edition: 'ee' });
    await flushPromises();
    await selectGatewayKind(eeWrapper, 2);
    await setGatewayName(eeWrapper, 'ee-prog');
    await flushPromises();
    expect(checkRepoAuthorizationMock).not.toHaveBeenCalled();
    eeWrapper.unmount();

    // 2. TE 版本普通网关 / AI 网关
    const teNormalWrapper = mountCreateGateway({ edition: 'te' });
    await flushPromises();
    await setGatewayName(teNormalWrapper, 'normal-gw');
    await selectGatewayKind(teNormalWrapper, 1);
    await flushPromises();
    expect(checkRepoAuthorizationMock).not.toHaveBeenCalled();
    teNormalWrapper.unmount();

    // 3. TE 版本编辑模式（from=basic-info）不调用授权检测且保留后端返回的仓库地址
    const existingRepo = 'https://git.example.com/custom/existing-repo.git';
    const editWrapper = mountCreateGateway({
      edition: 'te',
      from: 'basic-info',
      kind: 1,
      repository: existingRepo,
    });
    await flushPromises();

    expect(checkRepoAuthorizationMock).not.toHaveBeenCalled();
    expect(editWrapper.text()).not.toContain('代码仓库未授权');
    const repoInput = editWrapper.find('[data-property="extra_info.repository"] input');
    expect((repoInput.element as HTMLInputElement).value).toBe(existingRepo);
    editWrapper.unmount();
  });

  it('首次授权检测失败后展示失败提示且不误提交，可通过重新检测或提交自动重试恢复', async () => {
    checkRepoAuthorizationMock
      .mockRejectedValueOnce(new Error('network error'))
      .mockRejectedValueOnce(new Error('still failing'))
      .mockResolvedValueOnce({
        authorized: false,
        address: 'https://auth.example.com/oauth',
        message: '',
        auth_docs: '',
      })
      .mockResolvedValueOnce({
        authorized: true,
        address: '',
        message: '',
        auth_docs: '',
      });

    const wrapper = mountCreateGateway({ edition: 'te' });
    await flushPromises();

    await selectGatewayKind(wrapper, 2);
    await setGatewayName(wrapper, 'retry');
    await flushPromises();

    // 首次失败后显示“检测失败”与“重新检测”，而非无响应的“未授权/去授权”
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).toContain('代码仓库授权状态检测失败');
    expect(wrapper.text()).not.toContain('代码仓库未授权');
    expect(findGoToAuthTrigger(wrapper)).toBeUndefined();
    expect(findRetryAuthTrigger(wrapper)).toBeDefined();

    // 继续输入网关 ID 不退化为逐字符重发报错请求
    await setGatewayName(wrapper, 'retry-gw');
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(1);

    // 失败期间直接点击确定会重新检测；若仍失败则阻断提交且不误弹“去授权”引导框
    await findConfirmButton(wrapper)!.trigger('click');
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(2);
    expect(createGatewayMock).not.toHaveBeenCalled();
    expect(usePopInfoBoxMock).not.toHaveBeenCalled();
    expect(wrapper.text()).toContain('代码仓库授权状态检测失败');

    // 点击“重新检测”拿到未授权状态及授权地址后恢复为正常的“去授权”流程
    await findRetryAuthTrigger(wrapper)!.trigger('click');
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(3);
    expect(wrapper.text()).toContain('代码仓库未授权');
    expect(findGoToAuthTrigger(wrapper)).toBeDefined();

    await findGoToAuthTrigger(wrapper)!.trigger('click');
    expect(openSpy).toHaveBeenCalledWith('https://auth.example.com/oauth', '_blank', 'noopener,noreferrer');

    // 轮询授权成功后恢复可提交状态
    await vi.advanceTimersByTimeAsync(3000);
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(4);
    expect(wrapper.text()).not.toContain('代码仓库未授权');

    await findConfirmButton(wrapper)!.trigger('click');
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(4);
    expect(createGatewayMock).toHaveBeenCalledTimes(1);

    wrapper.unmount();
  });

  it('在外部完成授权后直接提交会实时复检并放行，仍未授权则弹窗拦截', async () => {
    checkRepoAuthorizationMock
      .mockResolvedValueOnce({
        authorized: false,
        address: 'https://auth.example.com/oauth',
        message: '',
        auth_docs: '',
      })
      .mockResolvedValueOnce({
        authorized: false,
        address: 'https://auth.example.com/oauth',
        message: '',
        auth_docs: '',
      })
      .mockResolvedValueOnce({
        authorized: true,
        address: '',
        message: '',
        auth_docs: '',
      });

    const wrapper = mountCreateGateway({ edition: 'te' });
    await flushPromises();

    await selectGatewayKind(wrapper, 2);
    await setGatewayName(wrapper, 'ext-auth-gw');
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).toContain('代码仓库未授权');

    // 第一次提交：复检仍未授权，弹窗拦截且不创建网关
    await findConfirmButton(wrapper)!.trigger('click');
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(2);
    expect(createGatewayMock).not.toHaveBeenCalled();
    expect(usePopInfoBoxMock).toHaveBeenCalledTimes(1);

    // 模拟用户在其他标签页完成授权后直接再次点击确定：实时复检通过并直接提交
    await findConfirmButton(wrapper)!.trigger('click');
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(3);
    expect(usePopInfoBoxMock).toHaveBeenCalledTimes(1);
    expect(createGatewayMock).toHaveBeenCalledTimes(1);

    wrapper.unmount();
  });

  it('首次授权检测仍在途时点击确定会复用在途请求并按最终结果拦截或放行', async () => {
    const firstCheck = createDeferred<{
      authorized: boolean
      address: string
      message: string
      auth_docs: string
    }>();
    const secondCheck = createDeferred<{
      authorized: boolean
      address: string
      message: string
      auth_docs: string
    }>();

    checkRepoAuthorizationMock
      .mockReturnValueOnce(firstCheck.promise)
      .mockReturnValueOnce(secondCheck.promise);

    const wrapper = mountCreateGateway({ edition: 'te' });
    await flushPromises();

    await selectGatewayKind(wrapper, 2);
    await setGatewayName(wrapper, 'inflight-gw');
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(1);

    // 首次检测尚未返回即点击确定：复用在途请求，不并发重复请求，也不提前提交
    await findConfirmButton(wrapper)!.trigger('click');
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(1);
    expect(createGatewayMock).not.toHaveBeenCalled();

    // 在途检测返回未授权：拦截并弹出引导框
    firstCheck.resolve({
      authorized: false,
      address: 'https://auth.example.com/oauth',
      message: '',
      auth_docs: '',
    });
    await flushPromises();
    expect(createGatewayMock).not.toHaveBeenCalled();
    expect(usePopInfoBoxMock).toHaveBeenCalledTimes(1);

    // 再次提交期间检测仍在途，返回已授权后放行创建
    await findConfirmButton(wrapper)!.trigger('click');
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(2);
    expect(createGatewayMock).not.toHaveBeenCalled();

    secondCheck.resolve({
      authorized: true,
      address: '',
      message: '',
      auth_docs: '',
    });
    await flushPromises();
    expect(createGatewayMock).toHaveBeenCalledTimes(1);

    wrapper.unmount();
  });

  it('未授权但授权地址缺失时点击去授权会重新检测并提示错误或恢复跳转', async () => {
    checkRepoAuthorizationMock
      .mockResolvedValueOnce({
        authorized: false,
        address: '',
        message: '',
        auth_docs: '',
      })
      .mockResolvedValueOnce({
        authorized: false,
        address: '',
        message: '',
        auth_docs: '',
      })
      .mockResolvedValueOnce({
        authorized: false,
        address: 'https://auth.example.com/recovered',
        message: '',
        auth_docs: '',
      });

    const wrapper = mountCreateGateway({ edition: 'te' });
    await flushPromises();

    await selectGatewayKind(wrapper, 2);
    await setGatewayName(wrapper, 'missing-url-gw');
    await flushPromises();
    expect(wrapper.text()).toContain('代码仓库未授权');

    // 重试仍未拿到授权地址时提示明确错误，不静默无响应
    await findGoToAuthTrigger(wrapper)!.trigger('click');
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(2);
    expect(openSpy).not.toHaveBeenCalled();
    expect(messageMock).toHaveBeenCalledWith(expect.objectContaining({
      message: '获取代码仓库授权地址失败，请稍后重试',
      theme: 'error',
    }));

    // 再次点击重新检测成功拿到授权地址后正常跳转并启动轮询
    await findGoToAuthTrigger(wrapper)!.trigger('click');
    await flushPromises();
    expect(checkRepoAuthorizationMock).toHaveBeenCalledTimes(3);
    expect(openSpy).toHaveBeenCalledWith('https://auth.example.com/recovered', '_blank', 'noopener,noreferrer');

    wrapper.unmount();
  });

  it('新建网关不自动聚焦网关 ID，切换网关类型不触发空值校验错误', async () => {
    const wrapper = mountCreateGateway({
      edition: 'ee',
      realForm: true,
    });
    await flushPromises();

    const nameInput = wrapper.get('input[placeholder^="请输入小写字母、数字、连字符(-)"]');
    expect(nameInput.attributes('autofocus')).toBeUndefined();
    expect(document.activeElement).not.toBe(nameInput.element);

    await selectGatewayKind(wrapper, 2);
    await flushPromises();
    const nameFormItem = nameInput.element.closest('.bk-form-item');
    expect(nameFormItem!.classList.contains('is-error')).toBe(false);

    wrapper.unmount();
  });
});
