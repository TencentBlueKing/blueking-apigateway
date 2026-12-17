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

import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import {
  FrontendEncryptError,
  RSA_OAEP_SHA256_MAX_PLAINTEXT_BYTES,
  buildEncryptedFieldValue,
  encryptWithRsaOaepSha256,
  getMaxPlaintextBytes,
  getUtf8ByteLength,
  isEncryptedFieldValue,
} from '../frontend-encrypt';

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

const generateRsaKeyPair = async (modulusLength: number) => {
  const keyPair = await nativeSubtle.generateKey(
    {
      name: 'RSA-OAEP',
      modulusLength,
      publicExponent: new Uint8Array([0x01, 0x00, 0x01]),
      hash: 'SHA-256',
    },
    true,
    ['encrypt', 'decrypt'],
  );
  const spki = await nativeSubtle.exportKey('spki', keyPair.publicKey);
  return {
    publicKeyPem: toSpkiPem(spki),
    privateKey: keyPair.privateKey,
  };
};

let rsa2048: {
  publicKeyPem: string
  privateKey: CryptoKey
};
let rsa4096: {
  publicKeyPem: string
  privateKey: CryptoKey
};
let ecPublicKeyPem = '';

const decryptWithNativeSubtle = async (
  base64Cipher: string,
  privateKey: CryptoKey = rsa2048.privateKey,
): Promise<string> => {
  const plaintextBuffer = await nativeSubtle.decrypt(
    { name: 'RSA-OAEP' },
    privateKey,
    base64ToBytes(base64Cipher),
  );
  return textDecoder.decode(plaintextBuffer);
};

