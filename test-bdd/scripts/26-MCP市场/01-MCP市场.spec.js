// @generated from: test-bdd/cases/26-MCP市场/01-MCP市场.md
const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, pageApiGet, unwrapApiData } = require('../../runtime/helpers');

async function filterMarket(page, key, value, apply) {
  const [response] = await Promise.all([
    page.waitForResponse(r => {
      const url = new URL(r.url());
      return url.pathname === '/backend/mcp-marketplace/servers/' && url.searchParams.get(key) === value;
    }),
    apply(),
  ]);
  expect(response.status()).toBe(200);
  const { results } = (await response.json()).data;
  const cards = page.locator('.ag-mcp-card-wrapper');
  if (results.length) {
    await expect(cards.getByText(results[0].name, { exact: true }).first()).toBeVisible();
  } else {
    await expect(page.getByText('搜索结果为空', { exact: true })).toBeVisible();
    await expect(cards).toHaveCount(0);
  }
  return results;
}

test.describe('功能: MCP市场 - MCP Server市场浏览', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto(new URL('/agent/mcp-market', BASE_URL).href);
    await expect(page.getByPlaceholder('搜索 MCP 名称、展示名、描述')).toBeVisible();
  });

  test('场景: 浏览MCP市场', async ({ page }) => {
    const { results } = unwrapApiData(await pageApiGet(page, '/mcp-marketplace/servers/', { limit: 1 }));
    test.skip(!results.length, '没有公开的 MCP Server');
    const { name, id } = results[0];
    const rows = await filterMarket(page, 'keyword', name, () => page.getByPlaceholder('搜索 MCP 名称、展示名、描述').fill(name));
    expect(rows.map(row => row.id)).toContain(id);
    await page.locator('.ag-mcp-card-wrapper').filter({ has: page.getByText(name, { exact: true }) }).click();
    await expect(page).toHaveURL(url => url.pathname === `/agent/mcp-market-details/${id}`);
    await expect(page.locator('.mcp-market-detail-wrapper')).toContainText('可用工具');
  });

  test('场景: MCP分类筛选', async ({ page }) => {
    const categories = unwrapApiData(await pageApiGet(page, '/mcp-marketplace/categories/'));
    const category = categories.find(item => !['Official', 'Featured'].includes(item.name) && item.mcp_server_count > 0);
    test.skip(!category, '无包含公开 MCP 的普通分类');
    const option = page.locator('.categorize-item').filter({
      has: page.getByText(category.display_name || category.name, { exact: true }),
    });
    const rows = await filterMarket(page, 'categories', category.name, () => option.click());
    await expect(option).toHaveClass(/\bactive\b/);
    expect(rows.length).toBeGreaterThan(0);
    for (const row of rows) expect(row.categories.map(item => item.name)).toContain(category.name);
  });
});
