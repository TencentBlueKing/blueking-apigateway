const { test } = require('node:test');
const assert = require('node:assert/strict');
const { unwrapApiResults, cleanupPermissionsByAppCode, cleanupResourcesByName } = require('../helpers');

test('list APIs distinguish valid empty results from failed or malformed responses', () => {
  for (const data of [[], { results: [], count: 0 }]) {
    assert.deepEqual(unwrapApiResults({ ok: true, data: { data } }), []);
  }
  for (const data of [null, {}, { results: null }, { results: {} }, '<html>Login</html>']) {
    assert.throws(() => unwrapApiResults({ ok: true, data: { data } }), /list response/);
  }
  assert.throws(() => unwrapApiResults({ ok: false, status: 403, data: { data: [] } }), /403/);
});

test('permission cleanup never deletes a different application returned by the same query', async () => {
  const deleted = [];
  const page = {
    async evaluate(fn, request) {
      if (!request) return '';
      if (request.method === 'GET') {
        const results = [
          { id: 11, grant_dimension: 'api', bk_app_code: 'bddapp' },
          { id: 12, grant_dimension: 'api', bk_app_code: 'bddapp-other' },
          { id: 13, grant_dimension: 'resource', bk_app_code: 'bddapp-other' },
        ];
        return { ok: true, status: 200, data: { data: { results } } };
      }
      assert.equal(request.method, 'DELETE');
      deleted.push(request.data.ids);
      return { ok: true, status: 204 };
    },
  };
  await cleanupPermissionsByAppCode(page, 1, 'bddapp');
  assert.deepEqual(deleted, [[11]]);
});

test('resource cleanup rejects refused deletes and stale success, and preserves similarly named resources', async () => {
  for (const outcome of ['refused', 'stale', 'deleted']) {
    const deleted = [];
    const page = {
      async evaluate(fn, request) {
        if (!request) return '';
        if (request.method === 'GET') {
          const results = [{ id: 9, name: 'bdd_other' }];
          if (!deleted.length || outcome !== 'deleted') results.push({ id: 8, name: 'bdd' });
          return { ok: true, status: 200, data: { data: { results } } };
        }
        assert.equal(request.method, 'DELETE');
        deleted.push(request.requestPath);
        return outcome === 'refused' ? { ok: false, status: 403 } : { ok: true, status: 204 };
      },
    };
    const cleanup = cleanupResourcesByName(page, 1, 'bdd');
    if (outcome === 'refused') await assert.rejects(cleanup, /403/);
    else if (outcome === 'stale') await assert.rejects(cleanup, /still exists/);
    else await cleanup;
    assert.deepEqual(deleted, ['/backend/gateways/1/resources/8/']);
  }
});
