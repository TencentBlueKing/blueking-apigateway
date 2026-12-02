// Shared fixture operations for the Bruno API v2 business scenarios.
const axios = require('axios');
const apiRoot = '/api/bk-apigateway/prod/api/v2';

function configuration(bru) {
  const optional = name => bru.getEnvVar(name);
  function required(name) {
    const value = optional(name);
    if (value === undefined || value === null || value === '') {
      throw new Error(`Configure ${name} in the local Bruno environment`);
    }
    return value;
  }
  return { required, optional };
}

function errorCode(response) {
  return response.body?.error?.code || response.body?.code_name;
}

function verifyStatus(expect, response, method, path, status) {
  const code = errorCode(response);
  expect(response.status, `${method} ${path}${code ? ` (${code})` : ''}`).to.equal(status);
}

function client(bru, expect) {
  const { required, optional } = configuration(bru);
  const origin = `${required('scheme')}://${required('host')}`;
  const appCode = required('bk_app_code');
  const testAppCode = optional('test_bk_app_code');
  const maintainer = optional('v2_maintainer') || 'admin';
  const wait = Number(optional('v2_poll_timeout_ms') || 240000);

  async function request(method, path, { query, body, headers, caller = 'admin' } = {}) {
    const web = path.startsWith('/backend/');
    const relative = /^(\/sync\/|\/open\/|\/inner\/|\/mcp-servers\/)/.test(path);
    const base = web ? `${required('scheme')}://${required('dashboard_host')}` : origin;
    const url = base + (relative ? apiRoot : '') + path;
    const resolvedHeaders = { Accept: 'application/json', ...headers };
    if (web) resolvedHeaders.Cookie = required('v2_dashboard_cookie');
    if (caller !== 'none') {
      const credential = caller === 'test'
        ? { bk_app_code: required('test_bk_app_code'), bk_app_secret: required('test_bk_app_secret') }
        : { bk_app_code: appCode, bk_app_secret: required('bk_app_secret') };
      if (caller === 'user') {
        credential.access_token = required('access_token');
      }
      resolvedHeaders['X-Bkapi-Authorization'] = JSON.stringify(credential);
    }
    let response;
    try {
      response = await axios({
        method,
        url,
        params: query,
        data: body,
        headers: resolvedHeaders,
        maxRedirects: 0,
        timeout: 30000,
        proxy: false,
      });
    } catch (error) {
      if (!error.response) {
        throw new Error(`${method} ${path} transport failed (${error.code || 'unknown'})`);
      }
      response = error.response;
    }
    return { status: response.status, body: response.data, headers: response.headers };
  }

  async function expectResponse(method, path, options = {}) {
    const response = await request(method, path, options);
    verifyStatus(expect, response, method, path, options.status ?? 200);
    expect(errorCode(response), `${method} ${path} error code`).to.be.undefined;
    return response.body?.data ?? response.body;
  }

  async function reject(method, path, status, code, options = {}) {
    const response = await request(method, path, options);
    verifyStatus(expect, response, method, path, status);
    if (code) expect(errorCode(response), `${method} ${path} error code`).to.equal(code);
    return response;
  }

  async function poll(fn, predicate, label) {
    const deadline = Date.now() + wait;
    let result = await fn();
    while (!predicate(result) && Date.now() < deadline) {
      await bru.sleep(1000);
      result = await fn();
    }
    expect(Boolean(predicate(result)), `${label} (last HTTP status: ${result?.status ?? 'n/a'})`).to.equal(true);
    return result;
  }
  return { request, expect: expectResponse, reject, poll, origin, appCode, testAppCode, maintainer, required, optional };
}

function resourceDocument(gateway, marker, includeRemoved = true) {
  const resources = [['echo', true], ['hidden', false]];
  if (includeRemoved) resources.push(['removed', true]);
  return {
    openapi: '3.0.0',
    info: { title: gateway, version: '1.0.0' },
    paths: Object.fromEntries(resources.map(([name, isPublic]) => [`/${name}`, {
      get: {
        operationId: name,
        description: `${name} ${marker}`,
        parameters: [{ name: `value_${marker}`, in: 'query', required: false, schema: { type: 'string' } }],
        responses: { 200: { description: 'httpbin echo' } },
        'x-bk-apigateway-resource': {
          descriptionEn: `${name} ${marker}`,
          isPublic,
          allowApplyPermission: false,
          backend: { name: 'default', method: 'get', path: `/anything/${marker}/${name}` },
          authConfig: { userVerifiedRequired: false, appVerifiedRequired: false, resourcePermissionRequired: false },
        },
      },
    }])),
  };
}