describe('utils/frontend-encrypt', () => {
  beforeAll(async () => {
    rsa2048 = await generateRsaKeyPair(2048);
    rsa4096 = await generateRsaKeyPair(4096);

    const ecPair = await nativeSubtle.generateKey(
      {
        name: 'ECDSA',
        namedCurve: 'P-256',
      },
      true,
      ['sign', 'verify'],
    );
    ecPublicKeyPem = toSpkiPem(await nativeSubtle.exportKey('spki', ecPair.publicKey));
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('按 UTF-8 正确计算 ASCII 与多字节字符长度', () => {
    expect(getUtf8ByteLength('')).toBe(0);
    expect(getUtf8ByteLength('abc123')).toBe(6);
    expect(getUtf8ByteLength('中文密码')).toBe(12);
    expect(getUtf8ByteLength('🔐')).toBe(4);
  });

  it('Web Crypto 主路径加密结果可被 RSA-OAEP-SHA256 私钥正确解密', async () => {
    const samples = [
      'glpat-AbCdEf_123456!@#$%^&*()',
      '中文密码-含特殊字符🔐',
      'a'.repeat(RSA_OAEP_SHA256_MAX_PLAINTEXT_BYTES),
      '密'.repeat(63), // 189 字节
    ];

    for (const sample of samples) {
      const cipher = await encryptWithRsaOaepSha256(sample, rsa2048.publicKeyPem);
      expect(await decryptWithNativeSubtle(cipher)).toBe(sample);
    }
  });

  it('纯 TypeScript 降级路径（模拟 HTTP 无 crypto.subtle）加密结果可被正确解密', async () => {
    const originalCrypto = globalThis.crypto;
    vi.stubGlobal('crypto', {
      getRandomValues: originalCrypto.getRandomValues.bind(originalCrypto),
      subtle: undefined,
    });

    const samples = [
      'token-http-env-123456',
      '中文密码-HTTP环境测试🔐',
      'x'.repeat(RSA_OAEP_SHA256_MAX_PLAINTEXT_BYTES),
      '密'.repeat(63),
    ];

    for (const sample of samples) {
      const cipher = await encryptWithRsaOaepSha256(sample, rsa2048.publicKeyPem);
      expect(await decryptWithNativeSubtle(cipher)).toBe(sample);
    }
  });

  it('同明文两次加密因 OAEP 随机种子生成不同密文且均能还原', async () => {
    const plain = 'same-password-value';
    const cipher1 = await encryptWithRsaOaepSha256(plain, rsa2048.publicKeyPem, { forceFallback: true });
    const cipher2 = await encryptWithRsaOaepSha256(plain, rsa2048.publicKeyPem, { forceFallback: true });

    expect(cipher1).not.toBe(cipher2);
    expect(await decryptWithNativeSubtle(cipher1)).toBe(plain);
    expect(await decryptWithNativeSubtle(cipher2)).toBe(plain);
  });

  it('支持 4096 位 RSA SPKI 公钥按实际模数推导上限并加密长明文', async () => {
    expect(getMaxPlaintextBytes(rsa2048.publicKeyPem)).toBe(190);
    expect(getMaxPlaintextBytes(rsa4096.publicKeyPem)).toBe(446);
    expect(getMaxPlaintextBytes(undefined)).toBe(RSA_OAEP_SHA256_MAX_PLAINTEXT_BYTES);
    expect(getMaxPlaintextBytes('invalid-pem')).toBe(RSA_OAEP_SHA256_MAX_PLAINTEXT_BYTES);

    const longPlain = 'k'.repeat(220);
    const wrapped = await buildEncryptedFieldValue(
      longPlain,
      {
        enabled: true,
        public_key: rsa4096.publicKeyPem,
      },
      { forceFallback: true },
    );
    expect(isEncryptedFieldValue(wrapped)).toBe(true);
    if (isEncryptedFieldValue(wrapped)) {
      expect(await decryptWithNativeSubtle(wrapped._encrypted_value, rsa4096.privateKey)).toBe(longPlain);
    }
  });

  it('超过单块字节上限（191 字节 ASCII 或 64 个中文字符）时抛出 PLAINTEXT_TOO_LONG', async () => {
    await expect(
      encryptWithRsaOaepSha256('a'.repeat(191), rsa2048.publicKeyPem),
    ).rejects.toMatchObject({
      name: 'FrontendEncryptError',
      code: 'PLAINTEXT_TOO_LONG',
    });

    await expect(
      encryptWithRsaOaepSha256('密'.repeat(64), rsa2048.publicKeyPem, { forceFallback: true }),
    ).rejects.toMatchObject({
      name: 'FrontendEncryptError',
      code: 'PLAINTEXT_TOO_LONG',
    });
  });

  it('非法 PEM 或非 RSA 公钥均抛出 PUBLIC_KEY_INVALID', async () => {
    await expect(
      encryptWithRsaOaepSha256('secret', 'not-a-pem'),
    ).rejects.toMatchObject({
      code: 'PUBLIC_KEY_INVALID',
    });

    await expect(
      encryptWithRsaOaepSha256('secret', '-----BEGIN PUBLIC KEY-----\n***invalid***\n-----END PUBLIC KEY-----'),
    ).rejects.toMatchObject({
      code: 'PUBLIC_KEY_INVALID',
    });

    await expect(
      encryptWithRsaOaepSha256('secret', ecPublicKeyPem),
    ).rejects.toMatchObject({
      code: 'PUBLIC_KEY_INVALID',
    });
  });

  it('非安全上下文且缺少 getRandomValues 时抛出 CRYPTO_UNAVAILABLE', async () => {
    vi.stubGlobal('crypto', {
      subtle: undefined,
    });

    await expect(
      encryptWithRsaOaepSha256('secret', rsa2048.publicKeyPem),
    ).rejects.toMatchObject({
      code: 'CRYPTO_UNAVAILABLE',
    });
  });

  it('buildEncryptedFieldValue 在未开启加密或空字符串时原样返回明文', async () => {
    expect(await buildEncryptedFieldValue('plain-pass', undefined)).toBe('plain-pass');
    expect(await buildEncryptedFieldValue('plain-pass', { enabled: false })).toBe('plain-pass');
    expect(await buildEncryptedFieldValue('', {
      enabled: true,
      public_key: rsa2048.publicKeyPem,
    })).toBe('');
  });

  it('buildEncryptedFieldValue 在开启加密且非空时返回加密包装对象', async () => {
    const result = await buildEncryptedFieldValue('my-git-token', {
      enabled: true,
      public_key: rsa2048.publicKeyPem,
    });

    expect(isEncryptedFieldValue(result)).toBe(true);
    if (isEncryptedFieldValue(result)) {
      expect(result._encrypted).toBe(true);
      expect(await decryptWithNativeSubtle(result._encrypted_value)).toBe('my-git-token');
    }
  });

  it('buildEncryptedFieldValue 在开启加密但缺失公钥时抛出 PUBLIC_KEY_MISSING', async () => {
    await expect(
      buildEncryptedFieldValue('my-git-token', { enabled: true }),
    ).rejects.toBeInstanceOf(FrontendEncryptError);

    await expect(
      buildEncryptedFieldValue('my-git-token', {
        enabled: true,
        public_key: '   ',
      }),
    ).rejects.toMatchObject({
      code: 'PUBLIC_KEY_MISSING',
    });
  });
});
