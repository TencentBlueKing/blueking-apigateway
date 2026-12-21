// @generated from: test-bdd/cases/08-环境变量管理/01-环境变量管理.md
const { test, expect } = require('../../runtime/bdd-test');
const { pageApiGet, pageApiPut, unwrapApiData, getActiveDialog } = require('../../runtime/helpers');
const { createOwnedStage, disposeOwnedStage, openOwnedStage, stagePath } = require('../../runtime/stage-fixture');

async function save(page, fixture, vars) {
  await page.getByRole('button', { name: '保存', exact: true }).click();
  const dialog = getActiveDialog(page);
  await expect(dialog).toContainText('确认修改变量配置');
  const [response] = await Promise.all([
    page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`${stagePath(fixture)}vars/`) && r.request().method() === 'PUT'),
    dialog.getByRole('button', { name: '确认修改', exact: true }).click(),
  ]);
  expect(response.ok(), await response.text()).toBe(true);
  expect(unwrapApiData(await pageApiGet(page, `${stagePath(fixture)}vars/`)).vars).toEqual(vars);
  await openOwnedStage(page, fixture, '变量管理');
  for (const [name, value] of Object.entries(vars)) {
    await expect(page.locator('.variable-table').getByRole('row').filter({ hasText: name })).toContainText(value);
  }
}

async function fillRow(page, row, name, value) {
  await row.locator('input').first().fill(name);
  await row.locator('td').nth(1).click();
  await row.locator('input').last().fill(value);
}

test.describe('功能: 环境变量管理 - 环境变量管理', () => {
  test.setTimeout(120000);
  let fixture;
  test.beforeEach(async ({ page }) => { fixture = undefined; fixture = await createOwnedStage(page); });
  test.afterEach(async ({ page }) => { await disposeOwnedStage(page, fixture); });

  test('场景: 创建环境变量', async ({ page }) => {
    await openOwnedStage(page, fixture, '变量管理');
    await page.locator('.title-edit .icon-ag-edit-line').click();
    await fillRow(page, page.locator('.variable-table tbody tr').first(), 'bdd_var', 'created_value');
    await save(page, fixture, { bdd_var: 'created_value' });
  });

  test('场景: 编辑环境变量', async ({ page }) => {
    await pageApiPut(page, `${stagePath(fixture)}vars/`, { vars: { bdd_var: 'original_value' } });
    await openOwnedStage(page, fixture, '变量管理');
    await page.locator('.title-edit .icon-ag-edit-line').click();
    await fillRow(page, page.locator('.variable-table tbody tr').first(), 'bdd_var', 'updated_value');
    await save(page, fixture, { bdd_var: 'updated_value' });
  });

  test('场景: 重复变量名阻止保存且不覆盖原值', async ({ page }) => {
    await pageApiPut(page, `${stagePath(fixture)}vars/`, { vars: { bdd_var: 'original_value' } });
    await openOwnedStage(page, fixture, '变量管理');
    await page.locator('.title-edit .icon-ag-edit-line').click();
    await page.locator('.variable-table tbody tr').first().locator('.icon-ag-plus-circle-shape').click();
    await fillRow(page, page.locator('.variable-table tbody tr').nth(1), 'bdd_var', 'duplicate_value');
    const writes = [];
    const observe = r => { if (r.method() === 'PUT' && new URL(r.url()).pathname.endsWith(`${stagePath(fixture)}vars/`)) writes.push(r); };
    page.on('request', observe);
    try {
      await page.getByRole('button', { name: '保存', exact: true }).click();
      await expect(page.locator('.variable-table .bk-form-error').first()).toBeAttached();
      await expect(page.getByText('确认修改变量配置？', { exact: true })).toHaveCount(0);
      expect(writes).toHaveLength(0);
      expect(unwrapApiData(await pageApiGet(page, `${stagePath(fixture)}vars/`)).vars).toEqual({ bdd_var: 'original_value' });
    } finally { page.off('request', observe); }
  });
});
