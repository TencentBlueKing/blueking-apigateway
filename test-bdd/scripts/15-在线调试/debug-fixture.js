// UI contract fixture: real run-owned gateway/stage/resource IDs; schema, method
// and debug response are intercepted. This never invokes the gateway upstream.
const { expect } = require('../../runtime/bdd-test');
const {
  getGatewayId, navigateToGatewayPage, pageApiGet, unwrapApiResults, waitForPageReady,
} = require('../../runtime/helpers');

async function fulfill(route, data) {
  await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ code: 0, data }) });
}

async function prepareDebugging(page, testInfo, method = 'GET') {
  const gatewayId = Number(getGatewayId());
  await navigateToGatewayPage(page, gatewayId, '在线调试', '/online-debugging');
  const stages = unwrapApiResults(await pageApiGet(page, `/gateways/${gatewayId}/stages/`));
  const stage = stages.find(item => item.release?.status === 'success' && item.resource_version?.version);
  expect(stage, 'Setup must publish a run-owned stage before debugging').toBeTruthy();
  const resources = unwrapApiResults(await pageApiGet(page,
    `/gateways/${gatewayId}/releases/stages/${stage.id}/resources/`, { limit: 10000, offset: 0 }));
  const source = resources.find(item => item.method === 'GET' && !item.path.includes('{'));
  expect(source, 'Setup must provide a published GET resource without path placeholders').toBeTruthy();
  const resource = { ...source, method };
  const prefix = `/backend/gateways/${gatewayId}`;
  const requests = [];
  let response = { status_code: 200, proxy_time: 12, size: 1, body: '{"result":"bdd-debug-ok"}',
    headers: { 'Content-Type': 'application/json', 'X-Bdd-Result': 'debug-response' } };
  // Install the write boundary before interactions. Unexpected methods fail closed.
  await page.route(url => url.pathname === `${prefix}/tests/`, async route => {
    expect(route.request().method()).toBe('POST');
    const payload = route.request().postDataJSON();
    requests.push(payload);
    await fulfill(route, response);
  });
  await page.route(url => url.pathname === `${prefix}/releases/stages/${stage.id}/resources/`,
    route => fulfill(route, [resource]));
  await page.route(url => url.pathname === `${prefix}/releases/stages/${stage.id}/resources/${resource.id}/schema/`,
    route => fulfill(route, { parameter_schema: [
      { in: 'query', name: 'bdd_query', schema: { type: 'string', default: 'initial-query' } },
      { in: 'header', name: 'X-Bdd-Request', schema: { type: 'string', default: 'bdd-header' } },
    ], body_example: { message: 'initial-body' } }));
  testInfo.annotations.push({ type: 'mock', description:
    'UI contract only: run-owned IDs; resource method/schema, debug POST and history are intercepted. No upstream invocation or history persistence coverage.' });
  await page.goto(page.url().split('?')[0] + `?stage_id=${stage.id}`);
  await waitForPageReady(page);
  await expect(page.locator('.request-source-path')).toContainText(resource.path);
  await expect(page.locator('.request-source-path')).toContainText(method);
  await expect(page.getByRole('button', { name: '发送', exact: true })).toBeEnabled();
  return { gatewayId, stage, resource, prefix, requests, setResponse(value) { response = value; } };
}

async function fillQuery(page, value) {
  await page.locator('.request-payload .tab-label').filter({ hasText: 'Params' }).click();
  const table = page.locator('.request-payload .params-collapse .variable-table').first();
  await expect(table.locator('.edit-input input').nth(0)).toHaveValue('bdd_query');
  await table.locator('.edit-input input').nth(1).fill(value);
}

async function fillBody(page, body) {
  await page.locator('.request-payload .tab-label').filter({ hasText: 'Body' }).click();
  const editor = page.locator('.request-payload .raw-content .monaco-editor textarea');
  await editor.focus();
  await editor.press('ControlOrMeta+A');
  await editor.press('Backspace');
  await page.keyboard.insertText(body);
  await expect(page.locator('.request-payload .raw-content .view-lines')).toHaveText(body);
}

async function send(page, fixture) {
  const count = fixture.requests.length;
  const response = page.waitForResponse(res => new URL(res.url()).pathname === `${fixture.prefix}/tests/`
    && res.request().method() === 'POST');
  await page.getByRole('button', { name: '发送', exact: true }).click();
  expect((await response).status()).toBe(200);
  expect(fixture.requests).toHaveLength(count + 1);
  const payload = fixture.requests[count];
  expect(payload).toMatchObject({ resource_id: fixture.resource.id, stage_id: fixture.stage.id,
    method: fixture.resource.method, use_test_app: true });
  return payload;
}

module.exports = { prepareDebugging, fulfill, fillQuery, fillBody, send };
