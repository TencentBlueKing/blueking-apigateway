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
  await openVariables(page, fixture);
  for (const [name, value] of Object.entries(vars)) {
    await expect(page.locator('.variable-table').getByRole('row').filter({ hasText: name })).toContainText(value);
  }
}

async function openVariables(page, fixture) {
  // The initial vars response replaces the rows, including any edit started too early.
  const [response] = await Promise.all([
    page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`${stagePath(fixture)}vars/`) && r.request().method() === 'GET'),
    openOwnedStage(page, fixture, '变量管理'),
  ]);
  expect(response.ok(), await response.text()).toBe(true);
}

async function fillRow(row, name, value) {
  await row.locator('input').first().fill(name);
  await row.locator('td').nth(1).locator('input').fill(value);
}

async function editValue(page, original, updated) {
  await page.locator('.title-edit .icon-ag-edit-line').click();
  const row = page.locator('.variable-table tbody tr').first();
  // Leaving the initially focused name cell validates and closes the entire row.
  const name = row.locator('input').first();
  await expect(name).toHaveValue('bdd_var');
  await name.press('Enter');
  const cell = row.locator('td').nth(1);
  await cell.getByText(original, { exact: true }).click();
  await cell.locator('input').fill(updated);
  await cell.locator('input').press('Enter');
  await expect(cell).toHaveText(updated);
}

test.describe('功能: 环境变量管理 - 环境变量管理', () => {
  test.setTimeout(120000);
  let fixture;
  test.beforeEach(async ({ page }) => { fixture = undefined; fixture = await createOwnedStage(page); });
  test.afterEach(async ({ page }) => { await disposeOwnedStage(page, fixture); });

  test('场景: 创建环境变量', async ({ page }) => {
    await openVariables(page, fixture);
    await page.locator('.title-edit .icon-ag-edit-line').click();
    await fillRow(page.locator('.variable-table tbody tr').first(), 'bdd_var', 'created_value');
    await save(page, fixture, { bdd_var: 'created_value' });
  });

  test('场景: 编辑环境变量', async ({ page }) => {
    await pageApiPut(page, `${stagePath(fixture)}vars/`, { vars: { bdd_var: 'original_value' } });
    await openVariables(page, fixture);
    await editValue(page, 'original_value', 'updated_value');
    await save(page, fixture, { bdd_var: 'updated_value' });
  });

  test.describe('重复变量校验', () => {
    test.use({ expectedPageErrors: ['变量名不可重复'] });
    test('场景: 重复变量名阻止保存且不覆盖原值', async ({ page }) => {
      await pageApiPut(page, `${stagePath(fixture)}vars/`, { vars: { bdd_var: 'original_value' } });
      await openVariables(page, fixture);
      await page.locator('.title-edit .icon-ag-edit-line').click();
      await page.locator('.variable-table tbody tr').first().locator('.icon-ag-plus-circle-shape').click();
      await fillRow(page.locator('.variable-table tbody tr').nth(1), 'bdd_var', 'duplicate_value');
      const writes = [];
      const observe = r => { if (r.method() === 'PUT' && new URL(r.url()).pathname.endsWith(`${stagePath(fixture)}vars/`)) writes.push(r); };
      page.on('request', observe);
      try {
        await page.getByRole('button', { name: '保存', exact: true }).click();
        const duplicate = page.locator('.variable-table tbody tr').nth(1);
        await expect(duplicate.locator('td').first().locator('.bk-form-item.is-error')).toBeVisible();
        await expect(page.getByText('确认修改变量配置？', { exact: true })).toHaveCount(0);
        expect(writes).toHaveLength(0);
        expect(unwrapApiData(await pageApiGet(page, `${stagePath(fixture)}vars/`)).vars).toEqual({ bdd_var: 'original_value' });
      } finally { page.off('request', observe); }
    });
  });

  test('场景: 两环境同名变量切换和修改互不覆盖', async ({ page }) => {
    let second;
    try {
      second = await createOwnedStage(page);
      await pageApiPut(page, `${stagePath(fixture)}vars/`, { vars: { bdd_var: 'first_original' } });
      await pageApiPut(page, `${stagePath(second)}vars/`, { vars: { bdd_var: 'second_original' } });
      await openVariables(page, fixture);
      await expect(page.locator('.variable-table')).toContainText('first_original');
      await editValue(page, 'first_original', 'first_updated');
      await save(page, fixture, { bdd_var: 'first_updated' });
      // Switch in the same mounted overview; a full navigation would hide stale-state bugs.
      const secondTab = page.locator('.stage-list .stage-item').filter({ hasText: second.stage.name });
      await secondTab.click();
      await expect(secondTab).toHaveClass(/active/);
      await expect(page.locator('.variable-table')).toContainText('second_original');
      await expect(page.locator('.variable-table')).not.toContainText('first_updated');
      await editValue(page, 'second_original', 'second_updated');
      await save(page, second, { bdd_var: 'second_updated' });
      const firstTab = page.locator('.stage-list .stage-item').filter({ hasText: fixture.stage.name });
      await firstTab.click();
      await expect(firstTab).toHaveClass(/active/);
      await expect(page.locator('.variable-table')).toContainText('first_updated');
      await expect(page.locator('.variable-table')).not.toContainText('second_updated');
      expect(unwrapApiData(await pageApiGet(page, `${stagePath(fixture)}vars/`)).vars).toEqual({ bdd_var: 'first_updated' });
      expect(unwrapApiData(await pageApiGet(page, `${stagePath(second)}vars/`)).vars).toEqual({ bdd_var: 'second_updated' });
    } finally {
      // second.shared includes fixture: remove the most recently created stage first.
      await disposeOwnedStage(page, second);
    }
  });

});
