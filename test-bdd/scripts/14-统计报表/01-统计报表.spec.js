// @generated from: test-bdd/cases/14-统计报表/01-统计报表.md
const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, getFeatureFlags, getGatewayId, listStages, pageApiGet } = require('../../runtime/helpers');

function metricResponse(page, query, metric, dimension) {
  return page.waitForResponse((response) => {
    const url = new URL(response.url());
    return response.request().method() === 'GET'
      && url.pathname === `/backend/gateways/${getGatewayId()}/metrics/${query}/`
      && url.searchParams.get('metrics') === metric
      && (!dimension || url.searchParams.get('time_dimension') === dimension);
  });
}

async function checkSummary(page, response) {
  expect(response.status()).toBe(200);
  const { data } = await response.json();
  expect(Array.isArray(data.series)).toBe(true);
  const params = new URL(response.url()).searchParams;
  expect(Number(params.get('stage_id'))).toBeGreaterThan(0);
  expect(Number(params.get('time_end'))).toBeGreaterThan(Number(params.get('time_start')));
  const metric = params.get('metrics');
  const chart = page.locator(`#${metric}`);
  if (data.series[0]?.datapoints?.length) {
    await expect(chart).toBeVisible();
    await expect(chart.locator('canvas, svg').first()).toBeVisible();
  } else {
    await expect(chart).toBeHidden();
    await expect(page.locator('.chart-wrapper').filter({ has: chart }).locator('.chart-empty')).toContainText(/暂无数据|搜索结果为空/);
  }
  return params;
}

async function openReport(page) {
  const pending = metricResponse(page, 'query-summary', 'requests_total');
  await page.goto(`${BASE_URL.replace(/\/$/, '')}/${getGatewayId()}/report`);
  await expect(page).toHaveURL(new RegExp(`/${getGatewayId()}/report$`));
  return checkSummary(page, await pending);
}

test.describe('功能: 统计报表 - 运行数据统计', () => {
  test.beforeEach(async ({ page }) => {
    const flags = await getFeatureFlags(page);
    test.skip(!flags.ENABLE_RUN_DATA || !flags.ENABLE_RUN_DATA_METRICS, '运行数据或指标功能未启用');
  });

  test('场景: 查看统计图表', async ({ page }) => {
    await openReport(page);
    const pending = metricResponse(page, 'query-summary', 'requests_total', 'week');
    await page.getByText('按周', { exact: true }).click();
    await checkSummary(page, await pending);
    await expect(page.getByText('数据按 UTC 自然日统计', { exact: true })).toBeVisible();
  });

  test('场景: 时间范围切换', async ({ page }) => {
    const before = await openReport(page);
    const pending = metricResponse(page, 'query-summary', 'requests_total');
    await page.locator('.date-choose').click();
    await page.getByText('近 7 天', { exact: true }).click();
    const after = await checkSummary(page, await pending);
    expect(after.get('time_start')).not.toBe(before.get('time_start'));
    // 报表按 UTC 日桶对齐，最近七天会覆盖七至八个自然日。
    const duration = Number(after.get('time_end')) - Number(after.get('time_start'));
    expect(duration).toBeGreaterThanOrEqual(7 * 86400 - 1);
    expect(duration).toBeLessThanOrEqual(8 * 86400);
  });

  test('场景: 查看运行数据仪表盘', async ({ page }) => {
    const totalPending = metricResponse(page, 'query-instant', 'requests_total');
    const healthPending = metricResponse(page, 'query-instant', 'health_rate');
    const rangePending = metricResponse(page, 'query-range', 'requests');
    await page.goto(`${BASE_URL.replace(/\/$/, '')}/${getGatewayId()}/dashboard`);
    for (const [pending, title, suffix] of [[totalPending, '总请求数', ''], [healthPending, '健康率', '%']]) {
      const response = await pending;
      expect(response.status()).toBe(200);
      const { data } = await response.json();
      expect(data).toHaveProperty('instant');
      const card = page.locator('.total-requests').filter({ has: page.getByText(title, { exact: true }) });
      await expect(card.locator('.number')).toHaveText(`${data.instant || 0}${suffix}`);
    }
    const range = await rangePending;
    expect(range.status()).toBe(200);
    const { data } = await range.json();
    expect(Array.isArray(data.series)).toBe(true);
    await expect(page.getByText('总请求数趋势', { exact: true })).toBeVisible();
    const chart = page.locator('#requests');
    if (data.series.length) {
      await expect(chart).toBeVisible();
      await expect(chart.locator('canvas, svg').first()).toBeVisible();
    } else {
      await expect(chart).toBeHidden();
      await expect(page.locator('.chart-wrapper').filter({ has: chart }).locator('.chart-empty')).toContainText(/暂无数据|搜索结果为空/);
    }
    const params = new URL(range.url()).searchParams;
    expect(Number(params.get('time_start'))).toBeGreaterThan(0);
    expect(Number(params.get('time_end'))).toBeGreaterThan(Number(params.get('time_start')));
    expect(Number(params.get('stage_id'))).toBeGreaterThan(0);
  });

  test('场景: 网关和 MCP 监控筛选条件校验', async ({ page }) => {
    const gatewayId = getGatewayId();
    await page.goto(`${BASE_URL.replace(/\/$/, '')}/${gatewayId}/report`);
    const [stage] = await listStages(page, gatewayId);
    expect(stage?.id).toBeTruthy();
    const filters = [
      ['metrics', 'backend_name', 'legacy_backend', { stage_id: stage.id }],
      ['mcp-servers/-/metrics', 'mcp_server_name', 'demo-1', {}],
      ['mcp-servers/-/metrics', 'app_code', 'Legacy_App', {}],
    ];
    for (const [path, field, value, params] of filters) {
      for (const [query, metrics, key] of [['query-range', 'requests', 'series'], ['query-instant', 'requests_total', 'instant']]) {
        const url = `/gateways/${gatewayId}/${path}/${query}/`;
        const base = { ...params, metrics, time_range: 300 };
        const result = await pageApiGet(page, url, { ...base, [field]: value });
        expect(result.data.data, `${query} ${field}`).toHaveProperty(key);
        const invalidValue = 'x'.repeat(field === 'app_code' ? 33 : 65);
        const invalid = await pageApiGet(page, url, { ...base, [field]: invalidValue }, { allowFailure: true });
        expect(invalid.status, `${query} ${field}`).toBe(400);
      }
    }
  });
});
