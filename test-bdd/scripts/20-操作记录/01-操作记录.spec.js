// @generated from: test-bdd/cases/20-操作记录/01-操作记录.md
const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, getGatewayId } = require('../../runtime/helpers');

function auditResponse(page, keyword) {
  return page.waitForResponse((response) => {
    const url = new URL(response.url());
    return response.request().method() === 'GET'
      && url.pathname === `/backend/gateways/${getGatewayId()}/audits/logs/`
      && (keyword === undefined || url.searchParams.get('keyword') === keyword);
  });
}

async function checkList(page, response) {
  expect(response.status()).toBe(200);
  const { data } = await response.json();
  expect(Array.isArray(data.results)).toBe(true);
  const content = page.locator('.audit-log-content');
  await expect(content.getByText('操作时间', { exact: true })).toBeVisible();
  if (data.results.length) {
    await expect(content.getByText(data.results[0].op_object || '--', { exact: true }).first()).toBeVisible();
  } else {
    expect(data.count).toBe(0);
    await expect(content.getByText(/暂无数据|搜索结果为空/)).toBeVisible();
  }
  return data;
}

test.describe('功能: 操作记录 - 操作审计记录', () => {
  test.beforeEach(async ({ page }) => {
    const pending = auditResponse(page);
    await page.goto(`${BASE_URL.replace(/\/$/, '')}/${getGatewayId()}/audit`);
    await expect(page).toHaveURL(new RegExp(`/${getGatewayId()}/audit$`));
    await checkList(page, await pending);
  });

  test('场景: 查看操作记录', async ({ page }) => {
    await page.locator('.audit-log-content .bk-date-picker').click();
    await page.getByText('最近 1 小时', { exact: true }).click();
    const pending = auditResponse(page);
    await page.getByRole('button', { name: '确定', exact: true }).click();
    const response = await pending;
    const params = new URL(response.url()).searchParams;
    const start = Number(params.get('time_start'));
    const end = Number(params.get('time_end'));
    expect(start).toBeGreaterThan(0);
    expect(end - start).toBe(3600);
    const data = await checkList(page, response);
    for (const record of data.results) {
      expect(record.op_time).toBeTruthy();
    }
  });

  test('场景: 记录筛选', async ({ page }) => {
    const keyword = `bdd-no-such-audit-${Date.now()}`;
    await page.locator('.audit-log-search').click();
    await page.getByText('模糊查询', { exact: true }).click();
    await page.keyboard.type(keyword);
    const pending = auditResponse(page, keyword);
    await page.keyboard.press('Enter');
    const data = await checkList(page, await pending);
    expect(data.results).toEqual([]);
    expect(data.count).toBe(0);
    await expect(page.locator('.audit-log-search')).toContainText(keyword);
  });
});
