// @generated from: test-bdd/cases/16-调试历史/01-调试历史.md
// History list/detail are deterministic UI fixtures, not persisted backend records.
const { test, expect } = require('../../runtime/bdd-test');
const { prepareDebugging, fulfill, send } = require('../15-在线调试/debug-fixture');

async function history(page, testInfo) {
  const fixture = await prepareDebugging(page, testInfo);
  const record = { id: 910001, gateway_id: fixture.gatewayId, resource_name: fixture.resource.name,
    created_time: new Date().toISOString(),
    request: { request_method: 'GET', request_url: `https://bdd.invalid${fixture.resource.path}?bdd_query=history-query`,
      path_params: {}, query_params: { bdd_query: 'history-query' }, headers: { 'X-Bdd-Request': 'history-header' },
      body: '{"message":"history-body"}' },
    response: { data: { status_code: 200, proxy_time: 12, size: 1, body: '{"result":"history-response"}',
      curl: 'curl https://bdd.invalid/history-owned-record', headers: { 'X-Bdd-Result': 'history-response' } } } };
  const other = { ...record, id: 910002, resource_name: `${fixture.resource.name}_excluded` };
  const queries = [];
  await page.route(url => url.pathname === `${fixture.prefix}/tests/histories/`, async route => {
    expect(route.request().method()).toBe('GET');
    const query = new URL(route.request().url()).searchParams;
    queries.push(Object.fromEntries(query));
    // Exact fixture matching makes omitted/incorrect UI parameters observable.
    const name = query.get('resource_name');
    await fulfill(route, name === record.resource_name ? [record] : name ? [] : [record, other]);
  });
  await page.route(url => url.pathname === `${fixture.prefix}/tests/histories/${record.id}/`,
    route => fulfill(route, record));
  await page.locator('.resource-top-bar .history').click();
  const slider = page.locator('.request-record-slider');
  await expect(slider).toBeVisible();
  await expect(slider.getByRole('button', { name: '请求详情', exact: true })).toHaveCount(2);
  return { ...fixture, record, other, queries, slider };
}

test.describe('功能: 调试历史 - 请求记录管理（模拟历史接口）', () => {
  test.setTimeout(90000);

  test('场景: 打开历史并查看指定请求详情（模拟）', async ({ page }, testInfo) => {
    const fixture = await history(page, testInfo);
    const row = fixture.slider.locator('tr').filter({ hasText: fixture.record.resource_name })
      .filter({ hasNotText: fixture.other.resource_name });
    const detail = page.waitForResponse(res => new URL(res.url()).pathname
      === `${fixture.prefix}/tests/histories/${fixture.record.id}/`);
    await row.getByRole('button', { name: '请求详情', exact: true }).click();
    expect((await detail).status()).toBe(200);
    const expanded = fixture.slider.locator('.details-tab');
    await expect(expanded).toBeVisible();
    await expect(expanded.locator('.code .view-lines')).toContainText('history-owned-record');
    await expanded.getByText('请求URL', { exact: true }).click();
    await expect(expanded.locator('.request-url')).toContainText(fixture.record.request.request_url);
    await expanded.getByText('Request Body', { exact: true }).click();
    await expect(expanded.locator('.request-body .view-lines')).toContainText('history-body');
    await expanded.getByText('Response Body', { exact: true }).click();
    await expect(expanded.locator('.response-body .view-lines')).toContainText('history-response');
  });

  test('场景: 按资源筛选历史并回填重试（模拟）', async ({ page }, testInfo) => {
    const fixture = await history(page, testInfo);
    const search = fixture.slider.getByPlaceholder('请输入资源名称', { exact: true });
    const filtered = page.waitForResponse(res => new URL(res.url()).pathname === `${fixture.prefix}/tests/histories/`
      && new URL(res.url()).searchParams.get('resource_name') === fixture.record.resource_name);
    await search.fill(fixture.record.resource_name);
    await search.press('Enter');
    await filtered;
    const query = fixture.queries.at(-1);
    expect(query).toMatchObject({ resource_name: fixture.record.resource_name, offset: '0', limit: '10000' });
    for (const key of ['time_start', 'time_end']) {
      if (key in query) expect(query[key]).toMatch(/^\d+$/);
    }
    expect('time_start' in query).toBe('time_end' in query);
    await expect(fixture.slider.getByRole('button', { name: '去重试', exact: true })).toHaveCount(1);
    await expect(fixture.slider).not.toContainText(fixture.other.resource_name);
    await fixture.slider.getByRole('button', { name: '去重试', exact: true }).click();
    await expect(fixture.slider).toBeHidden();
    const payload = await send(page, fixture);
    expect(payload.query_params).toEqual(fixture.record.request.query_params);
    expect(payload.path_params).toEqual({});
    expect(payload.headers).toMatchObject(fixture.record.request.headers);
    expect(JSON.parse(payload.body)).toEqual(JSON.parse(fixture.record.request.body));
    await expect(page.locator('.response-container .response-status')).toContainText('200');
    await expect(page.locator('.response-container .view-lines')).toContainText('bdd-debug-ok');
  });
});
