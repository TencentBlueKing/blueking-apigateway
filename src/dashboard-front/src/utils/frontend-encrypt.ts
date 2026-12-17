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

import type { IFrontendEncryptConfig } from '@/services/types/platform/setting';
import type { IEncryptedFieldValue } from '@/services/types/utils';

export type {
  IEncryptedFieldValue,
  IFrontendEncryptConfig,
};

export type FrontendEncryptErrorCode
  = | 'PUBLIC_KEY_MISSING'
    | 'PUBLIC_KEY_INVALID'
    | 'PLAINTEXT_TOO_LONG'
    | 'CRYPTO_UNAVAILABLE'
    | 'ENCRYPT_FAILED';

export interface IRsaEncryptOptions {
  /** 强制使用纯 TypeScript 降级实现（主要用于单元测试覆盖 HTTP 场景） */
  forceFallback?: boolean
}

export class FrontendEncryptError extends Error {
  readonly code: FrontendEncryptErrorCode;

  constructor(code: FrontendEncryptErrorCode, message?: string) {
    super(message ?? code);
    this.name = 'FrontendEncryptError';
    this.code = code;
  }
}

/** 2048 位 RSA-OAEP (SHA-256) 单块明文最大字节数：256 - 2 * 32 - 2 = 190 */
export const RSA_OAEP_SHA256_MAX_PLAINTEXT_BYTES = 190;

const SHA256_HASH_LENGTH = 32;
const PEM_PUBLIC_KEY_RE = /^-----BEGIN PUBLIC KEY-----([\s\S]+?)-----END PUBLIC KEY-----$/;
const BASE64_RE = /^[A-Za-z0-9+/]+={0,2}$/;

/** rsaEncryption OID: 1.2.840.113549.1.1.1 */
const RSA_ENCRYPTION_OID = new Uint8Array([0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x01, 0x01]);

const textEncoder = new TextEncoder();

interface IDerNode {
  tag: number
  contentStart: number
  contentEnd: number
  nextOffset: number
}

interface IParsedRsaPublicKey {
  modulus: bigint
  exponent: bigint
  modulusByteLength: number
}

/** 计算字符串的 UTF-8 字节长度 */
export const getUtf8ByteLength = (value: string): number => textEncoder.encode(value).byteLength;

/**
 * 按 SPKI PEM 公钥的实际模数推导 RSA-OAEP (SHA-256) 单块明文最大字节数；
 * 未提供公钥或公钥格式无法解析时回退为 2048 位默认上限（190 字节）。
 */
export const getMaxPlaintextBytes = (publicKeyPem?: string): number => {
  if (!publicKeyPem?.trim()) {
    return RSA_OAEP_SHA256_MAX_PLAINTEXT_BYTES;
  }
  try {
    const rsaKey = parseRsaPublicKeyFromSpki(pemToDerBytes(publicKeyPem));
    return rsaKey.modulusByteLength - 2 * SHA256_HASH_LENGTH - 2;
  }
  catch {
    return RSA_OAEP_SHA256_MAX_PLAINTEXT_BYTES;
  }
};

/** 判断提交值是否为后端约定的加密包装对象 */
export const isEncryptedFieldValue = (value: unknown): value is IEncryptedFieldValue => (
  typeof value === 'object'
  && value !== null
  && (value as Record<string, unknown>)._encrypted === true
  && typeof (value as Record<string, unknown>)._encrypted_value === 'string'
  && (value as Record<string, unknown>)._encrypted_value !== ''
);

const decodeBase64 = (base64: string): Uint8Array<ArrayBuffer> => {
  if (!base64 || base64.length % 4 !== 0 || !BASE64_RE.test(base64)) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Invalid Base64 content in PEM public key');
  }
  try {
    const binary = atob(base64);
    const bytes = new Uint8Array(new ArrayBuffer(binary.length));
    for (let i = 0; i < binary.length; i += 1) {
      bytes[i] = binary.charCodeAt(i);
    }
    return bytes;
  }
  catch {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Failed to decode PEM public key');
  }
};

const encodeBase64 = (bytes: Uint8Array): string => {
  let binary = '';
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
};

/** 将 SPKI PEM 公钥转换为 DER 字节数组 */
const pemToDerBytes = (pem: string): Uint8Array<ArrayBuffer> => {
  const matched = PEM_PUBLIC_KEY_RE.exec(pem.trim());
  if (!matched) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Public key must be SPKI PEM format');
  }
  const base64Body = matched[1].replace(/\s+/g, '');
  return decodeBase64(base64Body);
};

