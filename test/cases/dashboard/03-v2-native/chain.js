// Keep request inputs, retry deadlines, and captured results in Bruno runtime variables.
const { spawnSync } = require('node:child_process');
const { randomBytes } = require('node:crypto');
const { readFileSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');
const { steps, composeSteps, releaseSteps } = require('./plan.js');

function releaseOnly(bru) {
  return bru.getProcessEnv('APIGW_E2E_MODE') === 'release';
}

function environment(bru, key, fallback) {
  const value = bru.getEnvVar(key);
  if (value !== undefined && value !== null && value !== '') return value;
  if (fallback !== undefined) return fallback;
  throw new Error('Set ' + key + ' in the local Bruno environment');
}

function clearState(bru) {
  for (const key of ['v2_values', 'v2_step', 'v2_retry_deadline']) bru.deleteVar(key);
}

function checkEnvironment(bru) {
  const required = ['scheme', 'host', 'bk_app_code', 'bk_app_secret', 'v2_backend_url'];
  if (!releaseOnly(bru)) {
    required.push(
      'dashboard_host', 'dashboard_fe_host', 'test_bk_app_code', 'test_bk_app_secret',
      'oauth2_app_delegated_token', 'oauth2_app_only_token', 'oauth2_app_no_permission_token',
      'access_token', 'v2_dashboard_cookie', 'v2_second_maintainer', 'v2_auth_server_url', 'v2_monitor_token',
    );
  }
  const missing = required.filter(key => !bru.hasEnvVar(key) || !String(bru.getEnvVar(key) ?? '').trim());
  if (missing.length) {
    throw new Error('Set these values in the private Bruno environment: ' + missing.join(', '));
  }
}

function initialize(bru) {
  clearState(bru);
  const directory = bru.getProcessEnv('APIGW_E2E_FIXTURE_DIR');
  if (!directory) throw new Error('Start the full E2E collection with test/l5/run.sh <env>');
  const app = environment(bru, 'test_bk_app_code');
  const maintainer = environment(bru, 'v2_maintainer', 'admin');
  if (app === environment(bru, 'bk_app_code')) throw new Error('Configure a separate ordinary test application');
  const { itsmFixtures, esbEnv } = bru.getProcessEnv('APIGW_E2E_MODE') === 'compose'
    ? JSON.parse(readFileSync(join(directory, 'fixtures.json'), 'utf8'))
    : prepareClusterFixtures(directory, app, maintainer);
  const suffix = Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  bru.setVar('v2_values', { suffix, gateways: {}, itsmFixtures, itsm: {}, esbEnv });
}

function prepareClusterFixtures(directory, app, maintainer) {
  const runId = randomBytes(10).toString('hex');
  writeFileSync(join(directory, 'inputs.json'), JSON.stringify({ runId, app, maintainer }) + '\n',
    { mode: 0o600, flag: 'wx' });
  const setup = spawnSync('bash', ['../l5/fixtures/run.sh', 'prepare', directory],
    { encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] });
  const output = setup.stdout?.split('\n').find(line => line.startsWith('APIGW_E2E_FIXTURES='));
  if (setup.status !== 0 || !output) {
    throw new Error('Could not prepare the ITSM and ESB E2E fixtures in Dashboard');
  }
  return JSON.parse(output.slice('APIGW_E2E_FIXTURES='.length));
}

function read(bru) {
  const values = bru.getVar('v2_values');
  if (!values) throw new Error('Run the full Bruno collection to initialize API v2 fixtures');
  const env = (key, fallback) => values.esbEnv[key] ?? environment(bru, key, fallback);
  const index = Number(bru.getVar('v2_step') || 0);
  const mode = bru.getProcessEnv('APIGW_E2E_MODE');
  const plan = mode === 'release' ? releaseSteps : mode === 'compose' ? composeSteps : steps;
  const step = plan[index];
  if (!step) throw new Error('Unknown API v2 flow step ' + index);
  return { env, values, step, index, plan };
}

function inputUrl(req, input, env) {
  // Preserve the method and route template defined by the .bru file. Substitute only the path variables and query.
  const template = req.getUrl().split('?')[0];
  const values = {
    scheme: env('scheme'),
    host: env('host'),
    dashboard_host: env('dashboard_host', env('host')),
    ...input.path,
  };
  const url = template.replace(/\{\{\s*([^{}]+?)\s*\}\}/g, (_, key) => {
    if (!(key in values)) throw new Error('Missing native request path variable ' + key + ' for ' + req.getName());
    return String(values[key]);
  });
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(input.query || {})) {
    if (value !== undefined) query.set(key, String(value));
  }
  return url + (query.size ? '?' + query.toString() : '');
}

