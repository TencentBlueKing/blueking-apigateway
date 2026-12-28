const assert = require('node:assert/strict');
const test = require('node:test');
const { validate } = require('../cases/dashboard/03-v2-native/chain.js');
const { composeSteps, steps } = require('../cases/dashboard/03-v2-native/plan.js');

const routeNotFound = { code: 1640401, code_name: 'API_NOT_FOUND', message: 'API not found' };
const missingService = '<html><head><title>404 Not Found</title></head></html>';

function lifecycle(mode) {
  const plan = mode === 'compose' ? composeSteps : steps;
  const disable = plan.findIndex(step => step.label === 'Call admin/prod/echo as anonymous' && step.input({}).status === 404);
  const enable = plan.findIndex((step, index) => index > disable && step.label === 'Call admin/prod/echo as anonymous');
  assert.ok(disable >= 0 && enable > disable);
  return { disable, enable, plan };
}

function responseAt(mode, plan, index, status, body) {
  const state = new Map([['v2_step', index], ['v2_values', { suffix: 'fixture', esbEnv: {} }]]);
  const next = [];
  const sleeps = [];
  const bru = {
    getVar: name => state.get(name),
    setVar: (name, value) => state.set(name, value),
    getProcessEnv: () => mode,
    getEnvVar: () => undefined,
    sleep: async ms => { sleeps.push(ms); },
    runner: { setNextRequest: name => { next.push(name); } },
  };
  const req = { getName: () => plan[index].name };
  const res = { getStatus: () => status, getBody: () => body };
  const runTest = (description, check) => {
    assert.equal(description, plan[index].label);
    check();
  };
  const expect = (actual, message) => ({
    to: {
      equal: expected => assert.equal(actual, expected, message),
      be: { get undefined() { assert.equal(actual, undefined, message); } },
    },
  });
  const result = validate(bru, req, res, runTest, expect, { 'Echo the requested resource version': () => {} });
  return { result, next, sleeps, state };
}

for (const mode of ['compose', 'cluster']) {
  for (const phase of ['disable', 'enable']) {
    test(mode + ' rejects an unexpected APISIX 404 during ' + phase, async () => {
      const { [phase]: index, plan } = lifecycle(mode);
      const { result, next, sleeps, state } = responseAt(mode, plan, index, 404, missingService);
      await assert.rejects(result, /API_NOT_FOUND/);
      assert.deepEqual(next, []);
      assert.deepEqual(sleeps, []);
      assert.equal(state.get('v2_step'), index);
    });
  }

  test(mode + ' completes a disabled probe and retries an enabling probe on a genuine route miss', async () => {
    const { disable, enable, plan } = lifecycle(mode);
    const stopped = responseAt(mode, plan, disable, 404, routeNotFound);
    await stopped.result;
    assert.deepEqual(stopped.next, [plan[disable + 1].name]);
    assert.deepEqual(stopped.sleeps, []);
    assert.equal(stopped.state.get('v2_step'), disable + 1);

    const starting = responseAt(mode, plan, enable, 404, routeNotFound);
    await starting.result;
    assert.deepEqual(starting.next, [plan[enable].name]);
    assert.deepEqual(starting.sleeps, [1000]);
    assert.equal(starting.state.get('v2_step'), enable);
  });
}

test('Compose confirms both published routes are gone before deleting multi-stage gateways', () => {
  for (const [group, stages] of [['release', ['prod', 'test']], ['mcp', ['prod', 'stag']], ['oauth', ['prod', 'test']]]) {
    const start = composeSteps.findIndex(step => step.label === 'Disable ' + group);
    const end = composeSteps.findIndex(step => step.label === 'Delete ' + group);
    assert.equal(composeSteps[start + 1].name, 'native-disable-history');
    const checks = composeSteps.slice(start + 2, end);
    assert.equal(checks.length, 2);
    for (const [i, step] of checks.entries()) {
      assert.equal(step.name, 'native-data-plane-call');
      assert.equal(step.settle, undefined);
      assert.equal(step.input({}).path.stage_name, stages[i]);
      assert.equal(step.input({}).status, 404);
    }
  }
});

test('Compose waits for each current disable report and rejects failures or stale success', () => {
  const groups = ['private', 'release', 'perm', 'records', 'mcp', 'mcpr', 'admin', 'oauth', 'docs', 'logs', 'alarm'];
  for (const group of groups) {
    const end = composeSteps.findLastIndex(step => step.label === 'Delete ' + group);
    const start = composeSteps.findLastIndex(step => step.label === 'Disable ' + group);
    assert.ok(start >= 0 && end > start);
    assert.equal(composeSteps[start + 1].name, 'native-disable-history');
  }
  assert.ok(!steps.some(step => step.name === 'native-disable-history'));
  const step = composeSteps.find(candidate => candidate.label === 'Confirm release disable reports');
  const prod = { id: 1, source: 'gateway_disable', stage: { name: 'prod' }, status: 'success' };
  const other = { ...prod, id: 2, stage: { name: 'test' } };
  const ready = (...rows) => step.settle({ status: 200, data: { data: { results: rows } } });
  assert.equal(ready(prod, other), true);
  for (const status of ['pending', 'doing']) {
    assert.equal(ready(prod, other, { ...prod, id: 3, status }), false);
  }
  assert.throws(() => ready(prod), /test/);
  assert.throws(() => ready(prod, other, { ...prod, id: 3, source: 'gateway_enable' }), /prod/);
  assert.throws(() => ready({ ...prod, status: 'doing' }, { ...other, status: 'failure' }), /test/);
  assert.throws(() => step.settle({ status: 500 }), /500/);
});

test('A data plane server error cannot be retried until a route appears', async () => {
  const { enable, plan } = lifecycle('compose');
  const { result, next, sleeps } = responseAt('compose', plan, enable, 503, {});
  await assert.rejects(result, /503/);
  assert.deepEqual(next, []);
  assert.deepEqual(sleeps, []);
});

test('An unexpected response cannot serve as a stale route during a transition', async () => {
  const { disable, enable, plan } = lifecycle('compose');
  for (const index of [disable, enable]) {
    for (const [status, body] of [[400, {}], [403, {}], [404, { error: { code: 'API_NOT_FOUND' } }], [200, {}]]) {
      const { result, next, sleeps } = responseAt('compose', plan, index, status, body);
      await assert.rejects(result);
      assert.deepEqual(next, []);
      assert.deepEqual(sleeps, []);
    }
  }
});
