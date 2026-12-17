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
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import i18n from '@/locales';
import { useEnv } from '@/stores/useEnv';
import { useUserInfo } from '@/stores/useUserInfo';
import { type IFrontendEncryptConfig, isEncryptedFieldValue } from '@/utils/frontend-encrypt';

const {
  createGatewayMock,
  getEnvVarsMock,
  messageMock,
  pushMock,
} = vi.hoisted(() => ({
  createGatewayMock: vi.fn().mockResolvedValue({ id: 99 }),
  getEnvVarsMock: vi.fn().mockResolvedValue({
    EDITION: 'ee',
    FRONTEND_ENCRYPT: { enabled: false },
  }),
  messageMock: vi.fn(),
  pushMock: vi.fn(),
}));

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>();
  return {
    ...actual,
    useRoute: () => ({ query: {} }),
    useRouter: () => ({
      back: vi.fn(),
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
  checkRepoAuthorization: vi.fn(),
  createGateway: createGatewayMock,
  patchGateway: vi.fn(),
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
  popInfoBox: vi.fn(),
}));

import CreateGateway from '../CreateGateway.vue';

const nativeSubtle = globalThis.crypto.subtle;
const textDecoder = new TextDecoder();

const toSpkiPem = (derBuffer: ArrayBuffer): string => {
  const bytes = new Uint8Array(derBuffer);
  let binary = '';
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  const base64 = btoa(binary);
  const lines = base64.match(/.{1,64}/g)?.join('\n') ?? base64;
  return `-----BEGIN PUBLIC KEY-----\n${lines}\n-----END PUBLIC KEY-----`;
};

const base64ToBytes = (base64: string): Uint8Array<ArrayBuffer> => {
  const binary = atob(base64);
  const bytes = new Uint8Array(new ArrayBuffer(binary.length));
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
};

let rsaPublicKeyPem = '';
let rsaPrivateKey: CryptoKey;

const decryptPassword = async (base64Cipher: string): Promise<string> => {
  const plaintextBuffer = await nativeSubtle.decrypt(
    { name: 'RSA-OAEP' },
    rsaPrivateKey,
    base64ToBytes(base64Cipher),
  );
  return textDecoder.decode(plaintextBuffer);
};

type FormRuleItem = {
  required?: boolean
  validator?: (value: string) => boolean | Promise<boolean>
  message?: string | (() => string)
};

let capturedFormRules: Record<string, FormRuleItem[]> = {};

const BkFormStub = defineComponent({
  name: 'BkFormStub',
  inheritAttrs: false,

  props: {
    rules: {
      type: Object,
      default: () => ({}),
    },
  },

  setup(props, { slots, expose }) {
    capturedFormRules = props.rules as Record<string, FormRuleItem[]>;
    expose({
      validate: () => Promise.resolve(true),
      clearValidate: () => undefined,
    });
    return () => h('form', slots.default?.());
  },
});

