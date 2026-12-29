// @generated from: test-bdd/cases/27-告警策略/02-告警记录观察.md
const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, getFeatureFlags, getGatewayId, selectDropdownOption } = require('../../runtime/helpers');

function historyResponse(page, status) {
  return page.waitForResponse((response) => {
    const url = new URL(response.url());
    return response.request().method() === 'GET'
      && url.pathname === `/backend/gateways/${getGatewayId()}/monitors/alarm/records/`
      && (status === undefined || url.searchParams.get('status') === status);
  });
}

async function checkHistory(page, response) {
  expect(response.status()).toBe(200);
  const { data } = await response.json();
  expect(Array.isArray(data.results)).toBe(true);
  await expect(page.getByText('告警ID', { exact: true })).toBeVisible();
  if (data.results.length) {
    await expect(page.getByText(String(data.results[0].id), { exact: true }).first()).toBeVisible();
  } else {
    expect(data.count).toBe(0);
    await expect(page.getByText(/暂无数据|搜索结果为空/)).toBeVisible();
  }
  return data;
}

test.describe('功能: 告警策略 - 告警记录观察', () => {
  test.beforeEach(async ({ page }) => {
    test.skip(!(await getFeatureFlags(page)).ENABLE_MONITOR, 'ENABLE_MONITOR 未启用');
  });

  test('场景: 观察告警记录列表', async ({ page }) => {
    const pending = historyResponse(page);
    await page.goto(`${BASE_URL.replace(/\/$/, '')}/${getGatewayId()}/monitor/alarm-history`);
    await expect(page).toHaveURL(new RegExp(`/${getGatewayId()}/monitor/alarm-history$`));
    await checkHistory(page, await pending);
    const filtered = historyResponse(page, 'success');
    expect(await selectDropdownOption(page, page.locator('.header .bk-select').nth(1), '告警成功')).toBe(true);
    const data = await checkHistory(page, await filtered);
    for (const record of data.results) expect(record.status).toBe('success');
  });

  test('场景: 查看真实告警详情', async ({ page }) => {
    const pending = historyResponse(page);
    await page.goto(`${BASE_URL.replace(/\/$/, '')}/${getGatewayId()}/monitor/alarm-history`);
    const data = await checkHistory(page, await pending);
    test.skip(!data.results.length, '本轮网关没有真实告警，不制造告警或声称详情已覆盖');
    const record = data.results[0];
    await page.getByText(String(record.id), { exact: true }).first().click();
    const detail = page.locator('.alarm-history-slider:visible');
    await expect(detail.getByText(String(record.id), { exact: true })).toBeVisible();
    await expect(detail.locator('.message')).toContainText(record.message || '--');
    for (const name of record.alarm_strategy_names) await expect(detail).toContainText(name);
  });
});
