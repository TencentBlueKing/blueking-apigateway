// Bruno sets the current step and its captured values in runtime variables.
// Each step selects an existing native request and supplies its inputs and assertions.
const { names } = require('./requests.js');
const steps = [];
const get = (path, label, input, check, save, settle) => add('GET', path, label, input, check, save, settle);
function add(method, path, label, input = () => ({}), check, save, settle, name) {
  const selected = name || names[method + ' ' + path];
  if (!selected) throw new Error('No native Bruno request for ' + method + ' ' + path);
  const step = { name: selected, label, input, check, save, settle, method, path };
  steps.push(step);
  return step;
}

const s = '/sync/gateways/{gateway_name}/';
const o = '/open/gateways/{gateway_name}/';
const i = '/inner/gateways/{gateway_name}/';
const anyRecords = '/inner/gateways/permissions/apply-records/';
const mcpRecords = '/inner/mcp-server/permissions/apply-records/';
const requiredApp = e => e('test_bk_app_code');
const byName = (rows, name) => rows.find(row => row.name === name);
const keys = obj => Object.keys(obj || {});
const g = (v, kind) => 'bp-e2e-' + kind + '-' + v.suffix;
const gateway = (v, group) => ({ gateway_name: g(v, group) });
const namesOf = items => items.map(item => item.name);

function document(group, v, marker, resources) {
  return {
    openapi: '3.0.0',
    info: { title: g(v, group), version: '1.0.0' },
    paths: Object.fromEntries(resources.map(([name, pub = true, authorized = false, oauth = {}, apply = authorized, tags]) => ['/' + name, {
      get: {
        operationId: name,
        ...(tags && { tags }),
        description: name + ' ' + marker,
        parameters: [{ name: 'value_' + marker, in: 'query', required: false, schema: { type: 'string' } }],
        responses: { 200: { description: 'httpbin echo' } },
        'x-bk-apigateway-resource': {
          descriptionEn: name + ' ' + marker,
          isPublic: pub,
          allowApplyPermission: apply,
          backend: { name: 'default', method: 'get', path: '/anything/' + marker + '/' + name },
          authConfig: { appVerifiedRequired: authorized, userVerifiedRequired: false, resourcePermissionRequired: authorized, ...oauth },
        },
      },
    }])),
  };
}

function create(group, config = () => ({})) {
  add('POST', s, 'Sync ' + group + ' gateway', (v, e) => ({
    path: gateway(v, group),
    body: { description: 'Native Bruno ' + group, is_public: true, maintainers: [e('v2_maintainer', 'admin')], ...config(v, e) },
  }), { name: "Synced gateway identity", context: { g, group } }, (data, v) => { v.gateways[group] = data.id; });
}
function stageBody(stageName, e) {
  return { name: stageName, description: 'Bruno ' + stageName, backends: [
    { name: 'default', config: { timeout: 30, loadbalance: 'roundrobin', hosts: [{ host: e('v2_backend_url'), weight: 100 }] } },
  ] };
}
function stage(group, stageName, options = {}) {
  add('POST', s + 'stages/', 'Sync ' + group + '/' + stageName, (v, e) => ({
    path: gateway(v, group),
    body: { ...stageBody(stageName, e), ...options },
  }), { name: "Synced stage identity", context: { stageName, group } }, (data, v) => { if (group === 'release' && stageName === 'prod') v.prodStage = data.id; });
}
function sync(group, marker, list, check, save) {
  add('POST', s + 'resources/', 'Sync ' + group + ' ' + marker + ' resources', v => ({
    path: gateway(v, group),
    body: { content: JSON.stringify(document(group, v, marker, list)), delete: true },
  }), check || ({ name: "Resource sync change lists" }), save);
}
function version(group, value, save) {
  add('POST', s + 'resource_versions/', 'Snapshot ' + group + ' ' + value, v => ({
    path: gateway(v, group), body: { version: value, comment: 'Bruno ' + value },
  }), { name: "Resource version identity", context: { value } }, save);
}
function publish(group, value, stages, status = 200, errorField) {
  add('POST', s + 'resource_versions/release/', 'Publish ' + group + ' ' + value + ' to ' + stages.join(','), v => ({
    path: gateway(v, group), body: { version: value, stage_names: stages }, status,
  }), { name: "Release version and target stages", context: { status, value, stages, errorField } });
}
function configure(group, marker, resources, stages = ['prod']) {
  create(group);
  for (const item of stages) stage(group, item);
  sync(group, marker, resources);
  version(group, '1.0.0');
  publish(group, '1.0.0', stages);
}
function status(group, statusValue, expected = 204, error) {
  add('PUT', i + 'status/', (statusValue ? 'Enable ' : 'Disable ') + group, v => ({
    path: gateway(v, group), body: { status: statusValue }, status: expected, error,
  }));
}
function drop(group, expected = 204, error) {
  add('DELETE', i, 'Delete ' + group, v => ({ path: gateway(v, group), status: expected, error }));
}
function cleanup(group, stages = ['prod']) {
  status(group, 0);
  // The status update creates a history for each published stage synchronously.
  // A pending publish or a second stage can take longer than DELETE's 45s budget.
  if (stages.length) {
    add('GET', '/backend/gateways/{gateway_id}/releases/histories/', 'Confirm ' + group + ' disable reports',
      v => ({ path: { gateway_id: v.gateways[group] }, web: true }), undefined, undefined, response => {
        if (response.status !== 200) throw new Error('Release history returned HTTP ' + response.status);
        const rows = response.data.data.results;
        let complete = true;
        for (const stage of stages) {
          const latest = rows.filter(row => row.stage.name === stage).sort((a, b) => b.id - a.id)[0];
          if (latest?.source !== 'gateway_disable') throw new Error('Missing disable for ' + group + '/' + stage);
          if (['doing', 'pending'].includes(latest.status)) complete = false;
          else if (latest.status !== 'success') throw new Error('Disable ' + group + '/' + stage + ': ' + latest.status);
        }
        return complete;
      }, 'native-disable-history').fullMode = 'compose';
  }
  // After the last report even the last route must be gone on the first request.
  if (stages.length > 1) {
    for (const target of stages) {
      const check = dataplane(group, target, 'echo', '', 404);
      check.fullMode = 'compose';
      check.settle = undefined;
    }
  }
  drop(group);
}
function dataplane(group, stageName, resource, marker, status = 200, caller = 'anonymous', error, save, settle) {
  const expectedRoute = data => data && typeof data.url === 'string' && data.url.endsWith('/anything/' + marker + '/' + resource);
  return get('/api/{gateway_name}/{stage_name}/{resource_name}', 'Call ' + group + '/' + stageName + '/' + resource + ' as ' + caller, v => ({
    path: { ...gateway(v, group), stage_name: stageName, resource_name: resource }, status, caller, error,
  }), { name: "Echo the requested resource version", context: { status, expectedRoute } }, save,
  settle || (r => {
    if (r.status === 404) return status === 404;
    if (r.status !== 200) return true; // Assert unexpected responses immediately.
    if (r.data?.method !== 'GET' || !r.data.url?.endsWith('/' + resource)) {
      throw new Error('Unexpected response for ' + group + '/' + stageName + '/' + resource);
    }
    return status === 200 && expectedRoute(r.data);
  }));
}
function projection(group, stageName, marker, published) {
  const path = o + 'released/stages/{stage_name}/resources/';
  const input = v => ({ path: { ...gateway(v, group), stage_name: stageName } });
  get(path, 'Released ' + stageName + ' resources for ' + marker, input,
    { name: "Published resource names", context: { namesOf, published } }, undefined,
    r => r.status === 200 && r.data.data.results.length === published.length &&
      published.every(name => namesOf(r.data.data.results).includes(name)));
  for (const offset of [0, 1]) {
    get(path, 'Released ' + stageName + ' page ' + offset,
      v => ({ ...input(v), query: { limit: 1, offset } }), { name: "Released resources pagination", context: { published, offset } }, (data, v) => { if (offset === 0) v.previousPage = data.results[0].id; });
  }
  get(path + '{resource_name}/', 'Published echo schema for ' + stageName + ' ' + marker,
    v => ({ path: { ...input(v).path, resource_name: 'echo' } }), { name: "Published echo schema and version marker", context: { namesOf, marker } }, (data, v) => { v.schema = data.schema; },
    r => r.status === 200 && r.data.data.schema?.parameters?.[0]?.name === 'value_' + marker);
  get(o + 'resources/{resource_name}/', 'Compatible echo detail for ' + stageName, v => ({
    path: { ...gateway(v, group), resource_name: 'echo' }, query: { stage_name: stageName },
    headers: { 'Accept-Language': 'en' },
  }), { name: "Compatible echo schema and description", context: { marker } });
}

