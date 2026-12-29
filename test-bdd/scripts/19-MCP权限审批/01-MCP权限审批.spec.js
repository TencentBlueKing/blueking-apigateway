// @generated from: test-bdd/cases/19-MCP权限审批/01-MCP权限审批.md
const { BASE_URL, getGatewayId } = require('../../runtime/helpers');
const { test, expect } = require('../../runtime/bdd-test');

test.describe('功能: MCP权限审批 - MCP权限审批管理', () => {
  for (const [tab, state] of [['待审批', 'unprocessed'], ['已审批', 'processed'], ['应用权限', null]]) {
    test(`场景: ${tab}按应用 ID 筛选空结果`, async ({ page }) => {
      const id = getGatewayId();
      await page.goto(new URL(`/${id}/mcp/permission`, BASE_URL).href);
      const panel = page.locator('.content-view .permission');
      await panel.locator('.tab').getByText(tab, { exact: false }).first().click();
      const app = `bddmissing${Date.now().toString(36)}`;
      const endpoint = state ? 'app-permission-apply' : 'app-permissions';
      const [response] = await Promise.all([
        page.waitForResponse(r => {
          const url = new URL(r.url());
          return url.pathname === `/backend/gateways/${id}/mcp-servers/-/permissions/${endpoint}/`
            && url.searchParams.get('bk_app_code') === app && url.searchParams.get('state') === state;
        }),
        panel.getByPlaceholder('请输入应用 ID', { exact: true }).fill(app),
      ]);
      expect(response.status()).toBe(200);
      expect((await response.json()).data).toMatchObject({ count: 0, results: [] });
      await expect(panel.getByText('搜索结果为空', { exact: true }).first()).toBeVisible();
    });
  }

  test('场景: MCP权限审批通过 (read-only verification)', async () => {
    test.skip(true, '缺少本次测试专属MCP权限申请，未验证实际通过流程');
  });

  test('场景: MCP权限审批驳回 (read-only verification)', async () => {
    test.skip(true, '缺少本次测试专属MCP权限申请，未验证实际驳回流程');
  });
});