async function gatewayScenario(bru, expect, kind, verify, options = {}) {
  const api = client(bru, expect);
  const name = `bp-e2e-${kind}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`;
  const sync = `/sync/gateways/${name}/`;
  const open = `/open/gateways/${name}/`;
  const inner = `/inner/gateways/${name}/`;
  const owned = new Set();

  async function createGateway(gateway, body = {}) {
    if (!gateway.startsWith('bp-e2e-')) throw new Error('Expected an isolated test gateway name');
    const result = await api.expect('POST', `/sync/gateways/${gateway}/`, {
      body: { description: `Bruno ${kind} regression`, is_public: true, maintainers: [api.maintainer], ...body },
    });
    if (!owned.has(gateway)) owned.add(gateway);
    expect([result.name, Number.isInteger(result.id)]).to.eql([gateway, true]);
    return result;
  }

  async function removeGateway(gateway = name) {
    if (!owned.has(gateway)) throw new Error('Cleanup requires an owned test gateway');
    const path = `/inner/gateways/${gateway}/`;
    await api.expect('PUT', path + 'status/', { status: 204, body: { status: 0 } });
    await api.expect('DELETE', path, { status: 204 });
    owned.delete(gateway);
  }

  async function stage(stageName, gateway = name) {
    return api.expect('POST', `/sync/gateways/${gateway}/stages/`, {
      body: {
        name: stageName,
        description: `E2E ${stageName}`,
        backends: [{
          name: 'default',
          config: { timeout: 30, loadbalance: 'roundrobin', hosts: [{ host: api.required('v2_backend_url'), weight: 100 }] },
        }],
      },
    });
  }

  function resources(document, gateway = name) {
    return api.expect('POST', `/sync/gateways/${gateway}/resources/`, {
      body: { content: JSON.stringify(document), delete: true },
    });
  }

  async function version(versionName, gateway = name) {
    const result = await api.expect('POST', `/sync/gateways/${gateway}/resource_versions/`, {
      body: { version: versionName, comment: `E2E version ${versionName}` },
    });
    expect([result.version, Number.isInteger(result.id)]).to.eql([versionName, true]);
    return result;
  }

  async function publish(versionName, stages, gateway = name) {
    const result = await api.expect('POST', `/sync/gateways/${gateway}/resource_versions/release/`, {
      body: { version: versionName, stage_names: stages },
    });
    expect(result.version).to.equal(versionName);
    expect(result.stage_names).to.have.members(stages);
    return result;
  }

  async function waitRoute(stageName, marker, resource = 'echo', caller = 'none') {
    const path = `/api/${name}/${stageName}/${resource}`;
    const suffix = `/anything/${marker}/${resource}`;
    const response = await api.poll(
      () => api.request('GET', path, { caller }),
      result => result.status === 200 && result.body?.url?.endsWith(suffix),
      `${stageName}/${resource} to execute ${marker}`,
    );
    expect(response.body.method).to.equal('GET');
    return response;
  }

  let failure;
  try {
    const gateway = await createGateway(name, options.gateway);
    await verify({
      ...api, name, id: gateway.id, sync, open, inner,
      createGateway, removeGateway, stage, resources, version, publish, waitRoute,
    });
  } catch (error) {
    failure = error;
  } finally {
    for (const gateway of owned) {
      try {
        await removeGateway(gateway);
      } catch (error) {
        console.error(`Gateway cleanup failed for ${gateway}`);
        failure ||= error;
      }
    }
  }
  if (failure) throw failure;
}

async function startGateway(f, document, stage = 'prod') {
  await f.stage(stage);
  await f.resources(document);
  await f.version('1.0.0');
  await f.publish('1.0.0', [stage]);
}

module.exports = { client, configuration, gatewayScenario, resourceDocument, startGateway };