/** 读取严格 DER TLV 节点 */
const readDerNode = (bytes: Uint8Array, offset: number, limit: number): IDerNode => {
  if (offset + 2 > limit) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Truncated DER structure');
  }

  const tag = bytes[offset];
  const lengthByte = bytes[offset + 1];
  let contentStart = offset + 2;
  let length = 0;

  if (lengthByte < 0x80) {
    length = lengthByte;
  }
  else {
    const numLengthBytes = lengthByte & 0x7f;
    // DER 禁止不定长编码，且长度字节数不超过 4 字节
    if (numLengthBytes === 0 || numLengthBytes > 4 || contentStart + numLengthBytes > limit) {
      throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Invalid DER length encoding');
    }
    if (bytes[contentStart] === 0x00) {
      throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Non-canonical DER length');
    }
    for (let i = 0; i < numLengthBytes; i += 1) {
      length = (length << 8) | bytes[contentStart + i];
    }
    if (length < 0x80) {
      throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Non-minimal DER length');
    }
    contentStart += numLengthBytes;
  }

  const contentEnd = contentStart + length;
  if (contentEnd > limit) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'DER length exceeds boundary');
  }

  return {
    tag,
    contentStart,
    contentEnd,
    nextOffset: contentEnd,
  };
};

const bytesEqual = (a: Uint8Array, b: Uint8Array): boolean => {
  if (a.length !== b.length) {
    return false;
  }
  for (let i = 0; i < a.length; i += 1) {
    if (a[i] !== b[i]) {
      return false;
    }
  }
  return true;
};

/** 解析 DER 正整数为无符号大端字节数组 */
const parseDerPositiveIntegerBytes = (bytes: Uint8Array, node: IDerNode): Uint8Array => {
  if (node.tag !== 0x02) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Expected DER INTEGER');
  }
  const raw = bytes.subarray(node.contentStart, node.contentEnd);
  if (raw.length === 0 || (raw[0] & 0x80) !== 0) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'RSA parameter must be a positive integer');
  }
  if (raw[0] === 0x00) {
    if (raw.length === 1 || (raw[1] & 0x80) === 0) {
      throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Non-canonical DER INTEGER');
    }
    return raw.subarray(1);
  }
  return raw;
};

const bytesToBigInt = (bytes: Uint8Array): bigint => {
  let result = 0n;
  for (let i = 0; i < bytes.length; i += 1) {
    result = (result << 8n) | BigInt(bytes[i]);
  }
  return result;
};

const bigIntToFixedBytes = (value: bigint, length: number): Uint8Array => {
  const bytes = new Uint8Array(length);
  let remaining = value;
  for (let i = length - 1; i >= 0; i -= 1) {
    bytes[i] = Number(remaining & 0xffn);
    remaining >>= 8n;
  }
  if (remaining !== 0n) {
    throw new FrontendEncryptError('ENCRYPT_FAILED', 'Ciphertext integer overflow');
  }
  return bytes;
};

/** 从 SPKI DER 字节中解析 RSA 公钥模数 n 与指数 e */
const parseRsaPublicKeyFromSpki = (derBytes: Uint8Array): IParsedRsaPublicKey => {
  const spkiSeq = readDerNode(derBytes, 0, derBytes.length);
  if (spkiSeq.tag !== 0x30 || spkiSeq.nextOffset !== derBytes.length) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Invalid SPKI outer SEQUENCE');
  }

  // 解析 AlgorithmIdentifier: SEQUENCE { rsaEncryption OID, optional NULL }
  const algSeq = readDerNode(derBytes, spkiSeq.contentStart, spkiSeq.contentEnd);
  if (algSeq.tag !== 0x30) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Invalid AlgorithmIdentifier SEQUENCE');
  }
  const oidNode = readDerNode(derBytes, algSeq.contentStart, algSeq.contentEnd);
  if (
    oidNode.tag !== 0x06
    || !bytesEqual(derBytes.subarray(oidNode.contentStart, oidNode.contentEnd), RSA_ENCRYPTION_OID)
  ) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Public key algorithm is not rsaEncryption');
  }
  if (oidNode.nextOffset < algSeq.contentEnd) {
    const paramsNode = readDerNode(derBytes, oidNode.nextOffset, algSeq.contentEnd);
    if (
      paramsNode.tag !== 0x05
      || paramsNode.contentStart !== paramsNode.contentEnd
      || paramsNode.nextOffset !== algSeq.contentEnd
    ) {
      throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Unexpected RSA AlgorithmIdentifier parameters');
    }
  }

  // 解析 subjectPublicKey BIT STRING（首字节为 unused bits，必须为 0x00）
  const bitStringNode = readDerNode(derBytes, algSeq.nextOffset, spkiSeq.contentEnd);
  if (
    bitStringNode.tag !== 0x03
    || bitStringNode.nextOffset !== spkiSeq.contentEnd
    || bitStringNode.contentEnd - bitStringNode.contentStart < 2
    || derBytes[bitStringNode.contentStart] !== 0x00
  ) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Invalid subjectPublicKey BIT STRING');
  }

  // 解析 RSAPublicKey: SEQUENCE { modulus INTEGER, publicExponent INTEGER }
  const rsaKeyStart = bitStringNode.contentStart + 1;
  const rsaKeyEnd = bitStringNode.contentEnd;
  const rsaSeq = readDerNode(derBytes, rsaKeyStart, rsaKeyEnd);
  if (rsaSeq.tag !== 0x30 || rsaSeq.nextOffset !== rsaKeyEnd) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Invalid RSAPublicKey SEQUENCE');
  }

  const modulusNode = readDerNode(derBytes, rsaSeq.contentStart, rsaSeq.contentEnd);
  const exponentNode = readDerNode(derBytes, modulusNode.nextOffset, rsaSeq.contentEnd);
  if (exponentNode.nextOffset !== rsaSeq.contentEnd) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Trailing bytes in RSAPublicKey');
  }

  const modulusBytes = parseDerPositiveIntegerBytes(derBytes, modulusNode);
  const exponentBytes = parseDerPositiveIntegerBytes(derBytes, exponentNode);
  const modulus = bytesToBigInt(modulusBytes);
  const exponent = bytesToBigInt(exponentBytes);

  if (
    modulusBytes.length <= 2 * SHA256_HASH_LENGTH + 2
    || exponent < 3n
    || (exponent & 1n) === 0n
    || exponent >= modulus
  ) {
    throw new FrontendEncryptError('PUBLIC_KEY_INVALID', 'Invalid RSA public key parameters');
  }

  return {
    modulus,
    exponent,
    modulusByteLength: modulusBytes.length,
  };
};