create('release');
require('./integrations.js').early({ add, get });

const releaseStart = steps.length;
create('release');
add('POST', s + 'related-apps/', 'Link the managing application', (v, e) => ({
  path: gateway(v, 'release'), body: { related_app_codes: [e('bk_app_code')] }, status: 201,
}));
stage('release', 'prod');
add('POST', s + 'stages/', 'Reject a loopback backend on a stage', (v, e) => {
  const body = stageBody('test', e);
  body.backends[0].config.hosts[0].host = 'http://localhost:8080';
  return { path: gateway(v, 'release'), body, status: 400 };
}, { name: 'Loopback backend rejected on stage' });
for (const statuses of [[], [199], [200, 200]]) {
  add('POST', s + 'stages/', 'Reject health check HTTP statuses ' + JSON.stringify(statuses), (v, e) => {
    const body = stageBody('test', e);
    body.backends[0].config.checks = { active: { healthy: { http_statuses: statuses } } };
    return { path: gateway(v, 'release'), body, status: 400 };
  }, { name: 'Invalid health check HTTP statuses rejected on stage' });
}
add('POST', s + 'stages/', 'Reject a resource-only plugin on a stage', (v, e) => ({
  path: gateway(v, 'release'),
  body: { ...stageBody('test', e), plugin_configs: [{ type: 'redirect', yaml: 'uri: /echo' }] },
  status: 400,
}), { name: 'Resource-only plugin rejected on stage' });
stage('release', 'test', { plugin_configs: [{ type: 'bk-legacy-invalid-params', yaml: '{}' }] });
for (const [label, plugin] of [
  ['Reject a stage-only plugin on a resource', { type: 'bk-legacy-invalid-params', yaml: '{}' }],
  ['Reject literal backslash-n as a YAML line separator', { type: 'redirect', yaml: 'uri: /echo\\nret_code: 307' }],
]) {
  add('POST', s + 'resources/', label, v => {
    const spec = document('release', v, 'v1', [['echo']]);
    spec.paths['/echo'].get['x-bk-apigateway-resource'].pluginConfigs = [plugin];
    return { path: gateway(v, 'release'), body: { content: JSON.stringify(spec), delete: false }, status: 400 };
  }, { name: 'Invalid resource plugin rejected', context: { plugin } });
}
const original = [['echo'], ['hidden', false], ['removed']];
sync('release', 'v1', original, { name: "Sync release v1 resources" }, (data, v) => { v.added = data.added.map(item => item.id); });
sync('release', 'v1', original, { name: "Sync release v1 resources response" });
get(o + 'resources/', 'Editing resource field projection', v => ({
  path: gateway(v, 'release'), query: { fields: 'id,name,method,path' },
}), { name: "Editing resource field projection", context: { namesOf, keys } });
version('release', '1.0.0', (data, v) => { v.v1 = data.id; });
publish('release', '1.0.0', ['prod', 'test']);
for (const target of ['prod', 'test']) {
  dataplane('release', target, 'echo', 'v1');
  dataplane('release', target, 'removed', 'v1');
  projection('release', target, 'v1', ['echo', 'removed']);
}
sync('release', 'v2', [['echo'], ['hidden', false]], { name: "Sync release v2 resources" });
version('release', '1.1.0', (data, v) => { v.v2 = data.id; });
sync('release', 'draft', [['echo'], ['hidden', false], ['draft']]);
dataplane('release', 'test', 'echo', 'v1');
publish('release', '1.1.0', ['test']);
dataplane('release', 'test', 'echo', 'v2');
dataplane('release', 'prod', 'echo', 'v1');
dataplane('release', 'test', 'removed', 'v1', 404);
dataplane('release', 'prod', 'removed', 'v1');
projection('release', 'test', 'v2', ['echo']);
projection('release', 'prod', 'v1', ['echo', 'removed']);
for (const resource of ['hidden', 'draft']) {
  get(o + 'released/stages/{stage_name}/resources/{resource_name}/', 'Reject unreleased ' + resource, v => ({
    path: { ...gateway(v, 'release'), stage_name: 'test', resource_name: resource }, status: 404,
  }));
}
for (const limit of [1, 100]) {
  get(i + 'released-resources/', 'Inner union of released resources, limit ' + limit, v => ({
    path: gateway(v, 'release'), query: { limit },
  }), { name: "Inner union of released resources, limit 1", context: { limit, namesOf, byName } });
}
function versionLookup(label, query, check) {
  get(s + 'resource_versions/-/lookup/', label, v => ({ path: gateway(v, 'release'), query: query(v) }), check);
}
versionLookup('Version lookup by snapshot ID', v => ({ ids: v.v1 }), { name: "Version lookup by snapshot ID" });
versionLookup('Version lookup by label', () => ({ versions: '1.1.0' }), { name: "Version lookup by label" });
versionLookup('Version lookup intersects filters', v => ({ ids: v.v1, versions: '1.1.0' }), { name: "Version lookup intersects filters" });
get(s + 'resource_versions/', 'Version list pagination', v => ({
  path: gateway(v, 'release'), query: { limit: 1, offset: 1 },
}), { name: "Version list pagination" });
get(s + 'resource_versions/latest/', 'Latest snapshot returns the highest deployed version', v => ({
  path: gateway(v, 'release'),
}), { name: "Latest snapshot returns the highest deployed version" });
create('foreign');
stage('foreign', 'prod');
sync('foreign', 'foreign', [['echo']]);
version('foreign', '9.0.0', (data, v) => { v.foreignVersion = data.id; });
versionLookup('Foreign gateway snapshot does not leak into lookup', v => ({ ids: v.foreignVersion }), { name: "Foreign gateway snapshot does not leak into lookup" });
publish('release', '1.1.0', ['missing'], 400, 'stage_names');
publish('release', '9.0.0', ['prod'], 400, 'version');
dataplane('release', 'test', 'echo', 'v2');
dataplane('release', 'prod', 'echo', 'v1');
publish('release', '1.0.0', ['test']);
dataplane('release', 'test', 'echo', 'v1');
dataplane('release', 'test', 'removed', 'v1');
projection('release', 'test', 'v1', ['echo', 'removed']);
projection('release', 'prod', 'v1', ['echo', 'removed']);
const releaseSteps = steps.slice(releaseStart);

configure('private', 'private', [['echo']]);
create('private', () => ({ is_public: false }));
create('draft');
const selectedNames = v => ['release', 'private', 'draft', 'missing'].map(group => g(v, group)).join(',');
get('/open/gateways/-/lookup/', 'Public lookup excludes private, draft and missing gateways',
  v => ({ query: { names: selectedNames(v) } }), { name: "Public lookup excludes private, draft and missing gateways", context: { namesOf, g } },
  undefined, (r, v) => r.status === 200 && namesOf(r.data.data).join() === g(v, 'release'));
get('/open/gateways/-/lookup/', 'Public gateway lookup by ID',
  v => ({ query: { ids: v.gateways.release } }), { name: "Public gateway lookup by ID", context: { namesOf, g } });
get('/open/gateways/-/lookup/', 'Conflicting IDs and names select no public gateway',
  v => ({ query: { ids: v.gateways.release, names: g(v, 'private') } }), { name: "Conflicting IDs and names select no public gateway" });
get('/open/gateways/-/lookup/', 'Public lookup requires a selector', () => ({ status: 400, error: 'INVALID_ARGUMENT' }));
get('/inner/gateways/-/lookup/', 'Inner lookup projects visible, private and draft gateways',
  v => ({ query: { gateway_names: selectedNames(v), fields: 'id,name' } }), { name: "Inner lookup projects visible, private and draft gateways", context: { namesOf, g, keys } });
get('/inner/gateways/-/lookup/', 'Inner gateway lookup rejects unknown projection',
  v => ({ query: { gateway_names: selectedNames(v), fields: 'invalid_field' }, status: 400, error: 'INVALID_ARGUMENT' }));
