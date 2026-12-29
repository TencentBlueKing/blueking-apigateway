// @generated from: test-bdd/cases/02-资源配置/03-资源列表操作.md
const { test, expect } = require('../../runtime/bdd-test');
const {
  createTestName, createTestResource, getActiveDialog, getGatewayId, getTableRowByText,
  navigateToGatewayPage, pageApiDelete, pageApiGet, pageApiPost, unwrapApiData,
} = require('../../runtime/helpers');

async function listResourcesByNames(page, names) {
  const path = `/gateways/${getGatewayId()}/resources/`;
  const data = unwrapApiData(await pageApiGet(page, path, { limit: 500 }));
  expect(data.results).toEqual(expect.any(Array));
  expect(data.count).toBe(data.results.length);
  return data.results.filter(item => names.includes(item.name));
}

async function withPair(page, run, labelIds = []) {
  const id = getGatewayId();
  const prefix = `batch_op_${Date.now().toString(36)}`;
  const names = [`${prefix}_1`, `${prefix}_2`];
  try {
    const first = await createTestResource(page, id, { name: names[0], label_ids: labelIds });
    const second = await createTestResource(page, id, { name: names[1] });
    await page.reload();
    for (const name of names) await expect(getTableRowByText(page, name)).toBeVisible();
    await run(first, second, prefix);
  } finally {
    for (const resource of await listResourcesByNames(page, names)) {
      await pageApiDelete(page, `/gateways/${id}/resources/${resource.id}/`);
    }
  }
}

async function verifyFilter(page, params, apply, names) {
  const [response] = await Promise.all([
    page.waitForResponse(r => {
      const url = new URL(r.url());
      return url.pathname === `/backend/gateways/${getGatewayId()}/resources/`
        && Object.entries(params).every(([key, value]) => url.searchParams.get(key) === String(value));
    }),
    apply(),
  ]);
  expect(response.status()).toBe(200);
  const { count, results } = (await response.json()).data;
  expect(count).toBe(names.length);
  expect(results.map(row => row.name).sort()).toEqual([...names].sort());
  for (const name of names) await expect(getTableRowByText(page, name)).toBeVisible();
}

async function searchResources(page, keyword, names) {
  await page.locator('.content-view .bk-search-select:visible').first().click();
  await page.keyboard.type(keyword);
  await verifyFilter(page, { keyword }, () => page.keyboard.press('Enter'), names);
}

async function selectRowsByNames(page, names) {
  for (const name of names) {
    const checkbox = getTableRowByText(page, name).locator('input[type=checkbox]');
    await getTableRowByText(page, name).locator('.custom-ag-table-checkbox').click();
    await expect(checkbox).toBeChecked();
  }
}

test.describe('功能: 资源配置 - 资源列表操作', () => {
  test.beforeEach(async ({ page }) => {
    await navigateToGatewayPage(page, getGatewayId(), '资源配置', '/resource/setting');
  });

  test('场景: 搜索资源', async ({ page }) => {
    await withPair(page, async (first, second) => {
      await searchResources(page, first.name, [first.name]);
      await expect(getTableRowByText(page, second.name)).toHaveCount(0);
      await page.reload();
      await expect(getTableRowByText(page, first.name)).toBeVisible();
      await expect(getTableRowByText(page, second.name)).toHaveCount(0);
      await expect(page).toHaveURL(url => url.searchParams.get('keyword') === first.name);
    });
  });

  test('场景: 资源路径和方法组合筛选无匹配结果', async ({ page }) => {
    await withPair(page, async first => {
      const url = new URL(page.url());
      url.search = '';
      url.searchParams.set('path', first.path);
      url.searchParams.set('method', 'POST');
      await verifyFilter(page, Object.fromEntries(url.searchParams), () => page.goto(url.href), []);
      await expect(page.getByText('搜索结果为空', { exact: true }).first()).toBeVisible();
      url.searchParams.set('method', 'GET');
      await verifyFilter(page, Object.fromEntries(url.searchParams), () => page.goto(url.href), [first.name]);
    });
  });

  test('场景: 标签筛选', async ({ page }) => {
    const path = `/gateways/${getGatewayId()}/labels/`;
    const label = unwrapApiData(await pageApiPost(page, path, { name: createTestName('bdd-label') }));
    expect(label.id).toBeTruthy();
    try {
      await withPair(page, async (first, second) => {
        await page.locator('th[data-colkey="label_ids"]:visible .t-table__filter-icon').first().click();
        const popup = page.locator('.t-table__filter-pop-content:visible');
        await popup.getByText(label.name, { exact: true }).click();
        await verifyFilter(page, { label_ids: label.id },
          () => popup.locator('.t-table__filter--bottom-buttons .t-button--theme-primary').click(), [first.name]);
        await expect(getTableRowByText(page, second.name)).toHaveCount(0);
        await page.reload();
        await expect(getTableRowByText(page, second.name)).toBeVisible();
      }, [label.id]);
    } finally {
      await pageApiDelete(page, `${path}${label.id}/`);
    }
  });

  test('场景: 批量操作', async ({ page }) => {
    await withPair(page, async (first, second, prefix) => {
      const createdNames = [first.name, second.name];
      // 不勾选资源时，批量编辑按钮应保持不可点击。
      const batchBtn = page.locator('button, .bk-button').filter({ hasText: /批量/ }).first();
      await expect(batchBtn).toBeVisible({ timeout: 10000 });
      await batchBtn.click();

      const batchEditBtn = page.locator('button, .bk-button').filter({ hasText: /^编辑资源$/ }).first();
      await expect(batchEditBtn).toBeDisabled({ timeout: 10000 });

      await searchResources(page, prefix, createdNames);
      await selectRowsByNames(page, createdNames);
      await batchEditBtn.click();
      const editDialog = getActiveDialog(page);
      await editDialog.getByText('是否公开', { exact: true }).click();
      const [edited] = await Promise.all([
        page.waitForResponse(r => r.url().endsWith('/resources/batch/') && r.request().method() === 'PUT'),
        editDialog.getByRole('button', { name: /^(确定|确认)$/ }).click(),
      ]);
      expect(edited.ok()).toBe(true);
      await expect(editDialog).toBeHidden();
      for (const resource of [first, second]) {
        const detail = unwrapApiData(await pageApiGet(page, `/gateways/${getGatewayId()}/resources/${resource.id}/`));
        expect(detail).toMatchObject({ name: resource.name, is_public: false, allow_apply_permission: false });
      }
      await expect(batchEditBtn).toBeDisabled();
      await selectRowsByNames(page, createdNames);
      await page.getByRole('button', { name: '删除资源', exact: true }).click();
      const deleteDialog = getActiveDialog(page);
      await expect(deleteDialog).toBeVisible({ timeout: 5000 });
      await expect(deleteDialog).toContainText(first.path);
      const [deleted] = await Promise.all([
        page.waitForResponse(r => r.url().endsWith('/resources/batch/') && r.request().method() === 'DELETE'),
        deleteDialog.getByRole('button', { name: '删除', exact: true }).click(),
      ]);
      expect(deleted.status(), await deleted.text()).toBe(204);

      const remainingRows = await listResourcesByNames(page, createdNames);
      expect(remainingRows).toHaveLength(0);
      const table = page.locator('.primary-table-wrapper:visible');
      await expect(table.getByText('搜索结果为空', { exact: true })).toBeVisible();
      for (const name of createdNames) await expect(table.getByRole('row').filter({ hasText: name })).toHaveCount(0);
    });
  });
});
