// @generated from: test-bdd/cases/10-后端服务/02-环境隔离与引用保护.md
const { test, expect } = require('../../runtime/bdd-test');
const { getCreatedBackend } = require('../../runtime/test-data');
const {
  BASE_URL, createTestName, createTestIdentifier, createTestResource, cleanupResourcesByName,
  defaultBackendConfig, getActiveDialog, getActiveSideslider, getGatewayId,
  getTableRowByText, listBackends, listStages, navigateToGatewayPage,
  pageApiDelete, pageApiGet, pageApiPost, selectDropdownOption, unwrapApiData,
} = require('../../runtime/helpers');
const { createOwnedStage, disposeOwnedStage } = require('../../runtime/stage-fixture');
const backendPath = b => `/gateways/${getGatewayId()}/backends/${b.id}/`;

async function createBackend(page) {
  const name = createTestName('bdd-isolate', { maxLength: 20 });
  const stages = await listStages(page, getGatewayId());
  await pageApiPost(page, `/gateways/${getGatewayId()}/backends/`, {
    name, description: 'BDD isolated backend', type: 'http',
    configs: stages.map(s => ({ stage_id: s.id, ...defaultBackendConfig(`bdd-${s.id}.example.com`) })),
  });
  return getCreatedBackend(page, getGatewayId(), name);
}
async function openBackend(page, backend) {
  await navigateToGatewayPage(page, getGatewayId(), '后端服务');
  await getTableRowByText(page, backend.name).getByRole('button', { name: '编辑', exact: true }).click();
  const form = getActiveSideslider(page);
  await expect(form.getByPlaceholder(/请输入 1-20/)).toBeDisabled();
  return form;
}
const configState = c => ({ hosts: c.hosts, timeout: c.timeout, loadbalance: c.loadbalance });