for (const area of ['open', 'inner']) {
  get('/' + area + '/gateways/', 'Exact ' + area + ' gateway list', v => ({
    query: { name: g(v, 'release'), fuzzy: false },
  }), { name: "Exact open gateway list", context: { namesOf, g } });
  get('/' + area + '/gateways/{gateway_name}/', area + ' gateway matches the created ID', v => ({
    path: gateway(v, 'release'),
  }), { name: "open gateway matches the created ID", context: { g } });
}
get(s + 'public_key/', 'Sync public key is DER encoded', v => ({ path: gateway(v, 'release') }), { name: "Sync public key is DER encoded" }, (data, v) => { v.publicKey = data.public_key; });
for (const area of ['gateway', 'gateways']) {
  get('/open/' + area + '/{gateway_name}/public_key/', 'Open public key alias ' + area,
    v => ({ path: gateway(v, 'release') }), { name: "Open public key alias gateway" });
}
get(o + 'public_key/', 'Unknown gateway has no key', v => ({ path: gateway(v, 'missing'), status: 404 }),
  { name: "Unknown gateway has no key" });
get('/open/tools/time/get_current_unix_timestamp/', 'Unix time matches current server time', () => ({}),
  { name: "Unix time matches current server time" });
get('/open/tools/time/get_datetime/', 'UTC conversion matches current wall clock', () => ({ query: { tz_name: 'UTC' } }),
  { name: "UTC conversion matches current wall clock" });
get('/open/tools/time/get_datetime/', 'Reject unknown timezone', () => ({
  query: { tz_name: 'E2E/Invalid' }, status: 400, error: 'INVALID_ARGUMENT',
}));
add('POST', '/open/tools/time/parse_datetime_str_to_timestamp/', 'Parse exact local time', () => ({
  body: { datetime: '2024-01-02 03:04:05' },
}), { name: "Parse exact local time" });
add('POST', '/open/tools/time/parse_datetime_str_to_timestamp/', 'Reject malformed datetime', () => ({
  body: { datetime: 'invalid-date' }, status: 400, error: 'INVALID_ARGUMENT',
}));
const checkSkill = '/open/skills/declaration/check/';
const declaration = `name: demo-check
display_name: List tasks
description: List tasks
tags: [demo]
version: "1.0.0"
changelog: {date: 2026-12-03, content: Initial release}
orchestration:
  description: List tasks
  inputs: {}
  outputs:
    tasks:
      type: array<object>
      description: Tasks
      value: \${{ steps.list.outputs.data }}
  steps:
    - id: list
      uses: demo/list_tasks@prod
      description: List tasks
  guide: {not_for: none, constraints: none, errors: none, example: none}
`;
add('POST', checkSkill, 'Accept a valid Skill declaration', () => ({ body: { declaration } }),
  { name: 'Valid Skill declaration' });
add('POST', checkSkill, 'Report all invalid Skill declaration fields', () => ({
  body: { declaration: declaration.replace('1.0.0', '1.0').replace('demo/list_tasks@prod', 'invalid') },
  status: 400, error: 'INVALID_ARGUMENT',
}), { name: 'Skill declaration errors', context: { fields: ['version', 'orchestration.steps[0].uses'] } });
add('POST', checkSkill, 'Reject malformed Skill YAML', () => ({
  body: { declaration: 'name: [invalid' }, status: 400, error: 'INVALID_ARGUMENT',
}), { name: 'Skill declaration errors', context: { fields: [null] } });
add('POST', checkSkill, 'Require the declaration parameter', () => ({
  body: {}, status: 400, error: 'INVALID_ARGUMENT',
}), { name: 'Missing declaration parameter' });

const creator = 'p_bk-apigateway-skill-creator';
get('/open/skills/', 'Skill search finds the built-in Skill Creator', () => ({
  query: { keyword: 'bk-apigateway-skill-creator', type: 'platform' },
}), { name: "Skill search finds the built-in Skill Creator", context: { creator } },
(data, v) => { v.creatorVersion = data.results.find(row => row.skill_id === creator).version; });
get('/open/skills/', 'Skill search pagination', () => ({ query: { limit: 1, offset: 0 } }),
  { name: "Skill search pagination" });
get('/open/skills/', 'Skill search rejects unknown order', () => ({
  query: { order_by: 'id' }, status: 400, error: 'INVALID_ARGUMENT',
}));
get('/open/skills/{skill_id}/download/', 'Skill Creator downloads as a zip package', () => ({
  path: { skill_id: creator },
}), { name: "Skill Creator downloads as a zip package", context: { creator } });
get('/open/skills/{skill_id}/download/', 'Skill Creator downloads the specified version', v => ({
  path: { skill_id: creator }, query: { version: v.creatorVersion },
}), { name: "Skill Creator downloads as a zip package", context: { creator } });
for (const [label, skillId, query] of [
  ['missing version', creator, { version: '999.0.0' }],
  ['unknown Skill', 'p_bp-e2e-missing-skill', {}],
]) {
  get('/open/skills/{skill_id}/download/', 'Skill download rejects ' + label, () => ({
    path: { skill_id: skillId }, query, status: 404, error: 'NOT_FOUND',
  }));
}
// Exercise resource identity in the editing area before deleting the release gateway.
function syncPathParameters(routes, label, status, check, save) {
  add('POST', s + 'resources/', label, v => {
    const content = document('release', v, 'rename', routes.map(([name]) => [name]));
    content.paths = Object.fromEntries(routes.map(([name, prefix, parameter]) => {
      const operation = content.paths['/' + name].get;
      operation.parameters = [{ name: parameter, in: 'path', required: true, schema: { type: 'string' } }];
      const path = prefix + '/{' + parameter + '}/';
      operation['x-bk-apigateway-resource'].backend.path = '/anything' + path;
      return [path, { get: operation }];
    }));
    return { path: gateway(v, 'release'), body: { content: JSON.stringify(content), delete: false }, status };
  }, check, save);
}
const originalPath = ['path_parameter_rename', '/path_parameter_rename', 'old_id'];
const renamedPath = ['path_parameter_rename', '/path_parameter_rename', 'new_id'];
const exactPath = ['path_parameter_claim', '/path_parameter_rename', 'old_id'];
syncPathParameters([originalPath], 'Create resource with a path parameter', 200,
  { name: "Sync adds the resource with a path parameter" }, (data, v) => { v.pathParameterResourceId = data.added[0].id; });
for (const [label, routes] of [
  ['rename first', [renamedPath, exactPath]],
  ['exact match first', [exactPath, renamedPath]],
]) {
  syncPathParameters(routes, 'Reject path parameter rename with an exact match, ' + label, 400,
    { name: "Path parameter rename conflicts with an exact match" });
}
syncPathParameters([renamedPath], 'Rename path parameter on the existing resource', 200,
  { name: "Path parameter rename preserves the resource ID" });
syncPathParameters([['path_parameter_rename', '/moved', 'another_id']],
  'Reject a changed literal path with the same operationId', 400);
const v1ResourceSync = '/apis/{gateway_name}/resources/sync/';
function syncRouteChange(endpoint, label, method, path, check, status = 200) {
  add('POST', endpoint, label, v => {
    const name = 'path_parameter_rename';
    const content = document('release', v, 'route-change', [[name]]);
    const operation = content.paths['/' + name].get;
    content.paths = { [path]: { [method]: operation } };
    return {
      path: gateway(v, 'release'), status,
      body: { content: JSON.stringify(content), delete: false, allow_route_change: true },
    };
  }, check);
}
syncRouteChange(s + 'resources/', 'V2 route migration preserves resource identity', 'post', '/path_parameter_moved',
  { name: 'V2 route change and resource ID' });
syncRouteChange(s + 'resources/', 'V2 route migration retry does not move the resource again', 'post', '/path_parameter_moved',
  { name: 'No route change on retry' });
syncRouteChange(s + 'resources/', 'Reject migration to an occupied route', 'get', '/echo',
  { name: 'Occupied route rejects migration' }, 400);
syncRouteChange(v1ResourceSync, 'V1 route migration preserves resource identity', 'put', '/path_parameter_legacy',
  { name: 'V1 route change and resource ID' });
