// @generated from: test-bdd/cases/10-后端服务/01-后端服务管理.md
// @generated-date: 2026-03-31

const { test, expect } = require('../../runtime/bdd-test');
const {
  createTestName, defaultBackendConfig, getActiveDialog, getActiveSideslider, getGatewayId,
  getTableRowByText, listBackends, listStages, navigateToGatewayPage, pageApiDelete, pageApiGet,
  pageApiPost, unwrapApiData,
} = require('../../runtime/helpers');

test.describe('功能: 后端服务 - 后端服务管理', () => {
  test('场景: 创建后端服务', async ({ page }) => {
    await navigateToGatewayPage(page, getGatewayId(), '后端服务', '/backends');

    const gatewayId = getGatewayId();
    const name = createTestName('bdd-backend');
    await page.getByRole('button', { name: '新建', exact: true }).click();
    const form = getActiveSideslider(page);
    await form.getByPlaceholder(/请输入 1-20/).fill(name);
    await form.getByPlaceholder('格式如：host:port', { exact: true }).first().fill('httpbin.org');

    let createdBackend;
    try {
      const [created] = await Promise.all([
        page.waitForResponse(r => r.url().endsWith(`/gateways/${gatewayId}/backends/`) && r.request().method() === 'POST'),
        form.getByRole('button', { name: '确定', exact: true }).click(),
      ]);
      expect(created.status(), await created.text()).toBe(201);
      createdBackend = (await listBackends(page, gatewayId)).find(backend => backend.name === name);
      expect(createdBackend?.id, 'Created backend must be returned by the list API').toBeTruthy();
      await expect(form).toBeHidden();
      await expect(getTableRowByText(page, name)).toBeVisible();
    } finally {
      if (createdBackend) await pageApiDelete(page, `/gateways/${gatewayId}/backends/${createdBackend.id}/`);
    }
  });

  async function createUnusedBackend(page) {
    const gatewayId = getGatewayId();
    const name = createTestName('bdd-backend');
    const stages = await listStages(page, gatewayId);
    expect(stages.length).toBeGreaterThan(0);
    await pageApiPost(page, `/gateways/${gatewayId}/backends/`, {
      name, description: '', type: 'http',
      configs: stages.map(stage => ({ stage_id: stage.id, ...defaultBackendConfig() })),
    });
    const backend = (await listBackends(page, gatewayId)).find(item => item.name === name);
    expect(backend?.id).toBeTruthy();
    return backend;
  }

  test('场景: 编辑后端服务', async ({ page }) => {
    const gatewayId = getGatewayId();
    await page.goto('/');
    const backend = await createUnusedBackend(page);
    const endpoint = `/gateways/${gatewayId}/backends/${backend.id}/`;
    try {
      await navigateToGatewayPage(page, gatewayId, '后端服务', '/backend');
      const row = getTableRowByText(page, backend.name);
      await row.getByRole('button', { name: '编辑', exact: true }).click();
      const form = getActiveSideslider(page);
      const description = `BDD backend edit ${Date.now()}`;
      await form.getByPlaceholder('请输入描述', { exact: true }).fill(description);
      const [response] = await Promise.all([
        page.waitForResponse(r => r.url().endsWith(endpoint) && r.request().method() === 'PUT'),
        form.getByRole('button', { name: '确定', exact: true }).click(),
      ]);
      expect(response.status(), await response.text()).toBe(200);
      await expect(form).toBeHidden();
      expect(unwrapApiData(await pageApiGet(page, endpoint)).description).toBe(description);
    } finally {
      await pageApiDelete(page, endpoint);
    }
  });

  test('场景: 删除后端服务', async ({ page }) => {
    const gatewayId = getGatewayId();
    await page.goto('/');
    const backend = await createUnusedBackend(page);
    const endpoint = `/gateways/${gatewayId}/backends/${backend.id}/`;
    let deleted = false;
    try {
      await navigateToGatewayPage(page, gatewayId, '后端服务', '/backend');
      const row = getTableRowByText(page, backend.name);
      await row.getByRole('button', { name: '删除', exact: true }).click();
      const dialog = getActiveDialog(page);
      await expect(dialog).toContainText(backend.name);
      const [response] = await Promise.all([
        page.waitForResponse(r => r.url().endsWith(endpoint) && r.request().method() === 'DELETE'),
        dialog.getByRole('button', { name: '删除', exact: true }).click(),
      ]);
      expect(response.status(), await response.text()).toBe(204);
      deleted = true;
      await expect(row).toHaveCount(0);
      expect((await listBackends(page, gatewayId)).some(item => item.id === backend.id)).toBe(false);
    } finally {
      if (!deleted) await pageApiDelete(page, endpoint);
    }
  });

  test('场景: 查看服务列表', async ({ page }) => {
    const gatewayId = getGatewayId();
    await navigateToGatewayPage(page, gatewayId, '后端服务', '/backend');
    const search = page.getByPlaceholder('请输入服务名称', { exact: true });
    await search.fill('default');
    const row = getTableRowByText(page, 'default');
    await expect(row).toBeVisible();
    const keyword = `bdd-no-backend-${Date.now().toString(36)}`;
    const [response] = await Promise.all([
      page.waitForResponse(r => {
        const url = new URL(r.url());
        return url.pathname === `/backend/gateways/${gatewayId}/backends/` && url.searchParams.get('name') === keyword;
      }),
      search.fill(keyword),
    ]);
    expect(response.status(), await response.text()).toBe(200);
    expect((await response.json()).data.results).toEqual([]);
    await expect(row).toHaveCount(0);
    await expect(page.getByText(/^(搜索结果为空|暂无数据)$/)).toBeVisible();
  });
});