test.describe('功能: 后端服务 - 环境隔离与引用保护', () => {
  test.setTimeout(120000);

  test('场景: 两环境地址和超时分别保存且重开不串值', async ({ page }) => {
    const stages = [];
    let backend;
    try {
      stages.push(await createOwnedStage(page));
      stages.push(await createOwnedStage(page));
      backend = await createBackend(page);
      const before = unwrapApiData(await pageApiGet(page, backendPath(backend)));
      const form = await openBackend(page, backend);
      const expected = [
        { stage: stages[0].stage, host: 'bdd-first.example.com', timeout: 17 },
        { stage: stages[1].stage, host: 'bdd-second.example.com', timeout: 43 },
      ];
      // Production maps backend-detail configs to stage forms in the same order.
      await expect(form.locator('.stage-config-form')).toHaveCount(before.configs.length);
      for (const item of expected) {
        const index = before.configs.findIndex(c => c.stage.id === item.stage.id);
        expect(before.configs.filter(c => c.stage.id === item.stage.id)).toHaveLength(1);
        const stageForm = form.locator('.stage-config-form').nth(index);
        await stageForm.getByPlaceholder('格式如：host:port', { exact: true }).fill(item.host);
        await stageForm.locator('.timeout-item input').fill(String(item.timeout));
      }
      const [response] = await Promise.all([
        page.waitForResponse(r => new URL(r.url()).pathname.endsWith(backendPath(backend)) && r.request().method() === 'PUT'),
        form.getByRole('button', { name: '确定', exact: true }).click(),
      ]);
      expect(response.ok(), await response.text()).toBe(true);
      const after = unwrapApiData(await pageApiGet(page, backendPath(backend)));
      expect(after.configs.map(c => c.stage.id).sort()).toEqual(before.configs.map(c => c.stage.id).sort());
      for (const previous of before.configs) {
        const persisted = after.configs.find(c => c.stage.id === previous.stage.id);
        const changed = expected.find(item => item.stage.id === previous.stage.id);
        if (changed) {
          expect(persisted.hosts).toEqual([{ scheme: 'http', host: changed.host, weight: 100 }]);
          expect(persisted.timeout).toBe(changed.timeout);
        } else {
          expect(configState(persisted), `Unedited environment ${previous.stage.name} must remain unchanged`).toEqual(configState(previous));
        }
      }
      const reopened = await openBackend(page, backend);
      for (const item of expected) {
        const index = after.configs.findIndex(c => c.stage.id === item.stage.id);
        const stageForm = reopened.locator('.stage-config-form').nth(index);
        await expect(stageForm.getByPlaceholder('格式如：host:port', { exact: true })).toHaveValue(item.host);
        await expect(stageForm.locator('.timeout-item input')).toHaveValue(String(item.timeout));
      }
    } finally {
      // The backend is unused; remove it before removing stage fixtures, in reverse creation order.
      try {
        if (backend) await pageApiDelete(page, backendPath(backend));
      } finally {
        try {
          await disposeOwnedStage(page, stages[1]);
        } finally {
          await disposeOwnedStage(page, stages[0]);
        }
      }
    }
  });

  test('场景: 引用后端禁止删除解除引用后恢复删除', async ({ page }) => {
    await navigateToGatewayPage(page, getGatewayId(), '后端服务');
    const resourceName = createTestIdentifier('bdd_backend_ref');
    let backend, deleted = false;
    try {
      backend = await createBackend(page);
      const resource = await createTestResource(page, getGatewayId(), { name: resourceName, backend });
      await navigateToGatewayPage(page, getGatewayId(), '后端服务');
      const row = getTableRowByText(page, backend.name);
      await expect(row.getByRole('button', { name: '删除', exact: true })).toBeDisabled();
      expect((await listBackends(page, getGatewayId())).find(b => b.id === backend.id).resource_count).toBeGreaterThan(0);
      const fallback = (await listBackends(page, getGatewayId())).find(b => b.name === 'default');
      expect(fallback, 'Only rebind this test resource to the setup default backend').toBeTruthy();
      await page.goto(`${BASE_URL.replace(/\/$/, '')}/${getGatewayId()}/resource/edit/${resource.id}`);
      expect(await selectDropdownOption(page, page.getByPlaceholder('请选择服务', { exact: true }), fallback.name)).toBe(true);
      const [saved] = await Promise.all([
        page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/resources/${resource.id}/`) && r.request().method() === 'PUT'),
        page.getByRole('button', { name: '提交', exact: true }).click(),
      ]);
      expect(saved.ok(), await saved.text()).toBe(true);
      expect(unwrapApiData(await pageApiGet(page, `/gateways/${getGatewayId()}/resources/${resource.id}/`)).backend.id).toBe(fallback.id);
      await navigateToGatewayPage(page, getGatewayId(), '后端服务');
      await expect(row.getByRole('button', { name: '删除', exact: true })).toBeEnabled();
      expect((await listBackends(page, getGatewayId())).find(b => b.id === backend.id).resource_count).toBe(0);
      await row.getByRole('button', { name: '删除', exact: true }).click();
      const dialog = getActiveDialog(page);
      await expect(dialog).toContainText(backend.name);
      const [response] = await Promise.all([
        page.waitForResponse(r => new URL(r.url()).pathname.endsWith(backendPath(backend)) && r.request().method() === 'DELETE'),
        dialog.getByRole('button', { name: '删除', exact: true }).click(),
      ]);
      expect(response.status(), await response.text()).toBe(204);
      deleted = true;
      await expect(row).toHaveCount(0);
      expect((await listBackends(page, getGatewayId())).some(b => b.id === backend.id)).toBe(false);
    } finally {
      try {
        await cleanupResourcesByName(page, getGatewayId(), resourceName);
      } finally {
        if (backend && !deleted) await pageApiDelete(page, backendPath(backend));
      }
    }
  });

  test('场景: 非法后端地址阻止更新并保留原配置', async ({ page }) => {
    await navigateToGatewayPage(page, getGatewayId(), '后端服务');
    let backend;
    try {
      backend = await createBackend(page);
      const before = unwrapApiData(await pageApiGet(page, backendPath(backend)));
      const form = await openBackend(page, backend);
      await form.getByPlaceholder('格式如：host:port', { exact: true }).first().fill('http://invalid.example.com/path');
      const writes = [];
      const observe = r => { if (r.method() === 'PUT' && new URL(r.url()).pathname.endsWith(backendPath(backend))) writes.push(r); };
      page.on('request', observe);
      try {
        await form.getByRole('button', { name: '确定', exact: true }).click();
        await expect(form.getByText('请输入合法Host，如：example.com', { exact: true })).toBeVisible();
        await expect(form).toBeVisible();
        expect(writes).toHaveLength(0);
        const after = unwrapApiData(await pageApiGet(page, backendPath(backend)));
        expect(after.configs.map(configState)).toEqual(before.configs.map(configState));
        expect(after.description).toBe(before.description);
      } finally { page.off('request', observe); }
    } finally { if (backend) await pageApiDelete(page, backendPath(backend)); }
  });
});