cleanup('draft', []);
cleanup('private');
cleanup('foreign', []);
cleanup('release', ['prod', 'test']);

const permissionDoc = [['echo', true, true], ['second', true, true], ['ready']];
function resourceIDs(group, key, wanted) {
  get(o + 'resources/', 'Read resource IDs for ' + group, v => ({
    path: gateway(v, group), query: { fields: 'id,name' },
  }), { name: "Read resource IDs for perm", context: { namesOf, wanted } },
    (data, v) => { v[key] = Object.fromEntries(data.map(item => [item.name, item.id])); });
}
function permissionCall(resource, granted, caller = 'test', changed = false) {
  // Only a stale result from the previous grant may be retried. Unexpected
  // errors, wrong routes and checks without a preceding change must fail now.
  const settled = r => {
    if (!changed) return true;
    if (granted) return !(r.status === 403 && (r.data?.error?.code || r.data?.code_name) === 'APP_NO_PERMISSION');
    return !(r.status === 200 && r.data?.method === 'GET' && r.data?.url?.endsWith('/anything/permission/' + resource));
  };
  const step = dataplane('perm', 'prod', resource, 'permission', granted ? 200 : 403, caller,
    granted ? undefined : 'APP_NO_PERMISSION', undefined, settled);
  if (changed) step.timeout = 'v2_permission_timeout_ms';
}
function activePermission(group, dimension, resources, source = 'ordinary', revoke = false, statusCode, error) {
  const path = s + 'permissions/' + (revoke ? 'revoke/' : 'grant/');
  add(revoke ? 'DELETE' : 'POST', path,
    (revoke ? 'Revoke ' : 'Grant ') + dimension + ' permission for ' + source,
    (v, e) => ({
      path: gateway(v, group), status: statusCode ?? (revoke ? 200 : 201), error,
      caller: source === 'unauthorized' ? 'test' : 'admin',
      body: {
        ...(revoke ? { target_app_codes: [source === 'control' ? e('bk_app_code') : requiredApp(e)] }
          : { target_app_code: source === 'control' ? e('bk_app_code') : requiredApp(e), expire_days: 1 }),
        grant_dimension: dimension,
        ...(resources ? { resource_names: resources } : {}),
      },
    }));
}
function listSyncPermission(group, dimension, label, check) {
  get(s + 'permissions/', label, (v, e) => ({
    path: gateway(v, group), query: { grant_dimension: dimension, bk_app_code: requiredApp(e), limit: 100 },
  }), check);
}
function approveAPI(group, dimension) {
  const path = '/backend/gateways/{gateway_id}/permissions/app-permission-apply/';
  get(path, 'Find exactly one pending ' + dimension + ' Dashboard application', (v, e) => ({
    path: { gateway_id: v.gateways[group] }, query: { bk_app_code: requiredApp(e), grant_dimension: dimension }, web: true,
  }), { name: "Find exactly one pending resource Dashboard application", context: { requiredApp } }, (data, v) => { v.pendingApproval = data.results[0].id; });
  add('POST', path + 'approval/', 'Approve ' + dimension + ' application in Dashboard', v => ({
    path: { gateway_id: v.gateways[group] }, web: true, status: 201,
    body: { ids: [v.pendingApproval], status: 'approved', comment: 'Native Bruno approval' },
  }));
}
function openApply(dimension, key, expected = 200, error, foreign = false) {
  add('POST', o + 'permissions/apply/', 'Open ' + dimension + ' application' + (foreign ? ' for a foreign app' : ''), (v, e) => ({
    path: gateway(v, 'perm'), caller: 'test', status: expected, error,
    body: {
      target_app_code: foreign ? e('bk_app_code') : requiredApp(e),
      grant_dimension: dimension, ...(dimension === 'resource' ? { resource_names: ['echo'] } : {}),
      expire_days: 180, applicant: e('v2_maintainer', 'admin'), reason: g(v, 'perm'),
    },
  }), expected === 200 ? { name: "Open resource application" } : undefined,
  key ? (data, v) => { v[key] = data.record_id; } : undefined);
}
function innerRecord(key, state, check, expected = 200, foreign = false) {
  get(anyRecords + '{record_id}/', 'API application ' + key + ' is ' + state, (v, e) => ({
    path: { record_id: v[key] }, query: { target_app_code: foreign ? e('bk_app_code') : requiredApp(e) },
    status: expected, error: expected === 404 ? 'NOT_FOUND' : undefined,
  }), expected === 200 ? { name: "API application identity and status", context: { key, requiredApp, state, check } } : undefined);
}
function currentPermissions(dimension, label, check, save, foreign = false) {
  get('/open/app/permissions/', label, v => ({
    caller: foreign ? 'admin' : 'test',
    query: { gateway_name: g(v, 'perm'), grant_dimension: dimension, limit: 100 },
  }), check, save);
}

configure('perm', 'permission', permissionDoc);
resourceIDs('perm', 'permissionIDs', ['echo', 'ready', 'second']);
dataplane('perm', 'prod', 'ready', 'permission');
permissionCall('echo', false);
permissionCall('second', false);
activePermission('perm', 'gateway', null, 'unauthorized', false, 403, 'NO_PERMISSION');
get(i + 'permissions/app-permissions/allow-apply-by-gateway/', 'Gateway permits gateway-level application', (v, e) => ({
  path: gateway(v, 'perm'), query: { target_app_code: requiredApp(e) },
}), { name: "Gateway permits gateway-level application" });
get(i + 'permissions/resources/', 'Applyable echo and unlimited ready differ', (v, e) => ({
  path: gateway(v, 'perm'), query: { target_app_code: requiredApp(e) },
}), { name: "Applyable echo and unlimited ready differ", context: { byName } });
openApply('resource', null, 400, 'INVALID_ARGUMENT', true);
openApply('resource', 'applied');
openApply('resource', null, 400, 'INVALID_ARGUMENT');
approveAPI('perm', 'resource');
innerRecord('applied', 'approved');
permissionCall('echo', true, 'test', true);
permissionCall('second', false);
currentPermissions('resource', 'Open reports the selected app and resource', { name: "Open reports the selected app and resource", context: { requiredApp, g } }, (data, v) => { v.selectedPermission = data; v.initialExpiry = data.results[0].expires; });
get('/open/gateways/-/permissions/', 'Platform-selected permission matches app-facing query', (v, e) => ({
  query: { target_app_code: requiredApp(e), gateway_name: g(v, 'perm'), grant_dimension: 'resource', limit: 100 },
}), { name: "Platform-selected permission matches app-facing query" });
currentPermissions('resource', 'Current app query isolates grants', { name: "Current app query isolates grants" }, undefined, true);
const expiry = value => Date.parse(value.replace(' ', 'T').replace(/ ([+-][0-9]{2})([0-9]{2})$/, '$1:$2'));
for (const days of [360, 0]) {
  add('POST', '/inner/gateways/permissions/renew/', 'Renew echo for ' + days + ' days', (v, e) => ({
    status: 204, body: { target_app_code: requiredApp(e), resource_ids: [v.permissionIDs.echo], expire_days: days },
  }));
  currentPermissions('resource', 'Persist echo renewal ' + days, { name: "Persist echo renewal 360", context: { days, expiry } });
}
get('/inner/gateways/permissions/app-permissions/', 'Inner lists the grant on the correct resource ID', (v, e) => ({
  query: { target_app_code: requiredApp(e) },
}), { name: "Inner lists the grant on the correct resource ID", context: { g } });
activePermission('perm', 'resource', ['second']);
activePermission('perm', 'resource', ['echo'], 'control');
listSyncPermission('perm', 'resource', 'Sync lists both owned resource grants', { name: "Sync lists both owned resource grants" });
permissionCall('second', true, 'test', true);
permissionCall('echo', true, 'admin');
activePermission('perm', 'resource', ['echo'], 'ordinary', true);
listSyncPermission('perm', 'resource', 'Selective revoke leaves only second', { name: "Selective revoke leaves only second" });
permissionCall('echo', false, 'test', true);
permissionCall('second', true);
permissionCall('echo', true, 'admin');
activePermission('perm', 'resource', null, 'ordinary', true, 400, 'INVALID_ARGUMENT');
listSyncPermission('perm', 'resource', 'Invalid revoke leaves the other grant', { name: "Invalid revoke leaves the other grant" });
activePermission('perm', 'gateway', null);
listSyncPermission('perm', 'gateway', 'Sync returns the gateway-level grant', { name: "Sync returns the gateway-level grant" });
permissionCall('echo', true, 'test', true);
activePermission('perm', 'gateway', null, 'ordinary', true);
listSyncPermission('perm', 'gateway', 'No gateway grants after revocation', { name: "No gateway grants after revocation" });
permissionCall('echo', false, 'test', true);
permissionCall('echo', true, 'admin');
openApply('gateway', 'whole');
approveAPI('perm', 'api');
innerRecord('whole', 'approved', { name: "API application whole is approved details" });
permissionCall('echo', true, 'test', true);
add('POST', anyRecords + '{record_id}/cancel/', 'Approved historical record cannot be canceled', (v, e) => ({
  status: 404, error: 'NOT_FOUND', path: { record_id: v.whole },
  body: { target_app_code: requiredApp(e), operated_by: e('v2_maintainer', 'admin') },
}));
innerRecord('whole', 'approved');
cleanup('perm');

