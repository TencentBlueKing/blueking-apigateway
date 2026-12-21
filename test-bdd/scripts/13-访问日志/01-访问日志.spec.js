// @generated from: test-bdd/cases/13-访问日志/01-访问日志.md
const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, getFeatureFlags, getGatewayId } = require('../../runtime/helpers');

function logsResponse(page, query) {
  return page.waitForResponse((response) => {
    const url = new URL(response.url());
    return response.request().method() === 'GET'
      && url.pathname === `/backend/gateways/${getGatewayId()}/logs/`
      && (query === undefined || url.searchParams.get('query') === query);
  });
}

async function checkList(page, response) {
  expect(response.status()).toBe(200);
  const { data } = await response.json();
  expect(Array.isArray(data.results)).toBe(true);
  expect(data.count).toBeGreaterThanOrEqual(data.results.length);
  const content = page.locator('.access-log-wrapper');
  await expect(content.getByText('日志详情', { exact: true })).toBeVisible();
  if (data.results.length) {
    expect(data.results[0].request_id).toBeTruthy();
    await expect(content.getByText(data.results[0].request_id, { exact: true }).first()).toBeVisible();
  } else {
    await expect(content.getByText(/暂无数据|搜索结果为空/).last()).toBeVisible();
  }
  return data;
}

test.describe('功能: 访问日志 - 流水日志查看', () => {
  test.beforeEach(async ({ page }) => {
    test.skip(!(await getFeatureFlags(page)).ENABLE_RUN_DATA, 'ENABLE_RUN_DATA 未启用');
    const pending = logsResponse(page);
    await page.goto(`${BASE_URL.replace(/\/$/, '')}/${getGatewayId()}/log`);
    await expect(page).toHaveURL(new RegExp(`/${getGatewayId()}/log$`));
    await checkList(page, await pending);
  });

  test('场景: 查看访问日志', async ({ page }) => {
    await page.locator('.access-log-wrapper .bk-date-picker').click();
    await page.getByText('最近 1 小时', { exact: true }).click();
    const pending = logsResponse(page);
    await page.getByRole('button', { name: '确定', exact: true }).click();
    const response = await pending;
    const params = new URL(response.url()).searchParams;
    expect(Number(params.get('time_start'))).toBeGreaterThan(0);
    expect(Number(params.get('time_end')) - Number(params.get('time_start'))).toBe(3600);
    await checkList(page, response);
  });

  test('场景: 日志搜索与筛选', async ({ page }) => {
    const query = `request_id: bdd-no-such-request-${Date.now()}`;
    const input = page.getByPlaceholder('请输入查询语句', { exact: true });
    await input.fill(query);
    const pending = logsResponse(page, query);
    await input.press('Enter');
    const data = await checkList(page, await pending);
    expect(data.results).toEqual([]);
    expect(data.count).toBe(0);
    await expect(input).toHaveValue(query);
  });
});
