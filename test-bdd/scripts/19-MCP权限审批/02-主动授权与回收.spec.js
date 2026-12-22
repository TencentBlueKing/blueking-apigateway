// @generated from: test-bdd/cases/19-MCP权限审批/02-主动授权与回收.md
// No proxy invocation or real app credential required.
const { test, expect } = require('../../runtime/bdd-test');
const {
  BASE_URL, getGatewayId, createTestName, createTestMcpServer, getActiveDialog,
  pageApiGet, pageApiPatch, pageApiDelete, unwrapApiData, unwrapApiResults,
} = require('../../runtime/helpers');

test.describe('功能: MCP权限审批 - 主动授权与回收', () => {
  test('场景: 自有 MCP 通过 UI 主动授权后删除并回查权限', async ({ page }) => {
    const gatewayId = getGatewayId();
    const name = createTestName('bdd-mcp-perm');
    // The backend validates this identifier locally; it never looks up an app secret.
    const app = `bdd${Date.now().toString(36)}`;
    let server;
    await page.goto(BASE_URL);
    try {
      server = await createTestMcpServer(page, gatewayId, { name, ensurePublished: false });
      const path = `/gateways/${gatewayId}/mcp-servers/${server.id}/`;
      const query = () => pageApiGet(page, `/gateways/${gatewayId}/mcp-servers/-/permissions/app-permissions/`, { mcp_server_id: server.id, bk_app_code: app });
      expect(unwrapApiResults(await query())).toEqual([]);
      await page.goto(`${BASE_URL.replace(/\/$/, '')}/${gatewayId}/mcp/detail/${server.id}`);
      await page.getByText('已授权应用', { exact: true }).click();
      const panel = page.locator('.auth');
      await panel.getByRole('button', { name: '主动授权', exact: true }).click();
      const dialog = getActiveDialog(page);
      await dialog.getByPlaceholder('请输入应用 ID', { exact: true }).fill(app);
      const [response] = await Promise.all([
        page.waitForResponse(r => new URL(r.url()).pathname === `/backend${path}permissions/` && r.request().method() === 'POST'),
        dialog.getByRole('button', { name: '确定', exact: true }).click(),
      ]);
      expect(response.status(), await response.text()).toBe(201);
      expect(response.request().postDataJSON()).toEqual({ bk_app_code: app });
      await expect(dialog).toBeHidden();
      const granted = unwrapApiResults(await query());
      expect(granted).toHaveLength(1);
      expect(granted[0]).toMatchObject({ bk_app_code: app, grant_type: 'grant', mcp_server: { id: server.id } });
      const row = panel.getByRole('row').filter({ hasText: app });
      await expect(row).toContainText('主动授权');
      await row.getByRole('button', { name: '删除', exact: true }).click();
      await expect(page.getByText('确认删除？', { exact: true })).toBeVisible();
      const confirmButton = page.getByRole('button', { name: /^(确定|确认)$/ }).filter({ visible: true });
      await expect(confirmButton).toHaveCount(1);
      const [deleted] = await Promise.all([
        page.waitForResponse(r => new URL(r.url()).pathname === `/backend${path}permissions/${granted[0].id}/` && r.request().method() === 'DELETE'),
        confirmButton.click(),
      ]);
      expect(deleted.status(), await deleted.text()).toBe(204);
      expect(unwrapApiResults(await query())).toEqual([]);
      await expect(row).toHaveCount(0);
      await page.reload();
      await page.getByText('已授权应用', { exact: true }).click();
      await page.locator('.auth').getByPlaceholder('请输入应用 ID', { exact: true }).fill(app);
      await expect(page.locator('.auth').getByText(/搜索结果为空|暂无数据/)).toBeVisible();
    } finally {
      if (server) {
        const path = `/gateways/${gatewayId}/mcp-servers/${server.id}/`;
        expect(unwrapApiData(await pageApiGet(page, path)).name).toBe(name);
        await pageApiPatch(page, `${path}status/`, { status: 0 });
        // Deleting this owned server cascades only its own permissions after an interrupted scenario.
        await pageApiDelete(page, path);
        const remaining = unwrapApiResults(await pageApiGet(page, `/gateways/${gatewayId}/mcp-servers/`, { keyword: name }));
        expect(remaining.some(item => item.id === server.id)).toBe(false);
      }
    }
  });
});