const mountEeProgrammableGateway = async (encryptConfig?: IFrontendEncryptConfig) => {
  const pinia = createPinia();
  setActivePinia(pinia);

  const userStore = useUserInfo();
  userStore.info = {
    ...userStore.info,
    username: 'admin',
    tenant_id: 'default',
  };

  const envStore = useEnv();
  envStore.env.EDITION = 'ee';
  envStore.env.FRONTEND_ENCRYPT = encryptConfig ?? { enabled: false };

  const wrapper = mount(CreateGateway, {
    global: {
      plugins: [pinia, i18n],
      components: {
        BkRadioGroup: Radio.Group,
        BkRadioButton: Radio.Button,
        BkTag: Tag,
      },
      stubs: {
        AgIcon: { template: '<i />' },
        BkAlert: { template: '<div />' },
        BkButton: {
          props: ['loading', 'theme'],
          emits: ['click'],
          template: '<button type="button" @click="$emit(\'click\', $event)"><slot /></button>',
        },
        BkForm: BkFormStub,
        BkFormItem: {
          props: ['label', 'property', 'required'],
          template: '<div class="bk-form-item-stub" :data-property="property"><slot /></div>',
        },
        BkInput: {
          inheritAttrs: false,
          props: ['modelValue', 'disabled', 'prefix', 'type', 'placeholder'],
          emits: ['update:modelValue'],
          template: '<input :type="type || \'text\'" :value="modelValue" :disabled="disabled" :placeholder="placeholder" @input="$emit(\'update:modelValue\', $event.target.value)" />',
        },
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

  // 切换到可编程网关（kind = 1）
  const kindCard = wrapper.findAll('.type-wrapper .item').find(el => el.text().includes('可编程网关'))!;
  await kindCard.trigger('click');
  await flushPromises();

  const repoInput = wrapper.find('[data-property="programmable_gateway_git_info.repository"] input');
  const accountInput = wrapper.find('[data-property="programmable_gateway_git_info.account"] input');
  const passwordInput = wrapper.find('[data-property="programmable_gateway_git_info.password"] input');

  await repoInput.setValue('https://git.example.com/demo.git');
  await accountInput.setValue('git-user');

  return {
    envStore,
    wrapper,
    passwordInput,
  };
};

describe('home/CreateGateway 可编程网关 Git 密码加密提交', () => {
  beforeAll(async () => {
    const keyPair = await nativeSubtle.generateKey(
      {
        name: 'RSA-OAEP',
        modulusLength: 2048,
        publicExponent: new Uint8Array([0x01, 0x00, 0x01]),
        hash: 'SHA-256',
      },
      true,
      ['encrypt', 'decrypt'],
    );
    rsaPublicKeyPem = toSpkiPem(await nativeSubtle.exportKey('spki', keyPair.publicKey));
    rsaPrivateKey = keyPair.privateKey;
  });

  beforeEach(() => {
    capturedFormRules = {};
    createGatewayMock.mockReset().mockResolvedValue({ id: 99 });
    getEnvVarsMock.mockReset().mockResolvedValue({
      EDITION: 'ee',
      FRONTEND_ENCRYPT: { enabled: false },
    });
    messageMock.mockReset();
    pushMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('密码输入框设置 type=password，未开启加密时原样提交明文字符串', async () => {
    const { wrapper, passwordInput } = await mountEeProgrammableGateway({ enabled: false });

    expect(passwordInput.attributes('type')).toBe('password');
    await passwordInput.setValue('plain-git-token');

    const confirmBtn = wrapper.findAll('button').find(btn => btn.text().trim() === '确定')!;
    await confirmBtn.trigger('click');
    await flushPromises();

    expect(createGatewayMock).toHaveBeenCalledTimes(1);
    const [payload] = createGatewayMock.mock.calls[0];
    expect(payload.programmable_gateway_git_info).toEqual({
      repository: 'https://git.example.com/demo.git',
      account: 'git-user',
      password: 'plain-git-token',
    });
  });

  it('开启加密且处于纯 HTTP（无 crypto.subtle）环境时，提交加密包装对象且可被私钥解密', async () => {
    const originalCrypto = globalThis.crypto;
    vi.stubGlobal('crypto', {
      getRandomValues: originalCrypto.getRandomValues.bind(originalCrypto),
      subtle: undefined,
    });

    const { wrapper, passwordInput } = await mountEeProgrammableGateway({
      enabled: true,
      public_key: rsaPublicKeyPem,
    });

    await passwordInput.setValue('glpat-http-中文密码-2026');

    const confirmBtn = wrapper.findAll('button').find(btn => btn.text().trim() === '确定')!;
    await confirmBtn.trigger('click');

    // 纯 HTTP 降级路径会首次动态 import('@noble/hashes/sha2.js')，使用 waitFor 等待异步提交完成
    await vi.waitFor(() => {
      expect(createGatewayMock).toHaveBeenCalledTimes(1);
    });
    const [payload] = createGatewayMock.mock.calls[0];
    const submittedPassword = payload.programmable_gateway_git_info?.password;
    expect(isEncryptedFieldValue(submittedPassword)).toBe(true);
    if (isEncryptedFieldValue(submittedPassword)) {
      expect(await decryptPassword(submittedPassword._encrypted_value)).toBe('glpat-http-中文密码-2026');
    }
  });

  it('开启加密时表单规则按 UTF-8 字节数拦截超过 190 字节的密码，提交阶段亦同步拦截', async () => {
    const { wrapper, passwordInput } = await mountEeProgrammableGateway({
      enabled: true,
      public_key: rsaPublicKeyPem,
    });

    const passwordRules = capturedFormRules['programmable_gateway_git_info.password'] ?? [];
    const lengthRule = passwordRules.find(rule => typeof rule.validator === 'function')!;
    expect(lengthRule).toBeDefined();
    expect(lengthRule.validator!('密'.repeat(63))).toBe(true);
    expect(lengthRule.validator!('密'.repeat(64))).toBe(false);

    await passwordInput.setValue('密'.repeat(64));
    const confirmBtn = wrapper.findAll('button').find(btn => btn.text().trim() === '确定')!;
    await confirmBtn.trigger('click');
    await flushPromises();

    expect(createGatewayMock).not.toHaveBeenCalled();
    expect(messageMock).toHaveBeenCalledWith(expect.objectContaining({
      theme: 'error',
    }));
  });

  it('开启加密但缺失公钥时阻断提交、不回退明文，并尝试刷新环境变量配置', async () => {
    const { wrapper, passwordInput } = await mountEeProgrammableGateway({
      enabled: true,
    });

    await passwordInput.setValue('token-should-not-leak');
    const confirmBtn = wrapper.findAll('button').find(btn => btn.text().trim() === '确定')!;
    await confirmBtn.trigger('click');
    await flushPromises();

    expect(createGatewayMock).not.toHaveBeenCalled();
    expect(messageMock).toHaveBeenCalledWith(expect.objectContaining({
      theme: 'error',
    }));
    expect(getEnvVarsMock).toHaveBeenCalledTimes(1);
    // 确认输入框明文未被污染
    expect((passwordInput.element as HTMLInputElement).value).toBe('token-should-not-leak');
  });

  it('加密提交遇后端 INVALID_ARGUMENT 时保留输入框明文并刷新环境变量配置', async () => {
    createGatewayMock.mockRejectedValueOnce({
      error: {
        code: 'INVALID_ARGUMENT',
        message: '解密失败，请刷新页面后重试。',
      },
    });

    const { wrapper, passwordInput } = await mountEeProgrammableGateway({
      enabled: true,
      public_key: rsaPublicKeyPem,
    });

    await passwordInput.setValue('token-retry-case');
    const confirmBtn = wrapper.findAll('button').find(btn => btn.text().trim() === '确定')!;
    await confirmBtn.trigger('click');

    // Web Crypto 加密与后续请求/刷新均为异步操作，使用 waitFor 避免高并发下偶发竞态
    await vi.waitFor(() => {
      expect(createGatewayMock).toHaveBeenCalledTimes(1);
      expect(getEnvVarsMock).toHaveBeenCalledTimes(1);
    });
    expect((passwordInput.element as HTMLInputElement).value).toBe('token-retry-case');
  });
});
