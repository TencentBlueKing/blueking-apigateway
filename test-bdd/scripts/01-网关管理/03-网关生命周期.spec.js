// @generated from: test-bdd/cases/01-网关管理/03-网关生命周期.md
// @generated-date: 2026-03-31

const { test, expect } = require('../../runtime/bdd-test');
const {
  createTestName,
  getActiveDialog,
  getGatewayListItemByText,
  getGatewaySearchInput,
  pageApiDelete,
  pageApiGet,
  pageApiPost,
  pageApiPut,
  unwrapApiData,
  waitForGatewayHomeReady,
} = require("../../runtime/helpers");

async function createLifecycleGateway(page) {
  const gatewayName = createTestName('test-gwlc');
  const gateway = unwrapApiData(await pageApiPost(page, '/gateways/', {
    name: gatewayName,
    description: 'Auto-created by BDD lifecycle test',
    maintainers: ['admin'],
    is_public: false,
    gateway_type: 0,
    tenant_mode: 'single',
    tenant_id: 'default',
  }));

  if (!gateway?.id) {
    throw new Error(`Failed to create lifecycle gateway ${gatewayName}: ${JSON.stringify(gateway)}`);
  }

  return { id: String(gateway.id), name: gatewayName };
}

async function cleanupLifecycleGateway(page, gateway) {
  if (!gateway?.id) {
    return;
  }

  await pageApiPut(page, `/gateways/${gateway.id}/status/`, { status: 0 }, { allowFailure: true });
  await pageApiDelete(page, `/gateways/${gateway.id}/`, null, { allowFailure: true });
}

async function findGatewayHomeRow(page, gatewayName) {
  await waitForGatewayHomeReady(page);

  await getGatewaySearchInput(page).fill(gatewayName);

  const gatewayRow = getGatewayListItemByText(page, gatewayName);
  await expect(gatewayRow).toBeVisible({ timeout: 10000 });
  return gatewayRow;
}

async function waitForGatewayOperationIdle(page, gatewayId, timeout = 90000) {
  const startedAt = Date.now();

  while (Date.now() - startedAt < timeout) {
    const response = await pageApiGet(page, `/gateways/${gatewayId}/releasing-status/`, null, { allowFailure: true });
    const status = response.ok ? unwrapApiData(response) : null;
    if (status && !Boolean(status.is_releasing)) {
      return;
    }

    await page.waitForTimeout(2000);
  }

  throw new Error(`Gateway ${gatewayId} is still releasing after ${timeout}ms`);
}

async function changeGatewayStatusByApi(page, gatewayId, status) {
  await pageApiPut(page, `/gateways/${gatewayId}/status/`, { status });
}

async function waitForGatewayStatus(page, gatewayId, expectedStatus, timeout = 90000) {
  const startedAt = Date.now();

  while (Date.now() - startedAt < timeout) {
    const response = await pageApiGet(page, `/gateways/${gatewayId}/`, null, { allowFailure: true });
    const detail = response.ok ? unwrapApiData(response) : null;
    if (detail?.status === expectedStatus) {
      return;
    }

    await page.waitForTimeout(2000);
  }

  throw new Error(`Gateway ${gatewayId} did not reach status ${expectedStatus} after ${timeout}ms`);
}

async function deleteGatewayFromHomeRow(page, gatewayRow, gateway) {
  await gatewayRow.getByRole('button', { name: '删除网关', exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`/${gateway.id}/basic-info$`));
  await page.locator('.header-info-button .icon-deprecated').click();
  await page.locator('.bk-dropdown-item:visible').filter({ hasText: /^\s*删除\s*$/ }).click();

  const dialog = getActiveDialog(page);
  await expect(dialog).toContainText(`确认删除网关【${gateway.name}】`);
  await dialog.getByRole('textbox').fill(gateway.name);
  const [response] = await Promise.all([
    page.waitForResponse(r => r.url().endsWith(`/gateways/${gateway.id}/`) && r.request().method() === 'DELETE'),
    dialog.getByRole('button', { name: '确定', exact: true }).click(),
  ]);
  expect(response.status(), await response.text()).toBe(204);
  await expect(dialog).toBeHidden();
}


test.describe('功能: 网关管理 - 网关生命周期', () => {
  test.setTimeout(120000);

  test.beforeEach(async ({ page }) => {
    await waitForGatewayHomeReady(page);
  });

  test('场景: 停用网关', async ({ page }) => {
    const gateway = await createLifecycleGateway(page);

    try {
      await changeGatewayStatusByApi(page, gateway.id, 0);
      await waitForGatewayOperationIdle(page, gateway.id);
      await waitForGatewayStatus(page, gateway.id, 0);
      const gatewayRow = await findGatewayHomeRow(page, gateway.name);

      const deleteBtn = gatewayRow.locator('button, .bk-button').filter({ hasText: /删除网关|删除/ }).first();

      await expect(deleteBtn).toBeEnabled({ timeout: 10000 });
      await expect(gatewayRow).toContainText(/已停用/);
    } finally {
      await cleanupLifecycleGateway(page, gateway);
    }
  });

  test('场景: 删除网关', async ({ page }) => {
    const gateway = await createLifecycleGateway(page);
    let deleted = false;

    try {
      await changeGatewayStatusByApi(page, gateway.id, 0);
      await waitForGatewayOperationIdle(page, gateway.id);
      await waitForGatewayStatus(page, gateway.id, 0);
      const gatewayRow = await findGatewayHomeRow(page, gateway.name);
      await deleteGatewayFromHomeRow(page, gatewayRow, gateway);
      deleted = true;

      await waitForGatewayHomeReady(page);
      const [searched] = await Promise.all([
        page.waitForResponse(r => {
          const url = new URL(r.url());
          return url.pathname === '/backend/gateways/' && url.searchParams.get('keyword') === gateway.name;
        }),
        getGatewaySearchInput(page).fill(gateway.name),
      ]);
      expect(searched.status()).toBe(200);
      expect((await searched.json()).data.results.some(row => String(row.id) === gateway.id)).toBe(false);

      await expect(getGatewayListItemByText(page, gateway.name)).toHaveCount(0);
    } finally {
      if (!deleted) {
        await cleanupLifecycleGateway(page, gateway);
      }
    }
  });
});
