// @generated from: test-bdd/cases/15-在线调试/01-在线调试.md
// Source-reviewed UI contract tests; request/response interception is intentional.
const { test, expect } = require('../../runtime/bdd-test');
const { prepareDebugging, fillQuery, fillBody, send } = require('./debug-fixture');

test.describe('功能: 在线调试 - API在线调试（模拟上游）', () => {
  test.setTimeout(90000);

  for (const method of ['GET', 'POST']) {
    test(`场景: ${method}请求提交参数并显示响应（模拟）`, async ({ page }, testInfo) => {
      const fixture = await prepareDebugging(page, testInfo, method);
      const body = JSON.stringify({ message: `bdd-${method.toLowerCase()}-body` });
      await fillQuery(page, `bdd-${method.toLowerCase()}-query`);
      await fillBody(page, body);
      const payload = await send(page, fixture);
      expect(payload.query_params).toEqual({ bdd_query: `bdd-${method.toLowerCase()}-query` });
      expect(payload.headers).toMatchObject({ 'X-Bdd-Request': 'bdd-header' });
      expect(JSON.parse(payload.body)).toEqual(JSON.parse(body));
      const response = page.locator('.response-container');
      await expect(response.locator('.response-status')).toContainText('200');
      // Switching tabs unmounts the code editor. Wait for Pretty to finish formatting first.
      await expect(response.locator('.response-content .cm-line')).toHaveText([
        '{', '"result": "bdd-debug-ok"', '}',
      ]);
      await response.getByText('Headers', { exact: true }).click();
      await expect(response).toContainText('X-Bdd-Result');
      await expect(response).toContainText('debug-response');
    });
  }

  test('场景: 上游500显示错误状态和正文（模拟）', async ({ page }, testInfo) => {
    const fixture = await prepareDebugging(page, testInfo);
    // Dashboard HTTP succeeds; upstream status_code is 500. The global failure
    // guard remains active for genuine dashboard/network failures.
    fixture.setResponse({ status_code: 500, proxy_time: 5, size: 1,
      body: '{"error":"bdd-controlled-upstream-failure"}', headers: { 'Content-Type': 'application/json' } });
    await send(page, fixture);
    const response = page.locator('.response-container');
    await expect(response.locator('.response-status .error')).toHaveText('500');
    await expect(response.locator('.response-content .cm-content')).toContainText('bdd-controlled-upstream-failure');
  });

  test('场景: 资源关键字筛选排除不匹配项并可恢复', async ({ page }, testInfo) => {
    const fixture = await prepareDebugging(page, testInfo);
    const search = page.locator('.resize-aside input').last();
    await search.fill(fixture.resource.name);
    await expect(page.locator('.component-list li')).toHaveCount(1);
    await expect(page.locator('.component-list li')).toContainText(fixture.resource.name);
    await search.fill('bdd_resource_that_does_not_exist');
    await expect(page.locator('.component-list li')).toHaveCount(0);
    await search.fill('');
    await expect(page.locator('.component-list li')).toHaveCount(1);
    await expect(page.locator('.component-list li')).toContainText(fixture.resource.name);
  });
});