configure('records', 'permission', permissionDoc);
resourceIDs('records', 'recordResources', ['echo', 'ready', 'second']);
for (const [resource, key] of [['echo', 'mainRecord'], ['second', 'otherRecord']]) {
  add('POST', i + 'permissions/app-permissions/apply/', 'Submit Inner ' + resource + ' record', (v, e) => ({
    path: gateway(v, 'records'), status: 201, body: {
      target_app_code: requiredApp(e), grant_dimension: 'resource', resource_ids: [v.recordResources[resource]],
      expire_days: 180, reason: g(v, 'records'),
    },
  }), { name: "Submit Inner echo record" },
  (data, v) => { v[key] = data.record_id; });
}
innerRecord('mainRecord', 'pending', { name: "API application mainRecord is pending details", context: { g } });
innerRecord('otherRecord', 'pending');
function apiRecordChange(method, statusCode, error, foreign = false) {
  add(method, anyRecords + '{record_id}/' + (method === 'POST' ? 'cancel/' : ''),
    (method === 'POST' ? 'Cancel ' : 'Delete ') + 'application record ' + statusCode, (v, e) => {
      const params = { target_app_code: foreign ? e('bk_app_code') : requiredApp(e), operated_by: e('v2_maintainer', 'admin') };
      return { path: { record_id: v.mainRecord }, status: statusCode, error, [method === 'POST' ? 'body' : 'query']: params };
    });
}
innerRecord('mainRecord', 'foreign', undefined, 404, true);
apiRecordChange('POST', 404, 'NOT_FOUND', true);
apiRecordChange('DELETE', 404, 'NOT_FOUND', true);
apiRecordChange('DELETE', 400, 'FAILED_PRECONDITION');
apiRecordChange('POST', 204);
innerRecord('mainRecord', 'canceled', { name: "API application mainRecord is canceled details" });
function listRecords(label, check) {
  get(anyRecords, label, (v, e) => ({
    query: { target_app_code: requiredApp(e), query: g(v, 'records'), limit: 100 },
  }), check);
}
listRecords('Canceled status is visible in application list',
  { name: "Canceled status is visible in application list" });
apiRecordChange('POST', 400, 'FAILED_PRECONDITION');
apiRecordChange('DELETE', 204);
innerRecord('mainRecord', 'deleted', undefined, 404);
apiRecordChange('DELETE', 404, 'NOT_FOUND');
listRecords('Delete removes only the selected application', { name: "Delete removes only the selected application" });
listSyncPermission('records', 'resource', 'Canceled application leaves no resource grant', { name: "Canceled application leaves no resource grant" });
cleanup('records');

const mcpDoc = [['echo', true, true, {}, false, ['bruno-tool']], ['ready']];
const openMcp = '/open/mcp-servers/';
const innerMcp = '/inner/mcp-server/permissions/';
const serverName = (v, group, short, stageName = 'prod') => g(v, group) + '-' + stageName + '-' + short;
const serverKey = (group, short) => group + '_' + short;
function rememberServer(group, short, v, data) {
  v[serverKey(group, short)] = data;
}
function server(v, group = 'mcp', short = 'http') {
  return v[serverKey(group, short)];
}

function syncMcp(group, short, changes = () => ({}), active = true, stageName = 'prod') {
  const stageServerName = (v, targetGroup, targetShort) => serverName(v, targetGroup, targetShort, stageName);
  add('POST', s + 'stages/{stage_name}/mcp-servers/', 'Sync MCP ' + group + '/' + short, (v, e) => ({
    path: { ...gateway(v, group), stage_name: stageName },
    body: { mcp_servers: [{
      name: short, description: 'MCP Bruno regression', title: 'E2E ' + short, resource_names: ['echo'],
      tool_names: ['echo_alias'], is_public: true, status: active ? 1 : 0, protocol_type: 'streamable_http',
      target_app_codes: [e('bk_app_code')], raw_response_enabled: true, ...changes(v, e),
    }] },
  }), { name: "MCP sync result and identity", context: { serverName: stageServerName, group, short, active, server } }, (data, v) => {
    if (data[0].id || !server(v, group, short)) rememberServer(group, short, v, data[0]);
  });
  get('/inner/mcp-servers/-/lookup/', 'Read visible MCP ' + group + '/' + short, v => ({
    query: { names: stageServerName(v, group, short) },
  }), { name: "MCP lookup visibility and identity", context: { active, serverName: stageServerName, group, short, server } }, active ? (data, v) => rememberServer(group, short, v, data[0]) : undefined,
  active ? r => r.status === 200 && r.data.data.length === 1 : undefined);
}
function envelope(body, id) {
  const found = typeof body === 'string' ? body.split(/\r?\n/).filter(line => line.startsWith('data:'))
    .map(line => JSON.parse(line.slice(5).trim())).find(message => message.id === id) : body;
  if (!found || found.id !== id || found.jsonrpc !== '2.0') throw new Error('Invalid MCP JSON-RPC envelope');
  return found;
}
const params = { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'gateway-bruno-e2e', version: '1.0.0' } };
const rpcPath = caller => '/mcp-servers/{mcp_server_name}' + (caller === 'user' ? '' : '/application') + '/mcp';
const accept = { Accept: 'application/json, text/event-stream' };
function rpc(group, phase, method, marker, caller, finish, overrides = {}) {
  const rawId = { initialize: 1, 'tools/list': 2, 'tools/call': 3 }[method];
  const slot = { initialize: 'initialize', 'tools/list': 'tools-list', 'tools/call': 'tools-call' }[method];
  const id = overrides.id || rawId;
  const name = (caller === 'user' ? 'user' : 'app') + '-streamable-http-' + slot;
  add('POST', rpcPath(caller), 'MCP ' + phase + ' ' + caller + ' ' + method, v => ({
    path: { mcp_server_name: server(v, group).name }, caller, headers: overrides.headers || accept,
    body: {
      jsonrpc: '2.0', id, method,
      params: method === 'initialize' ? params : method === 'tools/list' ? {} :
        { name: overrides.tool || 'echo_alias', arguments: { query_param: { ['value_' + marker]: [g(v, group)] } } },
    },
    status: overrides.status || 200, error: overrides.error,
  }), { name: "MCP JSON-RPC envelope", context: { overrides, envelope, id, finish } }, undefined, overrides.settle, name);
}
function mcpCall(group, caller, marker, refresh = false) {
  rpc(group, marker, 'initialize', marker, caller, { name: "MCP initialize result" },
    { settle: r => r.status === 200 });
  rpc(group, marker, 'tools/list', marker, caller, { name: "MCP tools list and versioned schema", context: { namesOf, marker } }, refresh ? { settle: r => r.status === 200 &&
    Boolean(envelope(r.data, 2).result?.tools?.[0]?.inputSchema?.properties?.query_param?.properties?.['value_' + marker]) } : {});
  rpc(group, marker, 'tools/call', marker, caller, { name: "MCP tool invokes the correct backend", context: { marker, g, group } });
}

