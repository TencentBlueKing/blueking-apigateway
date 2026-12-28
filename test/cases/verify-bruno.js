// Check each real request and every step, including explicitly rejected responses.
const { readFileSync, readdirSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');
const { steps, composeSteps, releaseSteps } = require(join(process.cwd(), 'dashboard/03-v2-native/plan.js'));

const mode = process.env.APIGW_E2E_MODE;
const full = mode !== 'release';
const plan = mode === 'release' ? releaseSteps : mode === 'compose' ? composeSteps : steps;
const names = new Set(plan.map(step => step.name));
const paths = new Map();
const standalone = new Set();
for (const dir of full ? ['apisix', 'dashboard', 'dashboard-front'] : ['dashboard']) {
  for (const path of readdirSync(dir, { recursive: true })) {
    if (!path.endsWith('.bru') || path.endsWith('folder.bru')) continue;
    const filename = join(dir, path);
    const name = readFileSync(filename, 'utf8').match(/^meta\s*\{\s*name:\s*([^\r\n]+)/)?.[1].trim();
    if (dir !== 'dashboard' || !names.has(name)) {
      if (full) standalone.add(filename);
      continue;
    }
    if (paths.has(name)) throw new Error('Duplicate plan request: ' + name);
    paths.set(name, filename);
  }
}
const requestPaths = Array.from(names, name => {
  if (!paths.has(name)) throw new Error('Missing plan request: ' + name);
  return paths.get(name);
});

const [reportFile, gatewayFile, summaryFile] = process.argv.slice(2);
if (reportFile === 'requests') {
  console.log(requestPaths.join('\n'));
  return;
}
const report = JSON.parse(readFileSync(reportFile, 'utf8'));
if (report.length !== 1 || !Array.isArray(report[0].results)) {
  throw new Error('Expected one Bruno iteration with request results');
}
const results = report[0].results;
const independent = standalone.size;
let index = 0;
let retries = 0;
for (const result of results) {
  const tests = result.testResults ?? [];
  const checks = [...tests, ...(result.assertionResults ?? []),
    ...(result.preRequestTestResults ?? []), ...(result.postResponseTestResults ?? [])];
  const file = result.test?.filename;
  if (result.skipped || result.error || result.status !== 'pass' || checks.some(check => check.status !== 'pass')) {
    throw new Error('Unexpected result: ' + file);
  }
  if (standalone.delete(file)) {
    if (!checks.length) throw new Error('No assertions for ' + file);
    continue;
  }
  const step = plan[index];
  if (!step || file !== paths.get(step.name) || result.request?.method !== step.method) {
    throw new Error('Unexpected request at step ' + (index + 1) + ': ' + file);
  }
  if (tests.some(test => test.description === step.label)) {
    index++;
  } else if (step.settle && checks.length === 0 && result.nextRequestName === step.name) {
    retries++;
  } else {
    throw new Error('Missing assertion for step ' + (index + 1) + ' (' + step.label + ')');
  }
}
if (index !== plan.length || standalone.size) {
  throw new Error('Steps passed: ' + index + '/' + plan.length + ', missing requests: ' + [...standalone].join(', '));
}

if (!full) {
  const gateway = new URL(results[0].request.url).pathname
    .match(/^\/api\/bk-apigateway\/prod\/api\/v2\/sync\/gateways\/(bp-e2e-release-[0-9a-f]{12})\/$/)?.[1];
  if (!gateway) throw new Error('Could not identify the release test gateway');
  writeFileSync(gatewayFile, gateway + '\n');
}
const summary = JSON.stringify({ files: paths.size + independent, steps: index, independent, requests: results.length, retries });
if (summaryFile) writeFileSync(summaryFile, summary + '\n', { flag: 'wx' });
console.log(summary);