function prepare(bru, req) {
  if (releaseOnly(bru) && !bru.getVar('v2_values') && req.getName() === releaseSteps[0].name) {
    bru.setVar('v2_values', { suffix: randomBytes(6).toString('hex'), gateways: {}, esbEnv: {} });
  }
  const { env, values, step } = read(bru);
  if (step.name !== req.getName()) {
    throw new Error('Expected native request ' + step.name + ', got ' + req.getName());
  }
  if (step.timeout && !bru.getVar('v2_retry_deadline')) {
    const limit = Number(env('v2_poll_timeout_ms', '240000'));
    const timeout = Math.min(limit, Number(env(step.timeout, limit)));
    if (!(timeout > 0)) throw new Error('Expected a positive timeout for ' + step.label);
    bru.setVar('v2_retry_deadline', Date.now() + timeout);
  }
  const input = step.input(values, env);
  const url = inputUrl(req, input, env);
  const caller = input.caller || 'admin';
  const headers = { Accept: 'application/json', ...input.headers };
  if (caller !== 'anonymous') {
    const prefix = caller === 'test' ? 'test_' : '';
    const auth = { bk_app_code: env(prefix + 'bk_app_code'), bk_app_secret: env(prefix + 'bk_app_secret') };
    if (caller === 'user') auth.access_token = env('access_token');
    headers['X-Bkapi-Authorization'] = JSON.stringify(auth);
  }
  if (input.web) {
    headers.Cookie = env('v2_dashboard_cookie');
    const csrf = headers.Cookie.match(/(?:^|;\s*)bkapigw_csrftoken_[^=]+=([^;]+)/);
    if (csrf) headers['X-CSRFToken'] = csrf[1];
  }
  if (input.body !== undefined) {
    headers['Content-Type'] ||= 'application/json';
    req.setBody(input.body, { raw: headers['Content-Type'] === 'multipart/form-data' });
  }
  req.setHeaders(headers);
  req.setUrl(url);
  req.setMaxRedirects(0);
  req.setTimeout(30000);
}

async function validate(bru, req, res, test, expect, assertions = {}) {
  const { env, values, step, index, plan } = read(bru);
  const body = res.getBody();
  const status = res.getStatus();
  const errorCode = body?.error?.code || body?.code_name;
  if (step.name === 'native-data-plane-call' && status >= 500) {
    throw new Error(step.label + ' returned HTTP ' + status);
  }
  // APISIX can match a stale route whose service is already gone and return a bare 404.
  // Only a genuine route miss can complete a down check or be retried while publishing.
  if (step.name === 'native-data-plane-call' && status === 404 && body?.code_name !== 'API_NOT_FOUND') {
    test(step.label, function () {
      expect(body?.code_name, 'Unexpected APISIX 404, check the APISIX log for a missing service').to.equal('API_NOT_FOUND');
    });
    return;
  }
  const ready = !step.settle || step.settle({ status, data: body }, values, env);
  const previousDeadline = bru.getVar('v2_retry_deadline');
  if (!ready) {
    const deadline = previousDeadline || Date.now() + Number(env('v2_poll_timeout_ms', '240000'));
    if (Date.now() < deadline) {
      bru.setVar('v2_retry_deadline', deadline);
      await bru.sleep(1000);
      bru.runner.setNextRequest(req.getName());
      return;
    }
  }
  bru.setVar('v2_retry_deadline', 0);
  test(step.label, function () {
    const input = step.input(values, env);
    expect(req.getName()).to.equal(step.name);
    expect(status, errorCode || step.name).to.equal(input.status ?? 200);
    expect(ready, 'asynchronous state did not converge before the retry deadline').to.equal(true);
    if (step.timeout) {
      expect(Date.now(), 'permission cache did not converge within the configured window').to.be.at.most(previousDeadline);
    }
    if (input.error) expect(errorCode).to.equal(input.error);
    if (status < 300) expect(body?.error).to.be.undefined;
    const raw = step.path.startsWith('/api/') || step.path === '{download_url}';
    const data = raw ? body : body?.data ?? body;
    function verify(assertion, ...args) {
      if (!assertion) return;
      const check = assertions[assertion.name];
      if (!check) throw new Error('Missing assertion for ' + assertion.name + ' in ' + req.getName());
      const context = { ...assertion.context };
      for (const key of ['check', 'finish']) {
        const detail = context[key];
        if (detail) context[key] = (...values) => verify(detail, ...values);
      }
      check(context, ...args);
    }
    verify(step.check, expect, data, values, env, res);
    step.save?.(data, values, env, res);
    const next = plan[index + 1];
    if (next) {
      bru.setVar('v2_values', values);
      bru.setVar('v2_step', index + 1);
      bru.runner.setNextRequest(next.name);
    } else {
      clearState(bru);
      if (releaseOnly(bru)) {
        bru.runner.setNextRequest(null);
      } else {
        // Continue with Dashboard health, then let Bruno run the remaining collection.
        bru.runner.setNextRequest('dashboard-healthz');
      }
    }
  });
}

module.exports = { checkEnvironment, initialize, prepare, validate };
