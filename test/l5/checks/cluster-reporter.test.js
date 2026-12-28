const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { existsSync, mkdirSync, readFileSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const test = require('node:test');

function run(t, args, results = [], env = 'e2e', failCleanup = false) {
  const directory = mkdtempSync(join(tmpdir(), 'apigw cluster-reporter-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const cases = join(directory, 'cases');
  for (const name of ['cases/apisix', 'cases/dashboard/03-v2-native', 'cases/dashboard-front', 'l5', 'bin']) {
    mkdirSync(join(directory, name), { recursive: true });
  }
  symlinkSync(join(__dirname, '../run.sh'), join(directory, 'l5/run.sh'));
  symlinkSync(join(__dirname, '../fixtures'), join(directory, 'l5/fixtures'));
  symlinkSync(join(__dirname, '../../cases/fixtures'), join(cases, 'fixtures'));
  symlinkSync(join(__dirname, '../../cases/verify-bruno.js'), join(cases, 'verify-bruno.js'));
  writeFileSync(join(cases, 'dashboard/03-v2-native/plan.js'), 'module.exports = { steps: [], releaseSteps: [] };');
  writeFileSync(join(cases, 'apisix/health.bru'), 'meta {\n  name: health\n}\n');
  writeFileSync(join(cases, 'data_1K.dat'), '');
  writeFileSync(join(cases, 'data_41M.dat'), '');

  writeFileSync(join(directory, 'bin/kubectl'), `#!/bin/bash
set -e
cat > ../fixture-input
grep -q APIGW_E2E_FIXTURES ../fixture-input
echo "$*" >> ../kubectl.log
if [[ "$FAIL_CLEANUP" == 1 && "$*" == *cleanup* ]]; then exit 1; fi
echo 'APIGW_E2E_FIXTURES={}'
`, { mode: 0o700 });
  writeFileSync(join(directory, 'bin/bru'), `#!/bin/bash
set -e
echo "Bruno ran"
test "$APIGW_E2E_MODE" = cluster
if [[ "$*" == *--env-file* ]]; then
    echo "$@" > ../args
    node -e 'require(process.env.CHAIN).initialize({
      deleteVar() {}, setVar() {}, getProcessEnv: key => process.env[key], getEnvVar: key => key
    })'
fi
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

  const result = spawnSync('bash', ['l5/run.sh', env, ...args], {
    cwd: directory,
    env: {
      ...process.env,
      TMPDIR: directory,
      FAIL_CLEANUP: failCleanup ? '1' : '0',
      CHAIN: join(__dirname, '../../cases/dashboard/03-v2-native/chain.js'),
      PATH: join(directory, 'bin') + ':' + process.env.PATH,
      E2E_KUBE_CONTEXT: 'stub',
      APIGW_E2E_MODE: 'release',
      BRUNO_REPORT: JSON.stringify([{ results }]),
    },
    encoding: 'utf8',
  });
  return { ...result, directory };
}

test('L5 resolves caller paths and runs the shared fixture on setup and failure cleanup', t => {
  const result = run(t, ['--reporter-json=custom report.json'], [], 'private env.bru');
  assert.equal(result.status, 1, result.stdout + result.stderr);
  assert.match(result.stderr, /missing requests/);
  const { directory } = result;
  assert.ok(existsSync(join(directory, 'custom report.json')));
  assert.ok(readFileSync(join(directory, 'args'), 'utf8').includes('--env-file ' + join(directory, 'private env.bru')));
  const calls = readFileSync(join(directory, 'kubectl.log'), 'utf8').trim().split('\n');
  assert.equal(calls.length, 2);
  assert.match(calls[0], /--context=stub .*'prepare'/);
  assert.match(calls[1], /--context=stub .*'cleanup'/);
});

test('the retry hint quotes both paths when cleanup fails', t => {
  const result = run(t, [], [], 'private.bru', true);
  assert.equal(result.status, 1);
  const hint = result.stderr.match(/Retry with: bash (.+)/);
  assert.ok(hint, result.stderr);
  const quoted = result.directory.replaceAll(' ', '\\ ');
  assert.ok(hint[1].startsWith(quoted + '/l5/fixtures/run.sh cleanup ' + quoted + '/'), hint[1]);
});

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
