// Integration fixture inputs and assertions for native Bruno requests.
const { gzipSync, gunzipSync } = require('node:zlib');

const syncPath = '/sync/gateways/{gateway_name}/';
const openPath = '/open/gateways/{gateway_name}/';
const alarmPath = '/inner/apps/{app_code}/monitor/alarm-records/';
const logPath = '/inner/apps/{app_code}/monitor/request-logs/';
const callbackPath = '/inner/itsm/callback/';
const ticketKeys = ['resource', 'mcp_server'].flatMap(kind =>
  ['rejected', 'approved'].map(state => kind + '/' + state));

function readItsmFixtures(env) {
  const source = env('v2_itsm_ticket_fixtures');
  let fixtures;
  try {
    fixtures = JSON.parse(source);
  } catch {
    throw new Error('v2_itsm_ticket_fixtures must contain valid JSON');
  }
  if (!Array.isArray(fixtures) || fixtures.length !== ticketKeys.length ||
      !ticketKeys.every(key => fixtures.some(row => row && row.kind + '/' + row.expected_status === key))) {
    throw new Error('Provide one pending ITSM approval and rejection for each of the API and MCP flows');
  }
  const app = env('test_bk_app_code');
  if (!fixtures.every(row => Number.isSafeInteger(row.record_id) && row.record_id > 0 &&
      typeof row.gateway_name === 'string' && row.gateway_name.startsWith('bp-e2e-itsm-') &&
      row.app_code === app && typeof row.ticket_id === 'string' && row.ticket_id.startsWith('e2e-') &&
      typeof row.callback_token === 'string' && row.callback_token.length > 8) ||
      new Set(fixtures.map(row => row.kind + '/' + row.record_id)).size !== fixtures.length) {
    throw new Error('ITSM fixtures must have distinct records, isolated gateways, ticket credentials, and the test app');
  }
  return fixtures;
}

function ticket(v, key) {
  return v.itsmFixtures.find(row => row.kind + '/' + row.expected_status === key);
}

function ticketBody(item) {
  return {
    callback_token: item.callback_token,
    ticket: {
      id: item.ticket_id,
      approve_result: item.expected_status === 'approved',
      form_data: { apply_record_id: item.record_id, grant_dimension: item.kind },
    },
  };
}

function early({ add, get }) {
  add('POST', callbackPath, 'Unknown ITSM callback is acknowledged without creating a record', () => ({
    body: {
      callback_token: 'e2e-unknown-ticket-token',
      ticket: { id: 'e2e-unknown-ticket', approve_result: false,
        form_data: { apply_record_id: 2147483647, grant_dimension: 'resource' } },
    },
  }), { name: "ITSM callback acknowledgement" });
  get('/inner/gateways/permissions/apply-records/{record_id}/', 'Unknown callback left no application history', (v, env) => ({
    path: { record_id: 2147483647 }, query: { target_app_code: env('test_bk_app_code') }, status: 404, error: 'NOT_FOUND',
  }));

  function record(key, expected) {
    const kind = key.split('/')[0];
    const route = '/inner/' + (kind === 'resource' ? 'gateways' : 'mcp-server') + '/permissions/apply-records/{record_id}/';
    get(route, key + ' ticket record stays ' + expected, v => {
      const item = ticket(v, key);
      return { path: { record_id: item.record_id }, query: { target_app_code: item.app_code } };
    }, { name: "ITSM application identity and status", context: { ticket, key, kind, expected } }, (data, v) => {
      if (!v.itsm[key]) {
        v.itsm[key] = kind === 'resource'
          ? { resourceNames: data.resources.map(row => row.name) }
          : { serverId: data.mcp_server.id };
      }
    });
  }

  function permission(key, granted) {
    if (key.startsWith('resource/')) {
      get('/open/gateways/-/permissions/', key + ' ticket resource authorization ' + granted, v => {
        const item = ticket(v, key);
        return { query: { target_app_code: item.app_code, gateway_name: item.gateway_name, grant_dimension: 'resource', limit: 100 } };
      }, { name: "ITSM resource grant outcome", context: { key, granted } });
    } else {
      get('/open/mcp-servers/permissions/', key + ' ticket MCP authorization ' + granted, v => ({
        query: { bk_app_code: ticket(v, key).app_code, limit: 100 },
      }), { name: "ITSM MCP grant outcome", context: { key, granted } });
    }
  }

  for (const key of ticketKeys) {
    record(key, 'pending');
    permission(key, false);
    for (const [reason, phrase] of [
      ['source', 'invalid callback source app'],
      ['token', 'invalid callback_token'],
      ['ticket', 'ticket id mismatch'],
    ]) {
      add('POST', callbackPath, key + ' callback rejects wrong ' + reason, v => {
        const body = ticketBody(ticket(v, key));
        if (reason === 'token') body.callback_token = 'invalid-e2e-token';
        if (reason === 'ticket') body.ticket.id = 'invalid-e2e-ticket';
        return { body, caller: reason === 'source' ? 'test' : 'admin', status: 400, error: 'INVALID_ARGUMENT' };
      }, { name: "ITSM callback rejects invalid request", context: { phrase } });
    }
    record(key, 'pending');
    permission(key, false);
    const expected = key.split('/')[1];
    for (const repeated of [false, true]) {
      add('POST', callbackPath, key + (repeated ? ' repeated callback is idempotent' : ' callback updates the record'), v => ({
        body: ticketBody(ticket(v, key)),
      }), { name: "ITSM callback acknowledgement" });
      record(key, expected);
      permission(key, expected === 'approved');
    }
  }
}

