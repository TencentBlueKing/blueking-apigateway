const { test } = require('node:test');
const assert = require('node:assert/strict');
const { getSessionUsername, getFeatureFlags } = require('../helpers');
const { getCreatedBackend } = require('../test-data');
const { disposeOwnedStage } = require('../stage-fixture');

function session(...results) {
  return {
    async get(url, options) {
      assert.equal(new URL(url).pathname, '/backend/accounts/userinfo/');
      assert.equal(options.maxRedirects, 0);
      assert.ok(results.length, 'Unexpected extra session probe');
      const result = results.shift();
      if (result instanceof Error) throw result;
      return { status: () => result, json: async () => ({ data: { username: 'cookie-user' } }) };
    },
  };
}

test('session returns the authenticated user after transient failures', async () => {
  const request = session(new Error('read ECONNRESET'), 503, 200);
  assert.equal(await getSessionUsername(request), 'cookie-user');
});

test('persistent unavailability fails after three probes', async () => {
  await assert.rejects(getSessionUsername(session(502, 503, 504, 200)), /HTTP 504/);
});

test('only 401 permits renewal, and userinfo must identify the account', async () => {
  assert.equal(await getSessionUsername(session(401)), null);
  for (const status of [302, 403, 500]) {
    await assert.rejects(getSessionUsername(session(status)), new RegExp('HTTP ' + status));
  }
  const request = { get: async () => ({ status: () => 200, json: async () => ({ data: {} }) }) };
  await assert.rejects(getSessionUsername(request), /missing username/);
});

test('feature flags are fetched without pagination', async () => {
  const request = {
    async get(url, options) {
      assert.equal(new URL(url).search, '');
      assert.equal(options?.params, undefined);
      return { ok: () => true, json: async () => ({ data: { sdk: false } }) };
    },
  };
  assert.deepEqual(await getFeatureFlags({ request }), { sdk: false });
});

test('failed backend lookup cleans only the exact name and preserves the failure', async () => {
  const deleted = [];
  const page = {
    async evaluate(fn, request) {
      if (!request) return ''; // CSRF token
      if (request.method === 'DELETE') {
        deleted.push(request.requestPath);
        return { ok: true, status: 204 };
      }
      if (!request.data) throw new Error('list unavailable');
      assert.equal(request.data.name, 'bdd-owned');
      const results = [{ id: 1, name: 'bdd-owned-other' }, { id: 2, name: 'bdd-owned' }];
      return { ok: true, status: 200, data: { data: { results } } };
    },
  };
  await assert.rejects(getCreatedBackend(page, 8, 'bdd-owned'), /list unavailable/);
  assert.deepEqual(deleted, ['/backend/gateways/8/backends/2/']);
});

test('stage cleanup waits for unlisting to finish even after the stage becomes inactive', async () => {
  const stage = { id: 2, name: 'bdd-owned' };
  const path = '/backend/gateways/8/stages/2/';
  let release = 'success';
  let unlistChecks = 0;
  const writes = [];
  const page = {
    async evaluate(fn, request) {
      if (!request) return ''; // CSRF token
      const { method, requestPath, data } = request;
      if (method === 'GET') {
        if (requestPath === '/backend/gateways/8/stages/') return { ok: true, data: [] };
        assert.equal(requestPath, path);
        if (release === 'doing' && ++unlistChecks === 2) release = 'unreleased';
        const status = release === 'success' ? 1 : 0;
        return { ok: true, data: { ...stage, status, release: { status: release } } };
      }
      writes.push([method, requestPath, data, release]);
      if (method === 'PUT') release = 'doing';
      return { ok: true, status: 204 };
    },
  };
  await disposeOwnedStage(page, { gatewayId: 8, stage, shared: [] });
  assert.deepEqual(writes, [
    ['PUT', `${path}status/`, { status: 0 }, 'success'],
    ['DELETE', path, undefined, 'unreleased'],
  ]);
});
