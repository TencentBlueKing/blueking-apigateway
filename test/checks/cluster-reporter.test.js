const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const test = require('node:test');

function run(t, args, results = []) {
  const directory = mkdtempSync(join(tmpdir(), 'apigw-cluster-reporter-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const cases = join(__dirname, '..', 'cases');

  for (const name of ['run.sh', 'verify-bruno.js']) {
    symlinkSync(join(cases, name), join(directory, name));
  }
  for (const name of ['apisix', 'dashboard/03-v2-native', 'dashboard-front', 'bin']) {
    mkdirSync(join(directory, name), { recursive: true });
  }
  writeFileSync(join(directory, 'dashboard/03-v2-native/plan.js'), 'module.exports = { steps: [], releaseSteps: [] };');
  writeFileSync(join(directory, 'apisix/health.bru'), 'meta {\n  name: health\n}\n');
  writeFileSync(join(directory, 'data_1K.dat'), '');
  writeFileSync(join(directory, 'data_41M.dat'), '');

  writeFileSync(join(directory, 'bin/kubectl'), '#!/bin/bash\nexit 99\n', { mode: 0o700 });
  writeFileSync(join(directory, 'bin/bru'), `#!/bin/bash
echo "Bruno ran"
while (( $# )); do
    case "$1" in
        --reporter-json) report=\${2:-}; shift ;;
        --reporter-json=*) report=\${1#*=} ;;
    esac
    shift
done
if [[ -n "$report" ]]; then
    printf '%s\n' "$BRUNO_REPORT" > "$report"
fi
`, { mode: 0o700 });

  return spawnSync('bash', ['run.sh', 'e2e', ...args], {
    cwd: directory,
    env: {
      ...process.env,
      PATH: join(directory, 'bin') + ':' + process.env.PATH,
      E2E_KUBE_CONTEXT: 'stub',
      APIGW_E2E_MODE: 'release',
      BRUNO_REPORT: JSON.stringify([{ results }]),
    },
    encoding: 'utf8',
  });
}

test('the cluster runner checks coverage even if the report is named requests', t => {
  const result = run(t, ['--reporter-json', 'requests']);
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /missing requests: apisix\/health\.bru/);
});

test('the cluster runner verifies complete reports at default and custom paths', t => {
  const report = [{
    test: { filename: 'apisix/health.bru' },
    status: 'pass',
    testResults: [{ status: 'pass' }],
  }];
  for (const args of [[], ['--reporter-json', 'requests'], ['--reporter-json=report with spaces.json']]) {
    const result = run(t, args, report);
    assert.equal(result.status, 0, result.stdout + result.stderr);
    assert.match(result.stdout, /"independent":1/);
  }
});

test('the cluster runner rejects a missing reporter path before invoking Bruno', t => {
  for (const args of [['--reporter-json'], ['--reporter-json='], ['--reporter-json', ''], ['--reporter-json', '--bail']]) {
    const result = run(t, args);
    assert.equal(result.status, 1, result.stdout + result.stderr);
    assert.match(result.stderr, /--reporter-json requires a file path/);
    assert.doesNotMatch(result.stdout, /Bruno ran/);
  }
});
