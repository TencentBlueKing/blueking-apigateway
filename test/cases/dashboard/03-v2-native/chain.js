// Keep request inputs, retry deadlines, and captured results in Bruno runtime variables.
const { steps } = require('./plan.js');
const { readItsmFixtures } = require('./integrations.js');

function environment(bru, key, fallback) {
  const value = bru.getEnvVar(key);
  if (value !== undefined && value !== null && value !== '') return value;
  if (fallback !== undefined) return fallback;
  throw new Error('Set ' + key + ' in the local Bruno environment');
}

function clearState(bru) {
  for (const key of ['v2_values', 'v2_step', 'v2_retry_deadline']) bru.deleteVar(key);
}

function initialize(bru) {
  clearState(bru);
  const env = key => environment(bru, key);
  for (const key of [
    'scheme', 'host', 'bk_app_code', 'bk_app_secret', 'test_bk_app_code', 'test_bk_app_secret',
    'access_token', 'v2_dashboard_cookie', 'v2_backend_url', 'v2_second_maintainer', 'v2_auth_server_url',
    'v2_esb_system_id', 'v2_esb_component_id', 'v2_esb_granted_component_id', 'v2_esb_other_component_id',
    'v2_esb_app_code', 'v2_monitor_token',
  ]) {
    env(key);
  }
  const itsmFixtures = readItsmFixtures(env);
  const suffix = Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  bru.setVar('v2_values', { suffix, gateways: {}, itsmFixtures, itsm: {} });
}

function read(bru) {
  const env = (key, fallback) => environment(bru, key, fallback);
  const values = bru.getVar('v2_values');
  if (!values) throw new Error('Run the full Bruno collection to initialize API v2 fixtures');
  const index = Number(bru.getVar('v2_step') || 0);
  const step = steps[index];
  if (!step) throw new Error('Unknown API v2 flow step ' + index);
  return { env, values, step, index };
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
  const { env, values, step } = read(bru);
  if (step.name !== req.getName()) {
    throw new Error('Expected native request ' + step.name + ', got ' + req.getName());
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
  if (input.web) headers.Cookie = env('v2_dashboard_cookie');
  if (input.body !== undefined) {
    const binary = Buffer.isBuffer(input.body);
    headers['Content-Type'] ||= 'application/json';
    req.setBody(input.body, { mode: binary ? 'file' : 'json' });
  }
  req.setHeaders(headers);
  req.setUrl(url);
  req.setMaxRedirects(0);
  req.setTimeout(30000);
}

async function validate(bru, req, res, test, expect, assertions = {}) {
  const { env, values, step, index } = read(bru);
  const body = res.getBody();
  const status = res.getStatus();
  const ready = !step.settle || step.settle({ status, data: body }, values, env);
  if (!ready) {
    const deadline = bru.getVar('v2_retry_deadline') || Date.now() + Number(env('v2_poll_timeout_ms', '240000'));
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
    expect(status, body?.error?.code || body?.code_name || step.name).to.equal(input.status ?? 200);
    expect(ready, 'asynchronous state did not converge before the retry deadline').to.equal(true);
    if (input.error) expect(body?.error?.code || body?.code_name).to.equal(input.error);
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
    const next = steps[index + 1];
    if (next) {
      bru.setVar('v2_values', values);
      bru.setVar('v2_step', index + 1);
      bru.runner.setNextRequest(next.name);
    } else {
      clearState(bru);
      // Continue with Dashboard health, then let Bruno run the remaining collection.
      bru.runner.setNextRequest('dashboard-healthz');
    }
  });
}

module.exports = { initialize, prepare, validate };
