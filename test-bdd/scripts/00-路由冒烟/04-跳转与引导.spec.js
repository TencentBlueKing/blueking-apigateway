// @generated from: test-bdd/cases/00-路由冒烟/04-跳转与引导.md
const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, getFeatureFlags, getGatewayId, pageApiGet, unwrapApiData } = require('../../runtime/helpers');

test.describe('功能: 兼容入口和网关引导', () => {
  for (const route of ['mcp-market', 'mcp-market-details', 'bk-cli']) {
    test(`场景: 旧入口跳转 - ${route}`, async ({ page }) => {
      let path = route;
      if (route === 'bk-cli') test.skip(!(await getFeatureFlags(page)).ENABLE_BK_CLI, 'ENABLE_BK_CLI 未启用');
      if (route === 'mcp-market-details') {
        await page.goto(BASE_URL);
        const { results } = unwrapApiData(await pageApiGet(page, '/mcp-marketplace/servers/', { limit: 1 }));
        test.skip(!results.length, '没有公开的 MCP Server');
        path += `/${results[0].id}`;
      }
      await page.goto(new URL(`/${path}?from=bdd#entry`, BASE_URL).href);
      await expect(page).toHaveURL(url => url.pathname === `/agent/${path}`
        && url.searchParams.get('from') === 'bdd' && url.hash === '#entry');
      if (route === 'mcp-market') await expect(page.getByPlaceholder('搜索 MCP 名称、展示名、描述')).toBeVisible();
      if (route === 'mcp-market-details') await expect(page.locator('.mcp-market-detail-wrapper')).toContainText('可用工具');
      if (route === 'bk-cli') await expect(page.getByText('快速开始', { exact: true }).first()).toBeVisible();
    });
  }

  test('场景: 创建引导渲染与环境跳转（模拟开发指引）', async ({ page }) => {
    const id = getGatewayId();
    const name = process.env.TEST_GATEWAY_NAME;
    expect(name).toBeTruthy();
    const heading = `BDD guide ${id}`;
    await page.route(`**/backend/gateways/${id}/dev-guideline/`, route =>
      route.fulfill({ json: { code: 0, data: { content: `## ${heading}` } } }));
    await page.goto(new URL(`/gateway-guide/${id}/${name}`, BASE_URL).href);
    await expect(page.locator('.guide-wrapper .title')).toContainText(name);
    await expect(page.getByRole('heading', { name: heading })).toBeVisible();
    await page.getByRole('button', { name: '环境概览', exact: true }).click();
    await expect(page).toHaveURL(url => url.pathname === `/${id}/stage/overview`);
    await expect(page.locator('.content-view')).toContainText('prod');
  });

  test('场景: Skill 与 CLI 关闭时降级到 MCP 市场（模拟开关）', async ({ page }) => {
    let flagReads = 0;
    await page.route(url => url.pathname === '/backend/settings/feature-flags/', async route => {
      flagReads++;
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      const body = await response.json();
      await route.fulfill({ response, json: {
        ...body, data: { ...body.data, ENABLE_SKILL: false, ENABLE_BK_CLI: false },
      } });
    });
    await page.goto(new URL('/agent/skill-market', BASE_URL).href);
    await expect(page).toHaveURL(url => url.pathname === '/agent/mcp-market');
    expect(flagReads).toBeGreaterThan(0);
    await expect(page.getByPlaceholder('搜索 MCP 名称、展示名、描述')).toBeVisible();
  });
});
