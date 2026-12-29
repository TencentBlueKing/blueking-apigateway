// @generated from: test-bdd/cases/06-环境资源信息/01-环境资源信息.md
const { test, expect } = require('../../runtime/bdd-test');
const { pageApiGet, unwrapApiData, getActiveSideslider } = require('../../runtime/helpers');
const { createOwnedStage, disposeOwnedStage, openOwnedStage } = require('../../runtime/stage-fixture');

test.describe('功能: 环境资源信息 - 环境资源信息', () => {
  test.setTimeout(120000);
  let fixture, resource;
  test.beforeEach(async ({ page }) => {
    fixture = undefined;
    fixture = await createOwnedStage(page, { published: true });
    const version = unwrapApiData(await pageApiGet(page, `/gateways/${fixture.gatewayId}/resource-versions/${fixture.version.id}/`));
    resource = version.resources[0];
    expect(resource, 'The published snapshot must include a resource').toBeTruthy();
    await openOwnedStage(page, fixture);
  });
  test.afterEach(async ({ page }) => { await disposeOwnedStage(page, fixture); });

  test('场景: 查看环境资源列表', async ({ page }) => {
    const row = page.getByRole('row').filter({ hasText: resource.name });
    await expect(row).toContainText(resource.method);
    await expect(row).toContainText(resource.path);
    await expect(row).toContainText(resource.proxy.backend.name);
  });

  test('场景: 资源筛选', async ({ page }) => {
    const search = page.getByPlaceholder('请输入后端服务、资源名称、前端请求路径搜索', { exact: true });
    await search.fill(resource.name);
    await expect(page.getByRole('row').filter({ hasText: resource.name })).toBeVisible();
    await search.fill('bdd-no-such-resource-999999');
    await expect(page.getByRole('row').filter({ hasText: resource.name })).toHaveCount(0);
    await expect(page.getByText(/^(搜索结果为空|暂无数据)$/)).toBeVisible();
    await search.clear();
    await expect(page.getByRole('row').filter({ hasText: resource.name })).toBeVisible();
  });

  test('场景: 查看资源详情', async ({ page }) => {
    const search = page.getByPlaceholder('请输入后端服务、资源名称、前端请求路径搜索', { exact: true });
    await search.fill(resource.name);
    await page.getByRole('row').filter({ hasText: resource.name }).getByRole('button', { name: '查看资源详情', exact: true }).click();
    const slider = getActiveSideslider(page);
    await expect(slider).toContainText(resource.name);
    await expect(slider).toContainText(resource.path);
    await expect(slider).toContainText(resource.method);
  });
});