function archive(entries) {
  const blocks = [];
  for (const [name, text] of Object.entries(entries)) {
    const data = Buffer.from(text);
    const header = Buffer.alloc(512);
    header.write(name);
    header.write('0000644\0', 100);
    header.write('0000000\0', 108);
    header.write('0000000\0', 116);
    header.write(data.length.toString(8).padStart(11, '0') + '\0', 124);
    header.write('00000000000\0', 136);
    header.fill(32, 148, 156);
    header.write('0', 156);
    header.write('ustar\0', 257);
    header.write('00', 263);
    const sum = header.reduce((total, byte) => total + byte, 0);
    header.write(sum.toString(8).padStart(6, '0') + '\0 ', 148);
    blocks.push(header, data, Buffer.alloc((512 - data.length % 512) % 512));
  }
  return gzipSync(Buffer.concat([...blocks, Buffer.alloc(1024)]));
}

function upload(v, entries) {
  const boundary = 'bruno-docs-' + v.suffix;
  return {
    body: Buffer.concat([
      Buffer.from('--' + boundary + '\r\nContent-Disposition: form-data; name="file"; filename="docs.tgz"\r\nContent-Type: application/gzip\r\n\r\n'),
      archive(entries), Buffer.from('\r\n--' + boundary + '--\r\n'),
    ]),
    headers: { 'Content-Type': 'multipart/form-data; boundary=' + boundary },
  };
}

function pythonFiles(tar) {
  const contents = [];
  for (let offset = 0; offset + 512 <= tar.length && tar[offset] !== 0;) {
    const name = tar.toString('utf8', offset, offset + 100).split('\0')[0];
    const size = parseInt(tar.toString('ascii', offset + 124, offset + 136).split('\0')[0].trim(), 8);
    if (!Number.isInteger(size) || size < 0 || offset + 512 + size > tar.length) throw new Error('Invalid SDK tar member size');
    if (name.endsWith('.py')) contents.push(tar.toString('utf8', offset + 512, offset + 512 + size));
    offset += 512 + Math.ceil(size / 512) * 512;
  }
  return contents.join('\n');
}

