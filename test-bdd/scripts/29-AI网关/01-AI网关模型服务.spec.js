// @generated from: test-bdd/cases/29-AI网关/01-AI网关模型服务.md

const { test, expect, chromium } = require('../../runtime/bdd-test');
const {
  login,
  pageApiGet,
  pageApiPost,
  pageApiPut,
  pageApiDelete,
  unwrapApiData,
  unwrapApiResults,
  createTestName,
  createTestIdentifier,
  getGatewayId,
  BASE_URL,
} = require('../../runtime/helpers');

const { deleteOwnedGateway } = require('../../runtime/test-data');

const DEEPSEEK_API_KEY = process.env.TEST_BDD_DEEPSEEK_API_KEY || '';

// The API validates and stores configuration without connecting to a model.
// Never send a placeholder to the connectivity endpoint or publish it.
const configKey = DEEPSEEK_API_KEY || 'bdd-placeholder-no-provider-access';

// Shared state across tests (workers: 1, sequential)
let aiGatewayId;
let aiGatewayName;
let prodStageId;
let deepseekBackendId;
let aiResourceId;
let versionId;
let versionLabel;

// Backend names: ^[a-zA-Z][a-zA-Z0-9-]{0,19}$  → hyphens, max 20 chars
function backendName(prefix) {
  return createTestName(prefix, { maxLength: 19 });
}

// Resource names: ^[a-zA-Z][a-zA-Z0-9_]{0,255}$  → underscores
function resourceName(prefix) {
  return createTestIdentifier(prefix);
}

function deepseekConfig(stageId, overrides = {}) {
  const { timeout = 298, ...instanceOverrides } = overrides;
  return {
    stage_id: stageId,
    timeout,
    instances: [{
      name: 'primary', priority: 10, provider: 'deepseek',
      api_key: configKey, model_options: { temperature: 0.7 },
      ...instanceOverrides,
    }],
  };
}

function openaiCompatibleConfig(stageId) {
  return {
    stage_id: stageId, timeout: 300,
    instances: [{
      name: 'primary', priority: 10, provider: 'openai-compatible',
      endpoint: 'https://api.example.com/v1/chat/completions',
      auth_header: { name: 'Authorization', value: 'Bearer sk-testcompatible' },
    }],
  };
}

function aiResourcePayload(backendId, overrides = {}) {
  return {
    name: resourceName('ai_res'),
    description: 'AI resource BDD test',
    kind: 'ai',
    method: 'POST',
    path: `/chat/completions`,
    match_subpath: false,
    is_public: true,
    allow_apply_permission: true,
    backend: { id: backendId, config: {} },
    auth_config: {
      app_verified_required: true,
      auth_verified_required: true,
      resource_perm_required: false,
    },
    label_ids: [],
    ...overrides,
  };
}

// All mutating API calls use allowFailure to avoid unhandled throws that cause test timeouts.
// We inspect the response manually.
async function apiPost(page, path, data) {
  return pageApiPost(page, path, data, { allowFailure: true, retryHtml500: false });
}
async function apiPut(page, path, data) {
  return pageApiPut(page, path, data, { allowFailure: true, retryHtml500: false });
}
async function apiDelete(page, path) {
  return pageApiDelete(page, path, null, { allowFailure: true, retryHtml500: false });
}
async function apiGet(page, path, query) {
  const response = await pageApiGet(page, path, query, { allowFailure: true, retryHtml500: false });
  expectOk(response, `GET ${path}`);
  return response;
}

function bodyStr(resp) {
  const body = typeof resp.data === 'string' ? resp.data : JSON.stringify(resp.data);
  return DEEPSEEK_API_KEY ? body?.replaceAll(DEEPSEEK_API_KEY, '[redacted]') : body;
}

function expectOk(resp, context) {
  expect(resp.ok, `${context}: expected success but got ${resp.status} ${resp.statusText}: ${bodyStr(resp)}`).toBe(true);
}

function expectValidationError(resp, context) {
  expect(resp.status, `${context}: expected validation failure`).toBe(400);
  expect(resp.data.error?.code, context).toBe('INVALID_ARGUMENT');
}

