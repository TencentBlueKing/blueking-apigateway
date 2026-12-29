const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const test = require('node:test');

test('L4 writes only counts after all steps pass and separates retries', t => {
  const cwd = mkdtempSync(join(tmpdir(), 'apigw-l4-summary-'));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  mkdirSync(join(cwd, 'dashboard/03-v2-native'), { recursive: true });
  writeFileSync(join(cwd, 'dashboard/03-v2-native/plan.js'),
    "exports.releaseSteps = [{ name: 'probe', method: 'GET', label: 'loaded', settle: true }];");
  writeFileSync(join(cwd, 'dashboard/probe.bru'), 'meta {\n  name: probe\n}\n');
  const summary = join(cwd, 'summary.json');
  const request = {
    status: 'pass',
    test: { filename: 'dashboard/probe.bru' },
    request: {
      method: 'GET',
      url: 'http://example.test/api/bk-apigateway/prod/api/v2/sync/gateways/bp-e2e-release-0123456789ab/?private=fixture',
    },
  };
  const retry = { ...request, nextRequestName: 'probe' };
  function verify(results) {
    writeFileSync(join(cwd, 'bruno.json'), JSON.stringify([{ results }]));
    return spawnSync(process.execPath, [
      join(__dirname, '../../cases/verify-bruno.js'), 'bruno.json', 'gateway.txt', summary,
    ], { cwd, env: { ...process.env, APIGW_E2E_MODE: 'release' }, encoding: 'utf8' });
  }

  const missing = verify([retry]);
  assert.equal(missing.status, 1);
  assert.match(missing.stderr, /Steps passed: 0\/1/);
  assert.equal(existsSync(summary), false);

  const result = verify([retry, { ...request, testResults: [{ description: 'loaded', status: 'pass' }] }]);
  assert.equal(result.status, 0, result.stderr);
  const counts = { files: 1, steps: 1, independent: 0, requests: 2, retries: 1 };
  assert.deepEqual(JSON.parse(readFileSync(summary, 'utf8')), counts);
  assert.deepEqual(JSON.parse(result.stdout), counts);
});