function late({ add, get, configure, create, stage, sync, version, publish, cleanup, dataplane, gateway, g }) {
  const esb = '/inner/esb/systems/';
  const esbQuery = env => ({ target_app_code: env('v2_esb_app_code') });
  const esbIds = env => ({
    system: Number(env('v2_esb_system_id')),
    target: Number(env('v2_esb_component_id')),
    granted: Number(env('v2_esb_granted_component_id')),
    foreign: Number(env('v2_esb_other_component_id')),
  });
  get(esb, 'ESB fixture system is visible', () => ({ query: { user_auth_type: 'default' } }), { name: "ESB fixture system is visible", context: { esbIds } }, (data, v, env) => { v.esbSystemName = data.find(row => row.id === esbIds(env).system).name; });
  get(esb + '{system_id}/permissions/components/', 'ESB components retain system and permission ownership', (v, env) => ({
    path: { system_id: esbIds(env).system }, query: esbQuery(env),
  }), { name: "ESB components retain system and permission ownership", context: { esbIds } });
  add('POST', esb + '{system_id}/permissions/apply/', 'Create an isolated ESB component application', (v, env) => ({
    path: { system_id: esbIds(env).system }, status: 201,
    body: { ...esbQuery(env), component_ids: [esbIds(env).target], expire_days: 180, reason: 'native-bruno-' + v.suffix },
  }), { name: "Create an isolated ESB component application" }, (data, v) => { v.esbRecord = data.record_id; });
  const esbRecord = esb + 'permissions/apply-records/{record_id}/';
  const esbRecordInput = (v, env) => ({ path: { record_id: v.esbRecord }, query: esbQuery(env) });
  const esbPending = { name: "ESB application detail matches this run", context: { esbIds } };
  get(esbRecord, 'ESB application detail matches this run', esbRecordInput, esbPending);
  get(esb + 'permissions/apply-records/', 'ESB application list contains the created record', (v, env) => ({
    query: { ...esbQuery(env), limit: 1, offset: 0 },
  }), { name: "ESB application list contains the created record" });
  get(esbRecord, 'ESB application rejects an incorrect application scope', (v, env) => ({
    path: { record_id: v.esbRecord }, query: { target_app_code: env('bk_app_code') }, status: 404, error: 'NOT_FOUND',
  }));
  const esbPermissions = esb + 'permissions/app-permissions/';
  const granted = (data, env) => data.find(row => row.id === esbIds(env).granted);
  get(esbPermissions, 'ESB renewal starts from a granted component', (v, env) => ({ query: esbQuery(env) }),
    { name: "ESB renewal starts from a granted component", context: { granted } },
    (data, v, env) => { v.esbExpiresBefore = granted(data, env).expires_in; });
  add('POST', esb + 'permissions/renew/', 'Renew the isolated granted ESB component', (v, env) => ({
    status: 204, body: { ...esbQuery(env), component_ids: [esbIds(env).granted], expire_days: 360 },
  }));
  get(esbPermissions, 'ESB renewal extends the same component permission', (v, env) => ({ query: esbQuery(env) }), { name: "ESB renewal extends the same component permission", context: { granted } });
  add('POST', esb + '{system_id}/permissions/apply/', 'ESB application rejects a component from another system', (v, env) => ({
    path: { system_id: esbIds(env).system }, status: 400, error: 'INVALID_ARGUMENT',
    body: { ...esbQuery(env), component_ids: [esbIds(env).foreign], expire_days: 180, reason: 'native-bruno-' + v.suffix },
  }));
  get(esbRecord, 'Invalid ESB input preserves the pending application', esbRecordInput, esbPending);

  create('docs');
  stage('docs', 'prod');
  sync('docs', 'artifact', [['echo'], ['hidden', false], ['removed'], ['snapshot_only']]);
  add('POST', syncPath + 'resource-docs/', 'Import bilingual resource documentation', v => {
    const marker = 'Bruno documentation ' + g(v, 'docs');
    return { path: gateway(v, 'docs'), status: 201,
      ...upload(v, { 'en/echo.md': '# Echo\n\n' + marker, 'zh/echo.md': '# Echo\n\n' + marker }) };
  });
  version('docs', '1.0.0');
  publish('docs', '1.0.0', ['prod']);
  const documentInput = v => ({ path: { ...gateway(v, 'docs'), resource_name: 'echo' },
    query: { stage_name: 'prod' }, headers: { 'Accept-Language': 'en' } });
  const documentCheck = { name: "Published resource documentation matches imported content", context: { g } };
  get(openPath + 'resources/{resource_name}/', 'Published resource documentation matches imported content', documentInput, documentCheck, undefined,
    (r, v) => r.status === 200 && r.data?.data?.doc?.content?.includes('Bruno documentation ' + g(v, 'docs')));
  add('POST', syncPath + 'resource-docs/', 'Resource documentation rejects an archive without documents', v => ({
    path: gateway(v, 'docs'), status: 400, error: 'INVALID_ARGUMENT', ...upload(v, { 'readme.txt': 'No resource docs' }),
  }));
  get(openPath + 'resources/{resource_name}/', 'Rejected documentation archive preserves published content', documentInput, documentCheck);
  sync('docs', 'artifact', [['echo'], ['hidden', false], ['draft_only']]);
  get(openPath + 'resources/', 'Confirm SDK draft differs from the published snapshot', v => ({
    path: gateway(v, 'docs'), query: { fields: 'id,name' },
  }), { name: "Confirm SDK draft differs from the published snapshot" });
  add('POST', syncPath + 'sdks/', 'Generate a Python SDK from the requested resource version', v => ({
    path: gateway(v, 'docs'), status: 201, body: { resource_version: '1.0.0', languages: ['python'], version: '1.0.0' },
  }), { name: "Generate a Python SDK from the requested resource version", context: { g } }, (data, v) => { v.sdkDownload = data[0].url; });
  get('{download_url}', 'Downloaded SDK includes the versioned resource implementation', v => ({
    path: { download_url: v.sdkDownload }, caller: 'anonymous',
  }), { name: "Downloaded SDK includes the versioned resource implementation", context: { pythonFiles, gunzipSync } });
  add('POST', syncPath + 'sdks/', 'SDK generation rejects a resource version absent from the gateway', v => ({
    path: gateway(v, 'docs'), status: 404, body: { resource_version: '9.9.9', languages: ['python'], version: '1.0.0' },
  }));
  cleanup('docs');

  configure('logs', 'observe', [['echo', true, false, { appVerifiedRequired: true }]]);
  dataplane('logs', 'prod', 'echo', 'observe', 200, 'admin');
  get(openPath + 'resources/', 'Capture the resource identity for real log assertions', v => ({
    path: gateway(v, 'logs'), query: { fields: 'id,name' },
  }), { name: "Capture the resource identity for real log assertions" }, (data, v) => {
    v.logResource = data[0].id; v.logStarted = Math.floor(Date.now() / 1000); v.logCalls = [];
  });
  // Wait only for an unpublished route. Each successful call contributes one measured log.
  for (const caller of ['test', 'test', 'admin']) {
    dataplane('logs', 'prod', 'echo', 'observe', 200, caller, undefined, (data, v, env, res) => {
      const requestId = res.getHeader('x-bkapi-request-id');
      if (typeof requestId !== 'string' || !requestId) throw new Error('APISIX request ID header is missing');
      v.logCalls.push({ app: env(caller === 'test' ? 'test_bk_app_code' : 'bk_app_code'), requestId });
    }, r => r.status !== 404 || (r.data?.error?.code || r.data?.code_name) !== 'API_NOT_FOUND');
  }
  const lookup = '/open/tools/log/query_by_request_id/';
  for (const index of [0, 1, 2]) {
    get(lookup, 'Real APISIX log matches request ' + index, v => ({ query: { request_id: v.logCalls[index].requestId } }), { name: "Real APISIX request log identity", context: { index } }, undefined, r => r.status === 200 && r.data?.data?.length === 1);
  }
  get(lookup, 'Unknown UUID request ID returns no log records', v => ({
    query: { request_id: '00000000-0000-4000-8000-' + v.suffix.replace(/[^0-9]/g, '').padEnd(12, '0').slice(0, 12) },
  }), { name: "Unknown UUID request ID returns no log records" }, (data, v) => { v.logEnded = Math.floor(Date.now() / 1000); });
  const logQuery = v => ({ gateway_name: g(v, 'logs'), resource_name: 'echo', status: 200,
    time_start: v.logStarted - 60, time_end: v.logEnded, limit: 100 });
  const logInput = (v, env) => ({ path: { app_code: env('test_bk_app_code') }, query: logQuery(v) });
  get(logPath, 'Application log query isolates the two ordinary application requests', logInput, { name: "Application log query isolates the two ordinary application requests", context: { g } }, (data, v) => { v.logPages = []; }, r => r.status === 200 && r.data?.data?.count === 2);
  for (const offset of [0, 1]) {
    get(logPath, 'Application log pagination offset ' + offset, (v, env) => ({
      ...logInput(v, env), query: { ...logQuery(v), limit: 1, offset },
    }), { name: "Application log pagination offset 0" }, (data, v) => { v.logPages.push(data.results[0].request_id); });
  }
  get(logPath, 'Application log request ID lookup matches a single call', (v, env) => ({
    ...logInput(v, env), query: { ...logQuery(v), request_id: v.logCalls[0].requestId },
  }), { name: "Application log request ID lookup matches a single call" });
  for (const mode of ['foreign-app', 'different-status', 'outside-time']) {
    get(logPath, 'Application log query excludes ' + mode, (v, env) => ({
      ...logInput(v, env), query: { ...logQuery(v),
        ...(mode === 'foreign-app' ? { request_id: v.logCalls[2].requestId } : {}),
        ...(mode === 'different-status' ? { status: 503 } : {}),
        ...(mode === 'outside-time' ? { time_start: v.logStarted - 120, time_end: v.logStarted - 1 } : {}),
      },
    }), { name: "Application log filters exclude other records" });
  }
  for (const mode of ['limit', 'time']) {
    get(logPath, 'Application log query rejects invalid ' + mode, (v, env) => ({
      ...logInput(v, env), status: 400, error: 'INVALID_ARGUMENT',
      query: { ...logQuery(v), ...(mode === 'limit' ? { limit: 101 } : { time_end: v.logStarted - 61 }) },
    }));
  }
  cleanup('logs');

  configure('alarm', 'observe', [['echo', true, false, { appVerifiedRequired: true }]]);
  get(openPath + 'resources/', 'Capture the monitor fixture identity', v => ({
    path: gateway(v, 'alarm'), query: { fields: 'id,name' },
  }), { name: "Capture the monitor fixture identity" }, (data, v) => {
    v.alarmResource = data[0].id;
    v.alarmStarted = Math.floor(Date.now() / 1000);
    v.alarmIds = [0, 1, 2].map(index => 'e2e-alarm-' + v.suffix + index);
  });
  const monitor = '/inner/monitor/alarm-types/{alarm_type}/callback/';
  const event = (v, env, index) => ({ type: 'ANOMALY_NOTICE', strategy: { id: 29 },
    event: { id: v.alarmIds[index], begin_time: v.alarmStarted, create_time: v.alarmStarted,
      dimensions: { api_id: v.gateways.alarm, resource_id: v.alarmResource, stage: 'prod',
        app_code: env('test_bk_app_code'), code_name: 'E2E_NO_NOTIFICATION' } },
  });
  add('POST', monitor, 'Monitoring callback queues an isolated application alarm', (v, env) => ({
    path: { alarm_type: 'app_request' }, query: { token: env('v2_monitor_token') }, body: event(v, env, 0), caller: 'anonymous',
  }), { name: "Monitoring callback queues an isolated application alarm" });
  const alarmQuery = v => ({
    gateway_name: g(v, 'alarm'), time_start: v.alarmStarted - 60, time_end: Math.ceil(Date.now() / 1000), limit: 100,
  });
  const alarmInput = (v, env) => ({ path: { app_code: env('test_bk_app_code') }, query: alarmQuery(v) });
  get(alarmPath, 'Celery marks the unmatched synthetic alarm as skipped', alarmInput, { name: "Celery marks the unmatched synthetic alarm as skipped", context: { g } }, undefined, (r, v) => r.status === 200 && r.data?.data?.results?.some(row => row.alarm_id === v.alarmIds[0] && row.status === 'skipped'));
  get(alarmPath, 'Alarm status and resource filters find the same record', (v, env) => ({
    ...alarmInput(v, env), query: { ...alarmQuery(v), status: 'skipped', resource_name: 'echo' },
  }), { name: "Alarm status and resource filters find the same record" });
  for (const mode of ['different-status', 'foreign-app', 'outside-time']) {
    get(alarmPath, 'Alarm query excludes ' + mode, (v, env) => ({
      path: { app_code: env(mode === 'foreign-app' ? 'bk_app_code' : 'test_bk_app_code') },
      query: { ...alarmQuery(v),
        ...(mode === 'different-status' ? { status: 'received' } : {}),
        ...(mode === 'outside-time' ? { time_end: v.alarmStarted - 1 } : {}),
      },
    }), { name: "Alarm filters exclude other records" });
  }
  add('POST', monitor, 'Monitoring callback rejects an invalid token without queuing work', (v, env) => ({
    path: { alarm_type: 'app_request' }, status: 400, error: 'INVALID_ARGUMENT',
    query: { token: 'invalid-e2e-token' }, body: event(v, env, 1), caller: 'anonymous',
  }));
  add('POST', monitor, 'Monitoring callback rejects an unknown alarm type', (v, env) => ({
    path: { alarm_type: 'e2e-unknown' }, status: 400, error: 'INVALID_ARGUMENT',
    query: { token: env('v2_monitor_token') }, body: event(v, env, 2), caller: 'anonymous',
  }));
  get(alarmPath, 'Rejected monitor callbacks preserve the single accepted record', alarmInput,
    { name: "Rejected monitor callbacks preserve the single accepted record" });
  cleanup('alarm');
}

module.exports = { early, late, readItsmFixtures };