configure('mcp', 'v1', mcpDoc);
dataplane('mcp', 'prod', 'ready', 'v1');
syncMcp('mcp', 'http');
syncMcp('mcp', 'http');
get('/inner/mcp-servers/-/lookup/', 'MCP lookup projects ID and name', v => ({
  query: { ids: server(v).id, fields: 'id,name' },
}), { name: "MCP lookup projects ID and name", context: { server } });
get('/inner/mcp-servers/-/lookup/', 'Missing MCP lookup returns no result', v => ({
  query: { names: g(v, 'mcp') + '-missing' },
}), { name: "Missing MCP lookup returns no result" });
for (const surface of ['inner', 'open']) {
  get('/' + surface + '/mcp-servers/', surface + ' MCP list pagination', v => ({
    query: { keyword: g(v, 'mcp'), limit: 1, order_by: 'id' },
  }), { name: "inner MCP list pagination", context: { server } });
}
get(openMcp, 'Filter out non-official MCP servers', v => ({
  query: { keyword: server(v).name, is_official: true }, caller: 'test',
}), { name: "Official filter excludes the uncategorized MCP server" });
add('POST', openMcp + 'batch-query/', 'Batch query projects the same MCP service', v => ({
  body: { names: [server(v).name], fields: 'id,name,title' },
}), { name: "Batch query projects the same MCP service", context: { server } });
add('POST', openMcp + 'batch-query/', 'Missing MCP server returns no batch result', v => ({
  body: { names: [server(v).name + '-missing'] },
}), { name: "Missing MCP server returns no batch result" });
get(openMcp + 'categories/', 'Active MCP categories are sorted and unique', () => ({}), { name: "Active MCP categories are sorted and unique", context: { namesOf } }, (data, v) => { v.category = data[0].name; });
syncMcp('mcp', 'http', v => ({ category_names: [v.category], labels: ['bruno-server'] }));
get(openMcp, 'Filter MCP by its synced category', v => ({
  query: { keyword: g(v, 'mcp'), category: v.category }, caller: 'test',
}), { name: "Filter MCP by its synced category", context: { server } });
get(openMcp + '{mcp_server_id}/', 'MCP detail includes public alias and v1 schema', v => ({
  path: { mcp_server_id: server(v).id }, caller: 'test',
}), { name: "MCP detail includes public alias and v1 schema", context: { server } });
get(openMcp, 'Public MCP list still requires app credentials', () => ({
  caller: 'anonymous', status: 400, error: 'INVALID_ARGS',
}));
get(openMcp + '{mcp_server_id}/', 'Public MCP detail still requires app credentials', v => ({
  path: { mcp_server_id: server(v).id }, caller: 'anonymous', status: 400, error: 'INVALID_ARGS',
}));

function userMcpDetail(short, isPublic) {
  get('/open/user/mcp-servers/', 'List user-visible MCP ' + short, v => ({
    query: { keyword: server(v, 'mcp', short).name, is_public: isPublic, is_official: short === 'private' ? false : undefined },
    caller: 'user',
  }), { name: "User sees the selected MCP server", context: { server, short } }, (data, v) => {
    v.userMcpId = data.results[0].id;
    v.userMcpInstall = data.results[0].install;
  });
  get('/open/user/mcp-servers/{mcp_server_id}/', 'Retrieve user-visible MCP ' + short, v => ({
    path: { mcp_server_id: v.userMcpId }, caller: 'user',
  }), { name: "User MCP detail matches the listed server", context: { isPublic } });
}
userMcpDetail('http', true);

for (const caller of ['admin', 'user']) {
  mcpCall('mcp', caller, 'v1');
  get(rpcPath(caller), 'Stateless MCP GET rejects ' + caller, v => ({
    path: { mcp_server_name: server(v).name }, caller, status: 405, headers: { Accept: 'text/event-stream' },
  }), { name: "Stateless MCP GET rejects admin" });
}
rpc('mcp', 'bad Accept', 'initialize', 'v1', 'admin', null,
  { status: 400, headers: { Accept: 'text/event-stream' } });
rpc('mcp', 'ungranted', 'initialize', 'v1', 'test', null, { status: 403, error: 'Forbidden' });
syncMcp('mcp', 'stopped', undefined, false);
const syncServers = s + 'mcp-servers/';
const syncServerDetail = syncServers + '{mcp_server_id}/';
get(syncServers, 'Sync lists both active and stopped MCP servers', v => ({
  path: gateway(v, 'mcp'),
}), { name: 'All managed MCP servers', context: { server } });
get(syncServers, 'Sync filters the stopped MCP server', v => ({
  path: gateway(v, 'mcp'), query: { stage_name: 'prod', status: 0, keyword: 'stopped', limit: 1, offset: 0 },
}), { name: 'Filtered stopped MCP server', context: { server } });
get(syncServers, 'Sync rejects invalid MCP pagination', v => ({
  path: gateway(v, 'mcp'), query: { limit: 0 }, status: 400, error: 'INVALID_ARGUMENT',
}));
get(syncServerDetail, 'Sync returns the stopped MCP configuration', v => ({
  path: { ...gateway(v, 'mcp'), mcp_server_id: server(v, 'mcp', 'stopped').id },
}), { name: 'Managed MCP configuration', context: { server, short: 'stopped', status: 0 } });
get(syncServerDetail, 'Sync rejects a missing MCP server', v => ({
  path: { ...gateway(v, 'mcp'), mcp_server_id: 0 }, status: 404, error: 'NOT_FOUND',
}));

function openMcpApply(short, status, error, save) {
  add('POST', openMcp + 'permissions/apply/', 'MCP Open application on ' + short + ' expects ' + status, (v, e) => ({
    status, error, body: { bk_app_code: requiredApp(e), mcp_server_ids: [server(v, 'mcp', short).id],
      applied_by: e('v2_maintainer', 'admin'), reason: g(v, 'mcp') },
  }), status === 200 ? { name: "MCP Open application on http expects 200", context: { requiredApp, server } } : undefined, save);
}
function mcpOpenLookup(state, foreign = false) {
  get(openMcp + 'permissions/apply-records/-/lookup/', 'Look up MCP application ' + state, (v, e) => ({
    query: { bk_app_code: foreign ? e('bk_app_code') : requiredApp(e), ids: v.mcpApply },
  }), { name: "MCP lookup returns the selected application state", context: { foreign, state, server } });
}
openMcpApply('stopped', 404, 'NOT_FOUND');
openMcpApply('http', 200, undefined, (data, v) => { v.mcpApply = data[0].record_id; });
mcpOpenLookup('pending');
mcpOpenLookup('foreign', true);
get(openMcp + 'permissions/apply-records/', 'MCP application list returns only selected record', (v, e) => ({
  query: { bk_app_code: requiredApp(e), mcp_server_id: server(v).id },
}), { name: "MCP application list returns only selected record" });
openMcpApply('http', 409, 'CONFLICT');
add('PUT', '/backend/gateways/{gateway_id}/mcp-servers/{mcp_server_id}/permissions/app-permission-apply/{record_id}/status/',
  'Approve MCP application in Dashboard', v => ({
    path: { gateway_id: v.gateways.mcp, mcp_server_id: server(v).id, record_id: v.mcpApply },
    body: { status: 'approved', comment: 'Native Bruno approval' }, web: true, status: 204,
  }));
