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

  async function visitWithSkillDisabled(page, path, cliEnabled) {
    const requests = [];
    page.on('request', request => {
      const pathname = new URL(request.url()).pathname;
      if (pathname.startsWith('/backend/skill-marketplace/') ||
          pathname.startsWith(`/backend/gateways/${getGatewayId()}/skills/`)) requests.push(pathname);
    });
    let flagReads = 0;
    await page.route(url => url.pathname === '/backend/settings/feature-flags/', async route => {
      flagReads++;
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      const body = await response.json();
      expect(body.data).toEqual(expect.any(Object));
      expect(Array.isArray(body.data)).toBe(false);
      await route.fulfill({ response, json: {
        ...body, data: { ...body.data, ENABLE_SKILL: false, ENABLE_BK_CLI: cliEnabled },
      } });
    });
    await page.goto(new URL(path, BASE_URL).href);
    return () => {
      expect(flagReads).toBeGreaterThan(0);
      expect(requests, 'Disabled Skill routes must not load Skill data').toEqual([]);
    };
  }

  test('场景: Skill 与 CLI 关闭时降级到 MCP 市场（模拟开关）', async ({ page }) => {
    const verify = await visitWithSkillDisabled(page, '/agent/skill-market', false);
    await expect(page).toHaveURL(url => url.pathname === '/agent/mcp-market');
    await expect(page.getByPlaceholder('搜索 MCP 名称、展示名、描述')).toBeVisible();
    verify();
  });

  test('场景: Skill 关闭且 CLI 开启时市场详情降级到 CLI（模拟开关）', async ({ page }) => {
    const verify = await visitWithSkillDisabled(page, '/agent/skill-market-detail/1', true);
    await expect(page).toHaveURL(url => url.pathname === '/agent/bk-cli');
    await expect(page.getByRole('columnheader', { name: '能力描述', exact: true })).toBeVisible();
    verify();
  });

  for (const path of ['skill', 'skill-detail/1']) {
    test(`场景: Skill 关闭时网关内访问 ${path} 保持网关上下文（模拟开关）`, async ({ page }) => {
      const id = getGatewayId();
      const verify = await visitWithSkillDisabled(page, `/${id}/mcp/${path}`, false);
      await expect(page).toHaveURL(url => url.pathname === `/${id}/not-found`);
      await expect(page.locator('.content-view .bk-exception-title').filter({ hasText: /^页面不存在$/ })).toBeVisible();
      verify();
    });
  }
});
