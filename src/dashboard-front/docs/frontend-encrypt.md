# 前端字段加密提交

> 本文件归属 `src/dashboard-front/`，说明基于后端下发 RSA 公钥的前端字段加密协议、HTTP/HTTPS 双路径实现、业务接入规范与验证方式。核心入口见 [AGENTS.md](../AGENTS.md)。

---

## 1. 配置来源与传输协议

### 环境变量下发

前端加密开关与公钥由 `GET /settings/env-vars/`（`getEnvVars`）的 `FRONTEND_ENCRYPT` 字段下发，并在应用启动阶段缓存在 [useEnv](../src/stores/useEnv.ts) 中（默认 `{ enabled: false }`）：

```json
// 未开启加密
{
  "FRONTEND_ENCRYPT": {
    "enabled": false
  }
}

// 已开启加密（public_key 仅在 enabled 为 true 时返回）
{
  "FRONTEND_ENCRYPT": {
    "enabled": true,
    "public_key": "-----BEGIN PUBLIC KEY-----\n...\n-----END PUBLIC KEY-----"
  }
}
```

### 字段提交格式

支持加密的字段在请求 DTO 中定义为联合类型 `string | IEncryptedFieldValue`（`IEncryptedFieldValue` 为 `{ _encrypted: true; _encrypted_value: string }`）：

- **`FRONTEND_ENCRYPT.enabled` 为 `false`，或字段值为空字符串 `""`**：保持原样提交明文字符串。
- **`FRONTEND_ENCRYPT.enabled` 为 `true` 且字段值非空**：加密后提交包装对象：

```json
{
  "_encrypted": true,
  "_encrypted_value": "<Base64 密文>"
}
```

### 加密算法参数

| 参数项 | 约定 |
| --- | --- |
| 算法 / 填充 | `RSA-OAEP` |
| 哈希算法（含 MGF1） | `SHA-256`（label 为空） |
| 公钥格式 | SPKI PEM（`-----BEGIN PUBLIC KEY-----`） |
| 明文编码 | UTF-8 |
| 密文格式 | Base64 字符串 |
| 分段加密 | 不支持（单块加密；按实际公钥模数推导上限 `modulusBytes - 66`，2048 位密钥为 **190 字节**，超长由前端拦截提示） |

---

## 2. 双路径实现与 HTTP 兼容

核心工具位于 [src/utils/frontend-encrypt.ts](../src/utils/frontend-encrypt.ts)，保持纯无状态且同时兼容 HTTPS 与纯 HTTP 部署环境：

1. **安全上下文主路径（HTTPS / `localhost`）**：检测到 `globalThis.crypto?.subtle?.importKey` 与 `encrypt` 可用时，直接走浏览器原生 Web Crypto API，零额外脚本下载。
2. **非安全上下文降级路径（纯 HTTP 内网域名或 IP）**：`window.crypto.subtle` 不可用时，自动切换为纯 TypeScript 实现：
   - 严格解析 SPKI DER 提取 RSA 模数 `n` 与公钥指数 `e`（校验 `rsaEncryption` OID 与 DER 编码规范）；
   - 使用 `crypto.getRandomValues` 生成 32 字节随机种子（纯 HTTP 环境下仍原生可用）；
   - 通过动态 `import('@noble/hashes/sha2.js')` 按需加载 SHA-256 计算 RFC 8017 OAEP / MGF1-SHA256 填充；
   - 使用原生 `BigInt` 快速模幂完成单块加密并输出标准 Base64。
3. **构建产物与首屏体积**：`@noble/hashes/sha2.js` 仅作为独立动态 chunk 按需加载（未压缩约 6 KB），不进入首屏，HTTPS 环境下不会触发该 chunk 请求。

> **选型约束**：不要替换为 `jsencrypt`（其仅支持 `RSAES-PKCS1-v1_5`，不满足 `RSA-OAEP + SHA-256` 协议）。

---

## 3. 新字段接入规范

后续有新表单字段需要支持后端公钥加密提交时，按以下 5 步接入：

1. **分离表单态与提交 DTO 类型**：
   - 组件内部 `v-model` 绑定的表单状态保持纯 `string`；
   - 协议类型归属接口层（`IFrontendEncryptConfig` 位于 [setting.ts](../src/services/types/platform/setting.ts)，`IEncryptedFieldValue` 位于 [utils.ts](../src/services/types/utils.ts)）；业务 `InputSLZ` 直接引用 `@/services/types/utils` 的 `IEncryptedFieldValue` 声明联合类型 `string | IEncryptedFieldValue`。
2. **输入框属性与长度校验**：
   - 密码类 `<BkInput>` 补充 `type="password"`；
   - 在表单 `rules` 中添加长度校验规则，**必须使用 `getUtf8ByteLength(value)` 按 UTF-8 字节数与 `getMaxPlaintextBytes(publicKey)` 推导的上限校验**（不要用 `value.length`，多字节中文/Emoji 会超过单块字节上限）。