mcpOpenLookup('approved');
get(syncServerDetail, 'Sync returns the active MCP configuration', v => ({
  path: { ...gateway(v, 'mcp'), mcp_server_id: server(v).id },
}), { name: 'Managed MCP configuration', context: { server, short: 'http', status: 1 } });
get(syncServerDetail, 'MCP usage approval does not grant Sync access', v => ({
  path: { ...gateway(v, 'mcp'), mcp_server_id: server(v).id }, caller: 'test', status: 403, error: 'NO_PERMISSION',
}));
get(openMcp + 'permissions/', 'MCP app grants show the approval source', (v, e) => ({
  query: { bk_app_code: requiredApp(e), limit: 100 },
}), { name: "MCP app grants show the approval source", context: { server } });
get(openMcp + '{mcp_server_id}/permissions/', 'MCP grant also visible from server permissions', v => ({
  path: { mcp_server_id: server(v).id }, query: { limit: 100 },
}), { name: "MCP grant also visible from server permissions", context: { requiredApp } });
for (const surface of ['', 'app-permissions/']) {
  get(innerMcp + surface, 'Inner MCP permission reports owned status ' + surface, (v, e) => ({
    query: { target_app_code: requiredApp(e), keyword: g(v, 'mcp') },
  }), { name: "Inner MCP permission reports owned status ", context: { server } });
}
mcpCall('mcp', 'test', 'v1');
sync('mcp', 'v2', mcpDoc);
version('mcp', '1.1.0');
publish('mcp', '1.1.0', ['prod']);
mcpCall('mcp', 'admin', 'v2', true);
rpc('mcp', 'unknown tool', 'tools/call', 'v2', 'admin', null, { tool: 'missing_tool' });
stage('mcp', 'stag');
publish('mcp', '1.1.0', ['stag']);
syncMcp('mcp', 'staghttp', () => ({ title: 'E2E staghttp' }), true, 'stag');
const marketplaceMcp = '/backend/mcp-marketplace/';
get(marketplaceMcp + 'stages/', 'MCP marketplace stages list active counts and sort order', v => ({
  query: { keyword: g(v, 'mcp') }, web: true,
}), { name: "MCP marketplace stages count active servers and sort deterministically", context: { byName } });
get(marketplaceMcp + 'stages/', 'MCP marketplace stages keep zero-count stages when filtered by category', v => ({
  query: { keyword: g(v, 'mcp'), categories: v.category }, web: true,
}), { name: "MCP marketplace stages preserve zero-count stages under category filter", context: { byName } });
get(marketplaceMcp + 'servers/', 'MCP marketplace servers filter by single stage', v => ({
  query: { keyword: g(v, 'mcp'), stage_names: 'stag', limit: 100 }, web: true,
}), { name: "MCP marketplace servers filter by single stage", context: { server } });
get(marketplaceMcp + 'servers/', 'MCP marketplace servers filter by comma-separated stages', v => ({
  query: { keyword: g(v, 'mcp'), stage_names: 'prod,stag', limit: 100 }, web: true,
}), { name: "MCP marketplace servers filter by multiple stages", context: { server } });
get(marketplaceMcp + 'servers/', 'MCP marketplace servers return empty list for unknown stage', v => ({
  query: { keyword: g(v, 'mcp'), stage_names: 'nonexistent-e2e-stage', limit: 100 }, web: true,
}), { name: "MCP marketplace servers return empty for unknown stage" });
get(marketplaceMcp + 'categories/', 'MCP marketplace categories reflect prod stage count', v => ({
  query: { keyword: g(v, 'mcp'), stage_names: 'prod' }, web: true,
}), { name: "MCP marketplace category counts respond to stage filter", context: { byName, expectedCount: 1 } });
get(marketplaceMcp + 'categories/', 'MCP marketplace categories reflect stag stage count', v => ({
  query: { keyword: g(v, 'mcp'), stage_names: 'stag' }, web: true,
}), { name: "MCP marketplace category counts respond to stage filter", context: { byName, expectedCount: 0 } });
syncMcp('mcp', 'private', () => ({ is_public: false, labels: ['bruno-server'] }));
userMcpDetail('private', false);
get(openMcp + '{mcp_server_id}/', 'App cannot retrieve a private MCP server', v => ({
  path: { mcp_server_id: v.userMcpId }, caller: 'test', status: 404,
}));

// Use an independent server so the manual approval above cannot satisfy the grant check
syncMcp('mcp', 'auto', () => ({ target_app_codes: [] }));
const autoServer = v => server(v, 'mcp', 'auto');
const mcpDetail = '/backend/gateways/{gateway_id}/mcp-servers/{mcp_server_id}/';
const autoDetail = v => ({ path: { gateway_id: v.gateways.mcp, mcp_server_id: autoServer(v).id }, web: true });
function checkAutoApproval(expected) {
  get(mcpDetail, 'MCP auto-approval setting is ' + expected, autoDetail,
    { name: "MCP auto-approval setting", context: { expected, server: autoServer } });
}
function toggleAutoApproval(enabled) {
  add('PATCH', mcpDetail, (enabled ? 'Enable' : 'Disable') + ' MCP auto-approval', v => ({
    ...autoDetail(v), status: 204, body: { permission_auto_approve_enabled: enabled },
  }));
  checkAutoApproval(enabled);
}
checkAutoApproval(false);
toggleAutoApproval(true);
add('POST', openMcp + 'permissions/apply/', 'Apply for MCP access without manual approval', (v, e) => ({
  body: { bk_app_code: requiredApp(e), mcp_server_ids: [autoServer(v).id],
    applied_by: e('v2_second_maintainer'), reason: autoServer(v).name },
}), { name: "MCP Open application on http expects 200", context: { requiredApp, server: autoServer } },
(data, v) => { v.autoMcpApply = data[0].record_id; });
get(openMcp + 'permissions/apply-records/-/lookup/', 'MCP application is automatically approved', (v, e) => ({
  query: { bk_app_code: requiredApp(e), ids: v.autoMcpApply },
}), { name: "MCP auto-approval records the reason", context: { autoServer } },
undefined, r => r.status !== 200 || r.data.data?.[0]?.status !== 'pending');
get(openMcp + '{mcp_server_id}/permissions/', 'Auto-approval grants the applying app MCP access', v => ({
  path: { mcp_server_id: autoServer(v).id }, query: { limit: 100 },
}), { name: "MCP grant also visible from server permissions", context: { requiredApp } });
toggleAutoApproval(false);
cleanup('mcp', ['prod', 'stag']);

configure('mcpr', 'v1', mcpDoc);
dataplane('mcpr', 'prod', 'ready', 'v1');
syncMcp('mcpr', 'records');
for (const foreign of [false, true]) {
  add('POST', innerMcp + 'apply/', 'Submit ' + (foreign ? 'control' : 'ordinary') + ' MCP application', (v, e) => ({
    body: { target_app_code: foreign ? e('bk_app_code') : requiredApp(e), mcp_server_ids: [server(v, 'mcpr', 'records').id],
      applied_by: e('v2_maintainer', 'admin'), reason: g(v, 'mcpr') },
  }), { name: "Submit ordinary MCP application", context: { foreign, requiredApp, server } }, (data, v) => { v[foreign ? 'mcpControl' : 'mcpRecord'] = data[0].record_id; });
}
function checkMcpRecord(state, status = 200, foreign = false, control = false) {
  const key = control ? 'mcpControl' : 'mcpRecord';
  get(mcpRecords + '{record_id}/', 'Read MCP application ' + state, (v, e) => ({
    path: { record_id: v[key] }, query: { target_app_code: foreign ? e('bk_app_code') : requiredApp(e) },
    status, error: status === 404 ? 'NOT_FOUND' : undefined,
  }), status === 200 ? { name: "MCP application identity and status", context: { server, key, state } } : undefined);
}
function mcpChange(method, status, error, foreign = false) {
  add(method, mcpRecords + '{record_id}/' + (method === 'POST' ? 'cancel/' : ''),
    method + ' MCP application expects ' + status, (v, e) => ({
      path: { record_id: v.mcpRecord }, status, error,
      [method === 'POST' ? 'body' : 'query']: { target_app_code: foreign ? e('bk_app_code') : requiredApp(e), operated_by: e('v2_maintainer', 'admin') },
    }));
}
function mcpList(state) {
  get(mcpRecords, 'MCP record list after ' + state, (v, e) => ({
    query: { target_app_code: requiredApp(e), query: g(v, 'mcpr') },
  }), { name: "MCP application list tracks state changes", context: { state, server } });
}
checkMcpRecord('pending');
mcpList('pending');
mcpChange('POST', 404, 'NOT_FOUND', true);
mcpChange('DELETE', 404, 'NOT_FOUND', true);
checkMcpRecord('foreign', 404, true);
mcpChange('DELETE', 400, 'FAILED_PRECONDITION');
checkMcpRecord('pending');
mcpChange('POST', 204);
checkMcpRecord('canceled');
mcpList('canceled');
mcpChange('POST', 400, 'FAILED_PRECONDITION');
checkMcpRecord('canceled');
mcpChange('DELETE', 204);
checkMcpRecord('deleted', 404);
mcpChange('DELETE', 404, 'NOT_FOUND');
mcpList('deleted');
checkMcpRecord('pending', 200, true, true);
cleanup('mcpr');