/** RFC 8017 Section B.2.1: MGF1 (SHA-256) */
const mgf1Sha256 = (
  seed: Uint8Array,
  maskLength: number,
  sha256Fn: (data: Uint8Array) => Uint8Array,
): Uint8Array => {
  const mask = new Uint8Array(maskLength);
  const input = new Uint8Array(seed.length + 4);
  input.set(seed, 0);

  const blocks = Math.ceil(maskLength / SHA256_HASH_LENGTH);
  let offset = 0;

  for (let counter = 0; counter < blocks; counter += 1) {
    input[seed.length] = (counter >>> 24) & 0xff;
    input[seed.length + 1] = (counter >>> 16) & 0xff;
    input[seed.length + 2] = (counter >>> 8) & 0xff;
    input[seed.length + 3] = counter & 0xff;

    const digest = sha256Fn(input);
    const copyLength = Math.min(SHA256_HASH_LENGTH, maskLength - offset);
    mask.set(digest.subarray(0, copyLength), offset);
    offset += copyLength;
  }

  return mask;
};

const xorBytes = (a: Uint8Array, b: Uint8Array): Uint8Array => {
  const output = new Uint8Array(a.length);
  for (let i = 0; i < a.length; i += 1) {
    output[i] = a[i] ^ b[i];
  }
  return output;
};

/** BigInt 二进制快速模幂：base^exponent mod modulus */
const modPow = (base: bigint, exponent: bigint, modulus: bigint): bigint => {
  let result = 1n;
  let currentBase = base % modulus;
  let currentExp = exponent;
  while (currentExp > 0n) {
    if ((currentExp & 1n) === 1n) {
      result = (result * currentBase) % modulus;
    }
    currentExp >>= 1n;
    currentBase = (currentBase * currentBase) % modulus;
  }
  return result;
};

/** 使用原生 Web Crypto API 执行 RSA-OAEP (SHA-256) 加密 */
const encryptWithWebCrypto = async (
  plaintextBytes: Uint8Array<ArrayBuffer>,
  spkiDerBytes: Uint8Array<ArrayBuffer>,
): Promise<string> => {
  const subtle = globalThis.crypto?.subtle;
  if (!subtle) {
    throw new FrontendEncryptError('CRYPTO_UNAVAILABLE', 'Web Crypto API is unavailable');
  }
  try {
    const cryptoKey = await subtle.importKey(
      'spki',
      spkiDerBytes,
      {
        name: 'RSA-OAEP',
        hash: 'SHA-256',
      },
      false,
      ['encrypt'],
    );
    const encryptedBuffer = await subtle.encrypt(
      { name: 'RSA-OAEP' },
      cryptoKey,
      plaintextBytes,
    );
    return encodeBase64(new Uint8Array(encryptedBuffer));
  }
  catch (err) {
    if (err instanceof FrontendEncryptError) {
      throw err;
    }
    throw new FrontendEncryptError('ENCRYPT_FAILED', 'Web Crypto RSA-OAEP encryption failed');
  }
};

/**
 * 纯 TypeScript RSA-OAEP (SHA-256 / MGF1-SHA256 / 空 label) 降级实现，
 * 用于非 HTTPS 环境下 crypto.subtle 不可用的场景（依赖原生 BigInt 与 crypto.getRandomValues）。
 */
