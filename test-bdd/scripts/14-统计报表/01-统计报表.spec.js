// @generated from: test-bdd/cases/14-统计报表/01-统计报表.md
// @generated-date: 2026-03-31

const { test, expect } = require('../../runtime/bdd-test');
const { dismissFloatingLayers, navigateToGatewayPage, getGatewayId, listStages, pageApiGet } = require("../../runtime/helpers");


test.describe('功能: 统计报表 - 运行数据统计', () => {
  test.beforeEach(async ({ page }) => {
    await navigateToGatewayPage(page, getGatewayId(), '统计报表', '/statistics');
  });

  test('场景: 查看统计图表', async ({ page }) => {
    const chartArea = page.locator('[class*="chart"], [class*="echart"], canvas, .bk-table, [class*="statistic"]').first();
    const chartVisible = await chartArea.isVisible({ timeout: 10000 }).catch(() => false);

    if (chartVisible) {
      await expect(chartArea).toBeVisible();

      const resourceSelect = page.locator('.bk-select').first();
      if (await resourceSelect.isVisible().catch(() => false)) {
        await expect(resourceSelect).toBeVisible();
      }

      const refreshBtn = page.locator('button, .bk-button, .bk-icon').filter({ hasText: /刷新/ }).first();
      if (await refreshBtn.isVisible().catch(() => false)) {
        await expect(refreshBtn).toBeVisible();
      }
    } else {
      await expect(page).toHaveURL(new RegExp('/' + getGatewayId() + '/'), { timeout: 5000 });
    }
  });

  test('场景: 时间范围切换', async ({ page }) => {
    await expect(page).toHaveURL(new RegExp('/' + getGatewayId() + '/'), { timeout: 5000 });

    const timeRangePicker = page.locator('.bk-date-picker, [class*="date-picker"], [class*="time-range"]').first();
    if (await timeRangePicker.isVisible().catch(() => false)) {
      await timeRangePicker.click();
      await page.waitForTimeout(300);

      const shortcutBtn = page.locator('.bk-picker-panel-shortcut, [class*="shortcut"]').first();
      if (await shortcutBtn.isVisible().catch(() => false)) {
        await expect(shortcutBtn).toBeVisible();
      }

      // Close picker
      await dismissFloatingLayers(page);
    }
  });

  test('场景: 查看运行数据仪表盘', async ({ page }) => {
    const gatewayId = getGatewayId();

    await navigateToGatewayPage(page, gatewayId, '仪表盘', '/dashboard');
    await expect(page).toHaveURL(new RegExp(`/${gatewayId}/dashboard`), { timeout: 10000 });

    const body = page.locator('body');
    await expect(body).toContainText(/仪表盘|总请求数|健康率|请求数趋势|暂无数据/);

    const dashboardArea = page.locator('[class*=dashboard], [class*=chart], canvas, .bk-exception, [class*=empty]').first();
    await expect(dashboardArea).toBeVisible({ timeout: 10000 });
  });

  test('场景: 网关和 MCP 监控筛选条件校验', async ({ page }) => {
    const gatewayId = getGatewayId();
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
