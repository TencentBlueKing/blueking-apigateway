// @generated from: test-bdd/cases/28-个人工作台/01-我的申请.md
// @generated-date: 2026-06-04

const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, pageApiGet, unwrapApiData, waitForPageReady } = require('../../runtime/helpers');

test.describe('功能: 个人工作台 - 我的申请', () => {
  test('场景: 查看我的申请', async ({ page }) => {
    await page.goto(`${BASE_URL.replace(/\/$/, '')}/personal-workbench/my-apply`, { waitUntil: 'domcontentloaded' });
    await waitForPageReady(page);
    await expect(page).toHaveURL(/\/personal-workbench\/my-apply/);

    const gatewayResponse = await pageApiGet(page, '/me/workbench/permissions/gateway/applied/');
    const mcpResponse = await pageApiGet(page, '/me/workbench/permissions/mcp/applied/');
    for (const response of [gatewayResponse, mcpResponse]) {
      const data = unwrapApiData(response);
      expect(data).toMatchObject({ results: expect.any(Array), count: expect.any(Number) });
      expect(data.count).toBeGreaterThanOrEqual(data.results.length);
    }

    const tabs = page.locator('.personal-workbench-top-bar');
    await expect(tabs.getByText('API 网关', { exact: true })).toBeVisible();
    await expect(tabs.getByText('MCP Server', { exact: true })).toBeVisible();

    const content = page.locator('.bk-table, .bk-exception, [class*="empty"], [class*="table"]').first();
    await expect(content).toBeVisible({ timeout: 10000 });
  });
});