test.describe('功能: AI 网关 - 模型服务全链路', () => {
  test.describe.configure({ mode: 'serial' });
  test.beforeAll(async () => {
    const browser = await chromium.launch();
    const context = await browser.newContext();
    const page = await context.newPage();
    try {
      await login(page);
      await page.goto(BASE_URL);
      await page.waitForTimeout(2000);

      aiGatewayName = createTestName('bkai-bdd');
      const createResp = await apiPost(page, '/gateways/', {
        name: aiGatewayName,
        description: 'AI Gateway BDD test',
        maintainers: ['admin'],
        is_public: false,
        kind: 2,
        tenant_mode: 'single',
        tenant_id: 'default',
      });
      expectOk(createResp, 'create AI gateway');
      const created = unwrapApiData(createResp);
      expect(created.id).toBeTruthy();
      aiGatewayId = String(created.id);

      const stagesResp = await apiGet(page, `/gateways/${aiGatewayId}/stages/`);
      const stages = unwrapApiResults(stagesResp);
      const prod = stages.find((s) => s.name === 'prod') || stages[0];
      expect(prod, 'AI gateway must have a stage').toBeTruthy();
      prodStageId = prod.id;

      console.log(`[AI-BDD] AI gateway: ${aiGatewayName} (ID: ${aiGatewayId}), prod stage: ${prodStageId}`);
    } finally {
      await browser.close();
    }
  });

  test.afterAll(async () => {
    if (!aiGatewayId) return;
    const browser = await chromium.launch();
    const context = await browser.newContext();
    const page = await context.newPage();
    try {
      await login(page);
      await page.goto(BASE_URL);
      await page.waitForTimeout(2000);
      await deleteOwnedGateway(page, { id: aiGatewayId, name: aiGatewayName });
    } finally {
      await browser.close();
    }
  });

  test.beforeEach(async ({ page }) => {
    await page.goto(BASE_URL);
    await page.waitForTimeout(1000);
  });

  // ==================== AI Gateway ====================

  test('场景: 创建AI网关', async ({ page }) => {
    const resp = await apiGet(page, '/gateways/', { keyword: aiGatewayName });

    const gateways = unwrapApiResults(resp);
    const gw = gateways.find((g) => g.name === aiGatewayName);
    expect(gw, `AI gateway ${aiGatewayName} not found in list`).toBeTruthy();
    expect(String(gw.kind)).toBe('2');
  });

  // ==================== AI Backend CRUD ====================

  test('场景: 创建模型服务（DeepSeek）', async ({ page }) => {
    const name = backendName('ds-backend');
    const resp = await apiPost(page, `/gateways/${aiGatewayId}/backends/`, {
      name,
      description: 'DeepSeek model service',
      type: 'http',
      kind: 'ai',
      configs: [deepseekConfig(prodStageId)],
    });

    expectOk(resp, 'create deepseek backend');

    const listResp = await apiGet(page, `/gateways/${aiGatewayId}/backends/`);
    const backends = unwrapApiResults(listResp);
    const created = backends.find((b) => b.name === name);
    expect(created, `backend ${name} not in list`).toBeTruthy();
    expect(created.kind).toBe('ai');
    deepseekBackendId = created.id;
  });

  test('场景: 创建模型服务（OpenAI Compatible）', async ({ page }) => {
    const name = backendName('oai-backend');
    const resp = await apiPost(page, `/gateways/${aiGatewayId}/backends/`, {
      name,
      description: 'OpenAI-compatible model service',
      type: 'http',
      kind: 'ai',
      configs: [openaiCompatibleConfig(prodStageId)],
    });

    expectOk(resp, 'create openai-compatible backend');

    const listResp = await apiGet(page, `/gateways/${aiGatewayId}/backends/`);
    const backends = unwrapApiResults(listResp);
    const created = backends.find((b) => b.name === name);
    expect(created, 'Created OpenAI-compatible service must be persisted').toBeTruthy();
    const detail = unwrapApiData(await apiGet(page, `/gateways/${aiGatewayId}/backends/${created.id}/`));
    expect(detail.configs[0].instances[0].provider).toBe('openai-compatible');
    expect(detail.configs[0].instances[0].endpoint).toBe('https://api.example.com/v1/chat/completions');
    expectOk(await apiDelete(page, `/gateways/${aiGatewayId}/backends/${created.id}/`), 'cleanup OpenAI-compatible backend');
  });

  test('场景: 查询模型服务列表与详情', async ({ page }) => {
    const listResp = await apiGet(page, `/gateways/${aiGatewayId}/backends/`);

    const backends = unwrapApiResults(listResp);
    const found = backends.find((b) => b.id === deepseekBackendId);
    expect(found, `deepseek backend ${deepseekBackendId} not in list`).toBeTruthy();
    expect(found.kind).toBe('ai');

    const detailResp = await apiGet(page, `/gateways/${aiGatewayId}/backends/${deepseekBackendId}/`);

    expectOk(detailResp, 'backend detail');
    const detail = unwrapApiData(detailResp);
    expect(detail.kind).toBe('ai');
    expect(detail.configs.length).toBeGreaterThanOrEqual(1);
    const cfg = detail.configs[0];
    expect(cfg.instances).toHaveLength(1);
    expect(cfg.instances[0].provider).toBe('deepseek');
    expect(cfg.timeout).toBe(298);
    expect(cfg.instances[0].api_key, 'api_key should be masked').toBeTruthy();
    const maskedKey = cfg.instances[0].api_key;
    const expectedMask = configKey.length < 4 ? '****' : `${configKey.slice(0, 2)}****${configKey.slice(-2)}`;
    expect(maskedKey !== configKey && maskedKey === expectedMask, 'Expected only the display mask').toBe(true);
  });

  test('场景: 编辑模型服务', async ({ page }) => {
    const path = `/gateways/${aiGatewayId}/backends/${deepseekBackendId}/`;
    const detail = unwrapApiData(await apiGet(page, path));
    const mask = detail.configs[0].instances[0].api_key;
    const description = `Updated ${Date.now()}`;
    const updated = await apiPut(page, path, {
      name: detail.name, description, type: 'http', kind: 'ai',
      configs: [deepseekConfig(prodStageId, { timeout: 200, api_key: mask })],
    });
    expectOk(updated, 'update using the unchanged credential mask');
    expect(unwrapApiData(await apiGet(page, path))).toMatchObject({
      description, configs: [{ stage: { id: prodStageId }, timeout: 200, instances: [{ name: 'primary', api_key: mask }] }],
    });
  });

  test('场景: 更名实例不能复用旧掩码', async ({ page }) => {
    const path = `/gateways/${aiGatewayId}/backends/${deepseekBackendId}/`;
    const before = unwrapApiData(await apiGet(page, path));
    const mask = before.configs[0].instances[0].api_key;
    const rejected = await apiPut(page, path, {
      name: before.name, description: 'Must not be saved', type: 'http', kind: 'ai',
      configs: [deepseekConfig(prodStageId, { name: 'renamed', timeout: 200, api_key: mask })],
    });
    expectValidationError(rejected, 'masked credential belongs to the previous instance');
    expect(bodyStr(rejected)).toContain('掩码无法恢复');
    expect(unwrapApiData(await apiGet(page, path))).toEqual(before);
  });

  test('场景: 模型列表接口需要正向代理', async () => {
    test.skip(true, '缺少隔离的代理/模型服务请求计数夹具；不能声称已验证零出站请求');
  });

  test('场景: 删除模型服务', async ({ page }) => {
    const name = backendName('del-backend');
    const createResp = await apiPost(page, `/gateways/${aiGatewayId}/backends/`, {
      name,
      description: 'for deletion test',
      type: 'http',
      kind: 'ai',
      configs: [deepseekConfig(prodStageId)],
    });
    expectOk(createResp, 'create backend for deletion');
    const backends = unwrapApiResults(await apiGet(page, `/gateways/${aiGatewayId}/backends/`));
    const created = backends.find((b) => b.name === name);
    expect(created).toBeTruthy();

    const delResp = await apiDelete(page, `/gateways/${aiGatewayId}/backends/${created.id}/`);

    expectOk(delResp, 'delete backend');

    const afterDelete = unwrapApiResults(await apiGet(page, `/gateways/${aiGatewayId}/backends/`));
    expect(afterDelete.find((b) => b.id === created.id)).toBeUndefined();
  });

  // ==================== AI Backend Boundary Cases ====================

  test('场景: 普通网关不支持模型服务', async ({ page }) => {
    const stdGatewayId = getGatewayId();
    const resp = await apiPost(page, `/gateways/${stdGatewayId}/backends/`, {
      name: backendName('std-ai-be'),
      description: 'should fail',
      type: 'http',
      kind: 'ai',
      configs: [deepseekConfig(prodStageId)],
    });

    expectValidationError(resp, 'create AI backend on standard gateway');
    expect(bodyStr(resp)).toContain('普通网关不支持模型服务');
  });

  test('场景: 模型服务provider与必填字段校验', async ({ page }) => {
    // Invalid provider
    const r1 = await apiPost(page, `/gateways/${aiGatewayId}/backends/`, {
      name: backendName('badprov'),
      type: 'http',
      kind: 'ai',
      configs: [{ stage_id: prodStageId, timeout: 300, instances: [{ name: 'primary', provider: 'not-a-provider', api_key: 'sk-test' }] }],
    });

    expectValidationError(r1, 'invalid provider');
    expect(bodyStr(r1)).toContain('provider');

    // deepseek without api_key
    const r2 = await apiPost(page, `/gateways/${aiGatewayId}/backends/`, {
      name: backendName('nokey'),
      type: 'http',
      kind: 'ai',
      configs: [{ stage_id: prodStageId, timeout: 300, instances: [{ name: 'primary', provider: 'deepseek' }] }],
    });

    expectValidationError(r2, 'deepseek without api_key');
    expect(bodyStr(r2)).toContain('api_key');

    // openai-compatible without endpoint
    const r3 = await apiPost(page, `/gateways/${aiGatewayId}/backends/`, {
      name: backendName('noendpoint'),
      type: 'http',
      kind: 'ai',
      configs: [{ stage_id: prodStageId, timeout: 300, instances: [{ name: 'primary', provider: 'openai-compatible' }] }],
    });

    expectValidationError(r3, 'openai-compatible without endpoint');
    expect(bodyStr(r3)).toContain('endpoint');
  });

  test('场景: 模型服务timeout范围校验', async ({ page }) => {
    const r1 = await apiPost(page, `/gateways/${aiGatewayId}/backends/`, {
      name: backendName('timeout0'),
      type: 'http',
      kind: 'ai',
      configs: [deepseekConfig(prodStageId, { timeout: 0 })],
    });

    expectValidationError(r1, 'timeout=0');
    expect(bodyStr(r1)).toContain('timeout');

    const r2 = await apiPost(page, `/gateways/${aiGatewayId}/backends/`, {
      name: backendName('timeout301'),
      type: 'http',
      kind: 'ai',
      configs: [deepseekConfig(prodStageId, { timeout: 301 })],
    });

    expectValidationError(r2, 'timeout=301');
    expect(bodyStr(r2)).toContain('timeout');
  });

  test('场景: 模型服务kind不可变', async ({ page }) => {
    const detail = unwrapApiData(await apiGet(page, `/gateways/${aiGatewayId}/backends/${deepseekBackendId}/`));
    const resp = await apiPut(page, `/gateways/${aiGatewayId}/backends/${deepseekBackendId}/`, {
      name: detail.name,
      description: 'try change kind',
      type: 'http',
      kind: 'standard',
      configs: [deepseekConfig(prodStageId)],
    });

    expectValidationError(resp, 'change backend kind');
    expect(bodyStr(resp)).toContain('不能修改');
  });

  // ==================== AI Resource CRUD ====================

  test('场景: 创建模型代理API', async ({ page }) => {
    const payload = aiResourcePayload(deepseekBackendId, {
      name: resourceName('chat_completions'),
      path: '/chat/completions',
    });
    const resp = await apiPost(page, `/gateways/${aiGatewayId}/resources/`, payload);

    expectOk(resp, 'create AI resource');

    const resources = unwrapApiResults(await apiGet(page, `/gateways/${aiGatewayId}/resources/`));
    const created = resources.find((r) => r.name === payload.name);
    expect(created, `AI resource ${payload.name} not in list`).toBeTruthy();
    expect(created.kind).toBe('ai');
    aiResourceId = created.id;
  });

  test('场景: 查询与编辑模型代理API', async ({ page }) => {
    const resources = unwrapApiResults(await apiGet(page, `/gateways/${aiGatewayId}/resources/`));
    const found = resources.find((r) => r.id === aiResourceId);
    expect(found, `AI resource ${aiResourceId} not in list`).toBeTruthy();
    expect(found.kind).toBe('ai');

    const detail = unwrapApiData(await apiGet(page, `/gateways/${aiGatewayId}/resources/${aiResourceId}/`));
    const description = 'Updated AI resource ' + Date.now();
    const updateResp = await apiPut(page, `/gateways/${aiGatewayId}/resources/${aiResourceId}/`, {
      ...detail,
      description,
      backend: { id: deepseekBackendId, config: {} },
      auth_config: detail.auth_config || {
        app_verified_required: true,
        auth_verified_required: true,
        resource_perm_required: false,
      },
      label_ids: [],
    });

    expectOk(updateResp, 'update AI resource');
    const updated = unwrapApiData(await apiGet(page, `/gateways/${aiGatewayId}/resources/${aiResourceId}/`));
    expect(updated.description).toBe(description);
    expect(updated.kind).toBe('ai');
  });

  test('场景: 删除模型代理API', async ({ page }) => {
    const payload = aiResourcePayload(deepseekBackendId, {
      name: resourceName('del_res'),
      path: '/delete/test',
    });
    const createResp = await apiPost(page, `/gateways/${aiGatewayId}/resources/`, payload);
    expectOk(createResp, 'create resource for deletion');
    const resources = unwrapApiResults(await apiGet(page, `/gateways/${aiGatewayId}/resources/`));
    const created = resources.find((r) => r.name === payload.name);
    expect(created).toBeTruthy();

    const delResp = await apiDelete(page, `/gateways/${aiGatewayId}/resources/${created.id}/`);

    expectOk(delResp, 'delete AI resource');

    const afterDelete = unwrapApiResults(await apiGet(page, `/gateways/${aiGatewayId}/resources/`));
    expect(afterDelete.find((r) => r.id === created.id)).toBeUndefined();
  });

  // ==================== AI Resource Boundary Cases ====================

  test('场景: 模型代理API仅支持POST', async ({ page }) => {
    const payload = aiResourcePayload(deepseekBackendId, {
      name: resourceName('get_res'),
      path: '/get/test',
      method: 'GET',
    });
    const resp = await apiPost(page, `/gateways/${aiGatewayId}/resources/`, payload);

    expectValidationError(resp, 'create AI resource with GET');
    expect(bodyStr(resp)).toContain('POST');
  });

  test('场景: 模型代理API后端类型匹配校验', async ({ page }) => {
    const backends = unwrapApiResults(await apiGet(page, `/gateways/${aiGatewayId}/backends/`));
    const stdBackend = backends.find((b) => b.kind === 'standard') || backends.find((b) => b.name === 'default');
    expect(stdBackend, 'no standard backend on AI gateway for mismatch test').toBeTruthy();

    const payload = aiResourcePayload(stdBackend.id, {
      name: resourceName('mismatch_res'),
      path: '/mismatch/test',
    });
    const resp = await apiPost(page, `/gateways/${aiGatewayId}/resources/`, payload);

    expectValidationError(resp, 'create AI resource with standard backend');
    expect(bodyStr(resp)).toContain('不匹配');
  });

  test('场景: 资源kind不可变', async ({ page }) => {
    const detail = unwrapApiData(await apiGet(page, `/gateways/${aiGatewayId}/resources/${aiResourceId}/`));
    const resp = await apiPut(page, `/gateways/${aiGatewayId}/resources/${aiResourceId}/`, {
      ...detail,
      kind: 'standard',
      backend: { id: deepseekBackendId, config: {} },
      auth_config: detail.auth_config || {
        app_verified_required: true,
        auth_verified_required: true,
        resource_perm_required: false,
      },
      label_ids: [],
    });

    expectValidationError(resp, 'change resource kind');
    expect(bodyStr(resp)).toContain('不能修改');
  });

  // ==================== Version & Publish ====================

  test('场景: 生成资源版本', async ({ page }) => {
    const nextResp = await apiGet(page, `/gateways/${aiGatewayId}/resource-versions/next-version/`);
    const { version } = unwrapApiData(nextResp);
    expect(version, 'Next version API must return a version').toBeTruthy();

    const resp = await apiPost(page, `/gateways/${aiGatewayId}/resource-versions/`, {
      version,
      comment: 'AI gateway BDD version',
    });

    expectOk(resp, 'generate version');

    const versions = unwrapApiResults(await apiGet(page, `/gateways/${aiGatewayId}/resource-versions/`));
    const created = versions.find((v) => v.version === version);
    expect(created, `version ${version} not in list`).toBeTruthy();
    versionId = created.id;
    versionLabel = version;
  });

  test('场景: 模型服务连接测试', async ({ page }) => {
    test.skip(!DEEPSEEK_API_KEY, '需要 TEST_BDD_DEEPSEEK_API_KEY，不使用占位配置执行模型服务连接测试');
    test.setTimeout(60000);
    const resp = await apiPost(page, `/gateways/${aiGatewayId}/backends/test-connection/`, {
      backend_id: deepseekBackendId,
      config: { stage_id: prodStageId, instance: deepseekConfig(prodStageId, { api_key: DEEPSEEK_API_KEY }).instances[0] },
    });

    expectOk(resp, 'test-connection with a valid provider credential');
    const data = unwrapApiData(resp);
    expect(Array.isArray(data.models)).toBe(true);
    expect(data.models.length, 'A valid provider must return available models').toBeGreaterThan(0);
    for (const model of data.models) expect(typeof model).toBe('string');
  });

  test('场景: 发布模型代理API到环境', async ({ page }) => {
    test.skip(!DEEPSEEK_API_KEY, '需要 TEST_BDD_DEEPSEEK_API_KEY，不使用占位配置执行发布模型代理API到环境');
    test.setTimeout(120000);
    expect(versionId, 'no versionId — version generation may have failed').toBeTruthy();

    const resp = await apiPost(page, `/gateways/${aiGatewayId}/releases/`, {
      stage_id: prodStageId,
      resource_version_id: versionId,
      comment: 'AI gateway BDD publish',
    });

    expectOk(resp, 'publish to prod');

    await expect.poll(async () => {
      const stages = unwrapApiResults(await apiGet(page, `/gateways/${aiGatewayId}/stages/`));
      const current = stages.find(stage => stage.id === prodStageId);
      expect(current, 'Published stage must still exist').toBeTruthy();
      expect(current.release?.status, 'Release must not fail').not.toBe('failure');
      return { status: current.release?.status, version: current.resource_version?.id };
    }, { timeout: 90000, intervals: [500, 1000, 2000] }).toEqual({ status: 'success', version: versionId });
    const histories = unwrapApiResults(await apiGet(page, `/gateways/${aiGatewayId}/releases/histories/`, { limit: 100 }));
    expect(histories.some(item => item.stage.id === prodStageId && item.resource_version_display === versionLabel && item.status === 'success'), 'History must identify the successful release of this version').toBe(true);
    const released = unwrapApiResults(await apiGet(page, `/gateways/${aiGatewayId}/releases/stages/${prodStageId}/resources/`, { limit: 100 }));
    expect(released.some(resource => resource.id === aiResourceId && resource.kind === 'ai'), 'Published environment must contain this AI resource').toBe(true);
  });
});
