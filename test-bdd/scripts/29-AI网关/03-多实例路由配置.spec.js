// @generated from: test-bdd/cases/29-AI网关/03-多实例路由配置.md
const { test, expect } = require('../../runtime/bdd-test');
const {
  BASE_URL, listBackends, listStages, pageApiGet, pageApiPost, pageApiPut, unwrapApiData,
} = require('../../runtime/helpers');
const { createOwnedGateway, deleteOwnedGateway } = require('../../runtime/test-data');

function instance(name, priority) {
  return {
    name, priority, provider: 'openai-compatible',
    endpoint: `https://${name}.invalid/v1/chat/completions`,
  };
}

const primaryA = instance('primary-a', 10);
const primaryB = instance('primary-b', 10);
const backup = instance('backup', 0);
const chashPool = {
  instances: [primaryA, primaryB, backup],
  balancer: { algorithm: 'chash' },
  fallback_strategy: ['http_5xx'],
};

function backendPayload(stages, pool) {
  return {
    name: 'bdd-model-pool', type: 'http', kind: 'ai',
    configs: stages.map(stage => ({ stage_id: stage.id, timeout: 60, ...pool })),
  };
}

async function createPool(page, gatewayId, stages, pool) {
  const path = `/gateways/${gatewayId}/backends/`;
  const payload = backendPayload(stages, pool);
  const response = await pageApiPost(page, path, payload);
  expect(response.status).toBe(201);
  const backend = (await listBackends(page, gatewayId)).find(row => row.name === payload.name);
  expect(backend).toMatchObject({ kind: 'ai', id: expect.any(Number) });
  return `${path}${backend.id}/`;
}

async function readConfigs(page, path) {
  const detail = unwrapApiData(await pageApiGet(page, path));
  return detail.configs.sort((a, b) => a.stage.id - b.stage.id);
}

function expectRouting(configs, stages, pool) {
  expect(configs).toHaveLength(stages.length);
  for (const stage of stages) {
    const config = configs.find(row => row.stage.id === stage.id);
    expect(config).toMatchObject({ timeout: 60, instances: pool.instances });
    expect(config.balancer).toEqual(pool.balancer);
    expect(config.fallback_strategy).toEqual(pool.fallback_strategy);
  }
}

test.describe('功能: AI网关 - 多实例路由配置', () => {
  let gateway;
  let stages;

  test.beforeEach(async ({ page }) => {
    await page.goto(BASE_URL);
    gateway = await createOwnedGateway(page, 2);
    stages = await listStages(page, gateway.id);
    expect(stages.length).toBeGreaterThan(0);
  });

  test.afterEach(async ({ page }) => {
    if (gateway) await deleteOwnedGateway(page, gateway);
    gateway = undefined;
  });

  test('场景: 从默认轮询切换到一致性哈希并添加备用实例', async ({ page }) => {
    const instances = [primaryA, primaryB];
    const path = await createPool(page, gateway.id, stages, { instances });
    expectRouting(await readConfigs(page, path), stages, {
      instances, balancer: { algorithm: 'roundrobin' }, fallback_strategy: ['http_429', 'http_5xx'],
    });

    await pageApiPut(page, path, backendPayload(stages, chashPool));
    expectRouting(await readConfigs(page, path), stages, chashPool);
  });

  test('场景: 拒绝无效的主备配置并保留原配置', async ({ page }) => {
    const path = await createPool(page, gateway.id, stages, chashPool);
    const before = await readConfigs(page, path);
    expectRouting(before, stages, chashPool);

    for (const [invalid, reason] of [
      [{ fallback_strategy: [] }, /至少需要启用一项故障重试条件|at least one retry condition/i],
      [{ instances: [primaryA, primaryA, backup] }, /模型实例名称不能重复|instance names must be unique/i],
      [{ instances: [primaryA, { ...primaryB, priority: 0 }, backup] }, /最多只能配置一个备用实例|at most one backup/i],
    ]) {
      const payload = backendPayload(stages, chashPool);
      for (const config of payload.configs) config.timeout = 90;
      Object.assign(payload.configs.at(-1), invalid);
      const result = await pageApiPut(page, path, payload, { allowFailure: true });
      expect(result.status, JSON.stringify(result.data)).toBe(400);
      expect(result.data.error?.code).toBe('INVALID_ARGUMENT');
      expect(result.data.error?.message).toMatch(reason);
      expect(await readConfigs(page, path)).toEqual(before);
    }
  });
});
