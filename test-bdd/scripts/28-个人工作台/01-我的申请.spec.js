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
    const gatewayData = unwrapApiData(gatewayResponse);
    const mcpData = unwrapApiData(mcpResponse);
    for (const data of [gatewayData, mcpData]) {
      expect(data).toMatchObject({ results: expect.any(Array), count: expect.any(Number) });
      expect(data.count).toBeGreaterThanOrEqual(data.results.length);
    }

    for (let i = 1; i < gatewayData.results.length; i += 1) {
      const prev = gatewayData.results[i - 1];
      const curr = gatewayData.results[i];
      const prevTime = Date.parse(prev.applied_time);
      const currTime = Date.parse(curr.applied_time);
      expect(Number.isFinite(prevTime)).toBe(true);
      expect(Number.isFinite(currTime)).toBe(true);
      expect(prevTime).toBeGreaterThanOrEqual(currTime);
      if (prevTime === currTime) {
        expect(prev.id).toBeGreaterThan(curr.id);
      }
    }

    const tabs = page.locator('.personal-workbench-top-bar');
    await expect(tabs.getByText('API 网关', { exact: true })).toBeVisible();
    await expect(tabs.getByText('MCP Server', { exact: true })).toBeVisible();

    const content = page.locator('.bk-table, .bk-exception, [class*="empty"], [class*="table"]').first();
    await expect(content).toBeVisible({ timeout: 10000 });
  });
});
