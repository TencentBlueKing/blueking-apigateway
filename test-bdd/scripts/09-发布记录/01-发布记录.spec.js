// @generated from: test-bdd/cases/09-发布记录/01-发布记录.md
const { test, expect } = require('../../runtime/bdd-test');
const { navigateToGatewayPage, getActiveSideslider } = require('../../runtime/helpers');
const { createOwnedStage, disposeOwnedStage } = require('../../runtime/stage-fixture');

test.describe('功能: 发布记录 - 发布记录', () => {
  test.setTimeout(120000);
  let fixture;
  test.beforeEach(async ({ page }) => {
    fixture = undefined;
    fixture = await createOwnedStage(page, { published: true });
    await navigateToGatewayPage(page, fixture.gatewayId, '发布记录');
    await page.getByPlaceholder('请输入已发布的环境或版本号', { exact: true }).fill(fixture.stage.name);
  });
  test.afterEach(async ({ page }) => { await disposeOwnedStage(page, fixture); });

  test('场景: 查看发布记录', async ({ page }) => {
    const row = page.getByRole('row').filter({ hasText: fixture.stage.name });
    await expect(row).toHaveCount(1);
    await expect(row).toContainText(fixture.version.version);
    await expect(row).toContainText('执行成功');
    await row.getByRole('button', { name: '发布日志', exact: true }).click();
    const slider = getActiveSideslider(page);
    await expect(slider).toContainText('发布成功');
    await expect(slider).toContainText(fixture.version.version);
  });

  test('场景: 记录筛选', async ({ page }) => {
    const search = page.getByPlaceholder('请输入已发布的环境或版本号', { exact: true });
    const row = page.getByRole('row').filter({ hasText: fixture.stage.name });
    await expect(row).toBeVisible();
    const [response] = await Promise.all([
      page.waitForResponse(r => {
        const url = new URL(r.url());
        return url.pathname.endsWith(`/gateways/${fixture.gatewayId}/releases/histories/`) && url.searchParams.get('keyword') === 'bdd-no-release-999999';
      }),
      search.fill('bdd-no-release-999999'),
    ]);
    expect(response.ok(), await response.text()).toBe(true);
    expect((await response.json()).data.results).toEqual([]);
    await expect(row).toHaveCount(0);
    await expect(page.getByText(/^(搜索结果为空|暂无数据)$/)).toBeVisible();
    await search.clear();
    await expect(row).toBeVisible();
  });
});