const encryptWithPureJs = async (
  plaintextBytes: Uint8Array,
  rsaKey: IParsedRsaPublicKey,
): Promise<string> => {
  if (typeof globalThis.crypto?.getRandomValues !== 'function') {
    throw new FrontendEncryptError('CRYPTO_UNAVAILABLE', 'crypto.getRandomValues is unavailable');
  }

  const { sha256 } = await import('@noble/hashes/sha2.js');

  const k = rsaKey.modulusByteLength;
  const hLen = SHA256_HASH_LENGTH;
  const mLen = plaintextBytes.byteLength;
  const psLen = k - mLen - 2 * hLen - 2;

  if (psLen < 0) {
    throw new FrontendEncryptError('PLAINTEXT_TOO_LONG', 'Plaintext exceeds RSA-OAEP block size');
  }

  // RFC 8017 Section 7.1.1: EME-OAEP 编码（空 label）
  const lHash = sha256(new Uint8Array(0));
  const dbLength = k - hLen - 1;
  const db = new Uint8Array(dbLength);
  db.set(lHash, 0);
  db[hLen + psLen] = 0x01;
  db.set(plaintextBytes, hLen + psLen + 1);

  const seed = new Uint8Array(hLen);
  globalThis.crypto.getRandomValues(seed);

  const dbMask = mgf1Sha256(seed, dbLength, sha256);
  const maskedDB = xorBytes(db, dbMask);
  const seedMask = mgf1Sha256(maskedDB, hLen, sha256);
  const maskedSeed = xorBytes(seed, seedMask);

  const em = new Uint8Array(k);
  em[0] = 0x00;
  em.set(maskedSeed, 1);
  em.set(maskedDB, 1 + hLen);

  const m = bytesToBigInt(em);
  if (m >= rsaKey.modulus) {
    throw new FrontendEncryptError('ENCRYPT_FAILED', 'Encoded message out of RSA modulus range');
  }
  const c = modPow(m, rsaKey.exponent, rsaKey.modulus);
  const cipherBytes = bigIntToFixedBytes(c, k);
  return encodeBase64(cipherBytes);
};

/**
 * 使用后端下发的 SPKI PEM 公钥执行 RSA-OAEP (SHA-256) 单块加密，输出 Base64 密文。
 * 安全上下文优先使用浏览器原生 Web Crypto API，非安全上下文（如纯 HTTP 部署）自动降级为纯 TypeScript 实现。
 */
export const encryptWithRsaOaepSha256 = async (
  plaintext: string,
  publicKeyPem: string,
  options: IRsaEncryptOptions = {},
): Promise<string> => {
  const spkiDerBytes = pemToDerBytes(publicKeyPem);
  const rsaKey = parseRsaPublicKeyFromSpki(spkiDerBytes);

  const encoded = textEncoder.encode(plaintext);
  const plaintextBytes = new Uint8Array(new ArrayBuffer(encoded.byteLength));
  plaintextBytes.set(encoded);

  const keyMaxPlaintextBytes = rsaKey.modulusByteLength - 2 * SHA256_HASH_LENGTH - 2;
  if (plaintextBytes.byteLength > keyMaxPlaintextBytes) {
    throw new FrontendEncryptError(
      'PLAINTEXT_TOO_LONG',
      `Plaintext byte length (${plaintextBytes.byteLength}) exceeds limit (${keyMaxPlaintextBytes})`,
    );
  }

  const canUseWebCrypto = !options.forceFallback
    && typeof globalThis.crypto?.subtle?.importKey === 'function'
    && typeof globalThis.crypto?.subtle?.encrypt === 'function';

  if (canUseWebCrypto) {
    return encryptWithWebCrypto(plaintextBytes, spkiDerBytes);
  }

  return encryptWithPureJs(plaintextBytes, rsaKey);
};

/**
 * 按后端约定生成字段提交值：
 * - 未开启加密或明文为空字符串时，原样返回明文字符串；
 * - 已开启加密且明文非空时，校验长度上限后返回 { _encrypted: true, _encrypted_value }。
 */
export const buildEncryptedFieldValue = async (
  plaintext: string,
  encryptConfig?: IFrontendEncryptConfig,
  options: IRsaEncryptOptions = {},
): Promise<string | IEncryptedFieldValue> => {
  if (!encryptConfig?.enabled || plaintext === '') {
    return plaintext;
  }

  if (!encryptConfig.public_key?.trim()) {
    throw new FrontendEncryptError('PUBLIC_KEY_MISSING', 'Frontend encryption is enabled without a public key');
  }

  const encryptedValue = await encryptWithRsaOaepSha256(plaintext, encryptConfig.public_key, options);
  return {
    _encrypted: true,
    _encrypted_value: encryptedValue,
  };
};