create('admin');
create('admin', (v, e) => ({ maintainers: [e('v2_maintainer', 'admin'), e('v2_second_maintainer')] }));
function removeMember(alreadyRemoved) {
  add('DELETE', i + 'maintainers/', 'Remove second maintainer' + (alreadyRemoved ? ' again' : ''), (v, e) => ({
    path: gateway(v, 'admin'), query: { maintainers: e('v2_second_maintainer') },
  }), { name: "Remove second maintainer", context: { alreadyRemoved } });
}
removeMember(false);
get(i, 'Gateway retains the original administrator', v => ({ path: gateway(v, 'admin') }),
  { name: "Gateway retains the original administrator" });
get('/backend/gateways/{gateway_id}/audits/logs/', 'Member removal records before and after audit state', v => ({
  path: { gateway_id: v.gateways.admin }, web: true, query: { op_type: 'delete' },
}), { name: "Member removal records before and after audit state" });
removeMember(true);
stage('admin', 'prod');
sync('admin', 'admin', [['echo']]);
version('admin', '1.0.0');
publish('admin', '1.0.0', ['prod']);
dataplane('admin', 'prod', 'echo', 'admin');
syncMcp('admin', 'lifecycle');
function webMcpStatus(expected) {
  get('/backend/gateways/{gateway_id}/mcp-servers/{mcp_server_id}/', 'Linked MCP reflects gateway status ' + expected, v => ({
    path: { gateway_id: v.gateways.admin, mcp_server_id: server(v, 'admin', 'lifecycle').id }, web: true,
  }), { name: "Linked MCP reflects gateway status 1", context: { expected } });
}
webMcpStatus(1);
drop('admin', 400, 'FAILED_PRECONDITION');
status('admin', 0);
get('/backend/gateways/{gateway_id}/', 'Dashboard shows disabled status', v => ({
  path: { gateway_id: v.gateways.admin }, web: true,
}), { name: "Dashboard shows disabled status" });
webMcpStatus(0);
dataplane('admin', 'prod', 'echo', 'admin', 404);
add('POST', s + 'stages/{stage_name}/mcp-servers/', 'Reject MCP sync while the gateway is disabled', v => ({
  path: { ...gateway(v, 'admin'), stage_name: 'prod' },
  body: { mcp_servers: [{ name: 'during-disable', description: 'Disabled gateway fixture', status: 1,
    resource_names: ['echo'], is_public: true }] },
  status: 400, error: 'FAILED_PRECONDITION',
}));
status('admin', 1);
dataplane('admin', 'prod', 'echo', 'admin');
get('/inner/mcp-servers/-/lookup/', 'Rejected MCP sync remains absent after the gateway is enabled', v => ({
  query: { names: serverName(v, 'admin', 'during-disable', 'prod') },
}), { name: "Missing MCP lookup returns no result" });
cleanup('admin');
get(i, 'Deleted gateway is no longer readable', v => ({ path: gateway(v, 'admin'), status: 404 }));
get('/inner/gateways/-/lookup/', 'Deleted gateway is absent from lookup', v => ({
  query: { gateway_names: g(v, 'admin') },
}), { name: "Deleted gateway is absent from lookup" });

const protectedPath = v => ({ gateway_name: 'e2e-protected-' + v.suffix });
add('POST', s, 'Create fixture with protected prefix', (v, e) => ({
  path: protectedPath(v), body: { description: 'Protected prefix fixture', maintainers: [e('v2_maintainer', 'admin')] },
}), { name: "Create fixture with protected prefix", context: { protectedPath } },
(data, v) => { v.protectedId = data.id; });
add('PUT', i + 'status/', 'Inner cannot disable fixture outside bp prefix', v => ({
  path: protectedPath(v), body: { status: 0 }, status: 400, error: 'INVALID_ARGUMENT',
}));
add('DELETE', i, 'Inner cannot delete fixture outside bp prefix', v => ({
  path: protectedPath(v), status: 400, error: 'INVALID_ARGUMENT',
}));
get(i, 'Protected fixture still exists', v => ({ path: protectedPath(v) }),
  { name: "Protected fixture still exists" });
add('PUT', '/backend/gateways/{gateway_id}/status/', 'Disable owned protected fixture in Dashboard', v => ({
  path: { gateway_id: v.protectedId }, body: { status: 0 }, web: true, status: 204,
}));
add('DELETE', '/backend/gateways/{gateway_id}/', 'Delete owned protected fixture in Dashboard', v => ({
  path: { gateway_id: v.protectedId }, web: true, status: 204,
}));

function oauthResources(appOnly) {
  return [
    ['echo', true, true, { userVerifiedRequired: !appOnly }],
    ['public', true, true, { userVerifiedRequired: true, oauth2PublicClientEnabled: true }],
    ['personal', true, true, { userVerifiedRequired: true, oauth2PersonalClientEnabled: true }],
  ];
}
function scope(mode, want, surface = 'resources', status = 200) {
  get('/inner/oauth2/client-scopes/' + surface + '/', 'OAuth2 ' + mode + ' ' + surface + ' projects ' + want.join(','),
    v => ({ query: { oauth_client_type: mode, gateway_name: g(v, 'oauth'), limit: 100 }, status,
      error: status === 400 ? 'INVALID_ARGUMENT' : undefined }),
    status === 200 ? { name: "OAuth2 scope filters the published resources", context: { byName, g, surface, want, serverName, namesOf } } : undefined, undefined,
    status === 200 && want.length ? (r, v) => r.status === 200 && Boolean(byName(r.data.data.results, g(v, 'oauth'))) : undefined);
}
function oauthLookup(enabled) {
  get(i + 'released-resources/-/lookup/', 'Released lookups reflect OAuth2 app switch=' + enabled, v => ({
    path: gateway(v, 'oauth'), query: { names: 'echo,personal,public,missing' },
  }), { name: "Released lookups reflect OAuth2 app switch=true", context: { namesOf, enabled, byName } });
}

create('oauth', () => ({ oauth2_app_enabled: true }));
for (const target of ['test', 'prod']) stage('oauth', target);
sync('oauth', 'oauth', oauthResources(false));
version('oauth', '1.0.0');
publish('oauth', '1.0.0', ['test', 'prod']);
scope('public', ['public']);
scope('personal', ['personal']);
scope('app_delegated', ['echo', 'public', 'personal']);
scope('app_only', []);
sync('oauth', 'oauth', oauthResources(true));
version('oauth', '1.1.0');
publish('oauth', '1.1.0', ['test']);
scope('app_only', ['echo']);
scope('app_delegated', ['echo', 'public', 'personal']);
oauthLookup(true);
syncMcp('oauth', 'scope', () => ({ tool_names: ['echo'], oauth2_public_client_enabled: true, oauth2_personal_client_enabled: true }));
get(openMcp, 'MCP install supports browser authorization and personal tokens', v => ({
  query: { keyword: server(v, 'oauth', 'scope').name },
}), { name: "MCP install supports both credentials", context: { server } });
for (const mode of ['public', 'personal', 'app_delegated']) scope(mode, ['scope'], 'mcp-servers');
scope('app_only', [], 'mcp-servers', 400);
create('oauth', () => ({ oauth2_app_enabled: false }));
scope('app_delegated', []);
scope('app_only', []);
scope('personal', ['personal']);
scope('app_delegated', ['scope'], 'mcp-servers');
oauthLookup(false);
const resourceUrl = e => e('scheme') + '://' + e('host') + '/api/bk-apigateway/prod/api/v2/open/gateways/';
get('/open/.well-known/oauth-protected-resource', 'OAuth protected-resource metadata describes the configured issuer', (v, e) => ({
  query: { resource: resourceUrl(e) }, caller: 'anonymous',
}), { name: "OAuth protected-resource metadata describes the configured issuer", context: { resourceUrl } });
get('/open/.well-known/oauth-protected-resource', 'Reject invalid OAuth resource URI', () => ({
  query: { resource: 'invalid' }, caller: 'anonymous', status: 400,
}));
cleanup('oauth', ['prod', 'test']);

require('./integrations.js').late({ add, get, configure, create, stage, sync, version, publish, drop, cleanup, dataplane, gateway, g });
const clusterSteps = steps.filter(step => step.fullMode !== 'compose');
const composeSteps = steps.filter(step => step.fullMode !== 'cluster');
module.exports = { steps: clusterSteps, composeSteps, releaseSteps };
