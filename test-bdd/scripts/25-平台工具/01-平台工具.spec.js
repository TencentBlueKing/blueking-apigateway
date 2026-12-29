// @generated from: test-bdd/cases/25-平台工具/01-平台工具.md
// @generated-date: 2026-06-04

const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, getFeatureFlags, reAuth, waitForPageReady } = require('../../runtime/helpers');

async function gotoPlatformTool(page, path) {
  const url = `${BASE_URL.replace(/\/$/, '')}${path}`;
  await page.goto(url, { waitUntil: 'domcontentloaded' });
  await waitForPageReady(page);
  const loginVisible = await page.locator('button').filter({ hasText: /Log in|立即登录/ }).first()
    .isVisible({ timeout: 1000 })
    .catch(() => false);
  if (page.url().includes('/login/') || loginVisible) {
    await reAuth(page);
    await page.goto(url, { waitUntil: 'domcontentloaded' });
    await waitForPageReady(page);
  }
  const pathname = path.split('?')[0];
  await expect(page).toHaveURL(new RegExp(pathname.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
}

async function useToolbox(page, toolboxId) {
  await gotoPlatformTool(page, `/platform-tools/toolbox?toolbox_id=${toolboxId}`);
  await expect(page).toHaveURL(/\/platform-tools\/toolbox/);
}

test.describe('功能: 平台工具 - 平台工具集', () => {
  test('场景: 工具箱本地转换工具', async ({ page }) => {
    await useToolbox(page, 6);
    await page.locator('textarea').first().fill('hello bdd');
    await page.locator('button').filter({ hasText: '编码' }).first().click();
    await expect(page.locator('body')).toContainText('aGVsbG8gYmRk');

    await useToolbox(page, 5);
    await page.locator('textarea').first().fill('hello bdd');
    await page.locator('button').filter({ hasText: '编码' }).first().click();
    await expect(page.locator('body')).toContainText('hello%20bdd');

    await useToolbox(page, 4);
    await page.locator('textarea').first().fill('{"name":"bdd"}');
    await page.locator('button').filter({ hasText: '格式化' }).first().click();
    await expect(page.locator('body')).toContainText('"name": "bdd"');

    await useToolbox(page, 3);
    await page.locator('textarea').first().fill('eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJiZGQifQ.signature');
    await page.locator('button').filter({ hasText: '解密' }).first().click();
    await expect(page.locator('body')).toContainText('bdd');
  });

  async function queryByRequestId(page, view, endpoint, suffixes = ['']) {
    const requestId = `bdd-no-such-request-${Date.now()}`;
    const scope = page.locator(view);
    await scope.getByPlaceholder('请输入 X-Bkapi-Request-ID 进行查询', { exact: true }).fill(requestId);
    const pending = suffixes.map(suffix => page.waitForResponse(r =>
      r.request().method() === 'GET' && r.url().endsWith(`${endpoint}/${requestId}/${suffix}`)));
    const [responses] = await Promise.all([
      Promise.all(pending), scope.getByRole('button', { name: '查询', exact: true }).click(),
    ]);
    for (const response of responses) expect(response.status()).toBe(200);
    expect((await responses[0].json()).data.results).toEqual([]);
    await expect(scope.getByText('搜索结果为空', { exact: true })).toBeVisible();
  }

  test('场景: 工具箱日志查询', async ({ page }) => {
    await useToolbox(page, 1);
    await queryByRequestId(page, '.query-log', '/gateways/logs/query');
  });

  test('场景: 工具箱 Trace 查询', async ({ page }) => {
    test.skip(!(await getFeatureFlags(page)).ENABLE_MCP_SERVER_OBSERVABILITY, '未启用 MCP 可观测');
    await useToolbox(page, 1);
    await page.getByText('MCP Server 调用链查询', { exact: true }).click();
    await queryByRequestId(page, '.query-trace-chain', '/gateways/mcp-server-logs/query', ['', 'summary/', 'chain/']);
  });

  test('场景: 查看平台工具子页', async ({ page }) => {
    const subPages = [
      ['/platform-tools/automated-gateway', /自动化接入网关/],
      ['/platform-tools/programmable-gateway', /可编程网关/],
      ['/platform-tools/micro-gateway', /微网关/],
    ];

    for (const [path, text] of subPages) {
      await gotoPlatformTool(page, path);
      await expect(page.locator('body')).toContainText(text);
    }
  });

  test('场景: 查看 BK-CLI 文档标签页', async ({ page }) => {
    test.skip(!(await getFeatureFlags(page)).ENABLE_BK_CLI, 'ENABLE_BK_CLI 未启用');
    await gotoPlatformTool(page, '/platform-tools/bk-cli');

    const tabs = [
      [/功能概览/, /Agent 原生设计|跨网关编排|Skill/],
      [/快速开始/, /bk-cli context init|bk-cli auth login|bk-cli api/],
      [/进阶用法/, /bk-cli context create|bk-cli apigateway|list_gateways/],
    ];

    for (const [tabName, expectedText] of tabs) {
      const tab = page.locator('.bk-tab-header-item, .bk-tab-label-item, [role=tab], button').filter({ hasText: tabName }).first();
      await expect(tab).toBeVisible({ timeout: 10000 });
      await tab.click();
      await page.waitForTimeout(500);
      await expect(page.locator('body')).toContainText(expectedText);
    }
  });

});