3. **提交前构造副本加密与取消代际保护**：
   - 使用 `buildEncryptedFieldValue(value, envStore.env.FRONTEND_ENCRYPT)` 构造提交字段；
   - 必须浅拷贝外层对象后再替换目标字段，禁止原地改写表单响应式数据；
   - 维护提交代际并在取消/卸载时递增，在 `await buildEncryptedFieldValue(...)` 返回后检查代际与卸载标记，避免取消或离页后仍继续提交请求或跳转。
4. **失败阻断与在途配置刷新等待**：
   - 当 `FRONTEND_ENCRYPT.enabled` 为 `true` 但缺失公钥、公钥无效、明文超长或加密抛错时，统一捕获 `FrontendEncryptError` 并提示用户阻断提交，**严禁静默回退为明文发送**；
   - 若因公钥配置异常（`PUBLIC_KEY_MISSING` / `PUBLIC_KEY_INVALID`）或后端返回 `400 INVALID_ARGUMENT` 导致失败，触发并缓存 `envStore.fetchEnv()` 刷新 Promise；下一次点击提交前若刷新仍在途，先等待刷新完成再读取最新配置。
5. **同步国际化词条**：新增提示文案须同步维护 [cn.json](../src/locales/cn.json) 与 [en.json](../src/locales/en.json)（保持同行号）。

### 最小接入示例

```ts
import { Message } from 'bkui-vue';
import { getStructuredApiError } from '@/utils/error';
import {
  FrontendEncryptError,
  buildEncryptedFieldValue,
  getMaxPlaintextBytes,
  getUtf8ByteLength,
  isEncryptedFieldValue,
} from '@/utils/frontend-encrypt';

const maxBytes = computed(() => getMaxPlaintextBytes(envStore.env.FRONTEND_ENCRYPT?.public_key));

// 1. 表单校验规则（开启加密时按 UTF-8 字节数校验）
const passwordRules = [
  {
    validator: (value: string) => {
      if (!envStore.env.FRONTEND_ENCRYPT?.enabled || !value) {
        return true;
      }
      return getUtf8ByteLength(value) <= maxBytes.value;
    },
    message: () => t('密码长度不能超过 {max} 字节', { max: maxBytes.value }),
    trigger: 'change',
  },
];

// 2. 提交前加密副本并处理配置刷新
let usedEncrypted = false;
let submitPayload;
try {
  const encryptedPassword = await buildEncryptedFieldValue(
    rawForm.password,
    envStore.env.FRONTEND_ENCRYPT,
  );
  usedEncrypted = isEncryptedFieldValue(encryptedPassword);
  submitPayload = {
    ...rawForm,
    password: encryptedPassword,
  };
}
catch (err) {
  if (
    err instanceof FrontendEncryptError
    && (err.code === 'PUBLIC_KEY_MISSING' || err.code === 'PUBLIC_KEY_INVALID')
  ) {
    void envStore.fetchEnv().catch(() => undefined);
  }
  Message({
    message: err instanceof FrontendEncryptError && err.code === 'PLAINTEXT_TOO_LONG'
      ? t('密码长度不能超过 {max} 字节', { max: maxBytes.value })
      : t('密码加密失败，请刷新页面后重试'),
    theme: 'error',
  });
  return;
}

try {
  await submitApi(submitPayload);
}
catch (err) {
  if (usedEncrypted && getStructuredApiError(err)?.code === 'INVALID_ARGUMENT') {
    void envStore.fetchEnv().catch(() => undefined);
  }
}
```

---

## 4. 已接入场景清单

| 业务场景 | 后端接口 | 加密字段路径 | 前端页面 | 对应测试 |
| --- | --- | --- | --- | --- |
| 创建可编程网关（EE 版） | `POST /gateways/` | `programmable_gateway_git_info.password` | [CreateGateway.vue](../src/views/home/CreateGateway.vue) | [create-gateway-git-encrypt.spec.ts](../src/views/home/__tests__/create-gateway-git-encrypt.spec.ts) |

---

## 5. 测试验证

执行定向单测可同时验证原生 Web Crypto 主路径与模拟纯 HTTP（`crypto.subtle = undefined` / `forceFallback: true`）降级路径的 RSA-OAEP-SHA256 双向加解密一致性：

```bash
pnpm exec vitest run --project unit \
  src/utils/__tests__/frontend-encrypt.spec.ts \
  src/views/home/__tests__/create-gateway-git-encrypt.spec.ts
```

新增接入场景时，建议覆盖以下用例：
- `enabled: false` 与空字符串保持明文提交；
- 纯 HTTP（stub `crypto.subtle: undefined`）与 HTTPS 环境下密文均可被 `RSA-OAEP + SHA-256` 私钥还原；
- 多字节 UTF-8 字符（如 63 个中文 = 189 字节通过、64 个中文 = 192 字节拦截）边界校验；
- 缺公钥阻断提交（不回退明文）以及 `INVALID_ARGUMENT` 失败后保留表单输入并刷新 `useEnv`。
