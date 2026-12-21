// @generated from: test-bdd/cases/07-环境插件管理/01-环境插件管理.md
const { test, expect } = require('../../runtime/bdd-test');
const { getActiveSideslider, getActiveDialog, getAvailablePluginSelectionOption, getPluginBindingItemByText, pageApiGet, pageApiPost, unwrapApiData, unwrapApiResults } = require('../../runtime/helpers');
const { createOwnedStage, disposeOwnedStage, openOwnedStage } = require('../../runtime/stage-fixture');
const cors = /CORS|跨域/;
const origin = 'https://bdd-stage.example.com';
const pluginPath = f => `/gateways/${f.gatewayId}/plugins/stage/${f.stage.id}/bk-cors/configs/`;
async function fillCors(page, slider, value) {
  await slider.locator('.bk-form-item').filter({ has: page.getByText('allow_origins', { exact: true }) }).locator('input').fill(value);
}
async function seed(page, fixture) {
  const catalog = unwrapApiResults(await pageApiGet(page, `/gateways/${fixture.gatewayId}/plugins/`, { scope_type: 'stage', scope_id: fixture.stage.id }));
  const type = catalog.find(p => p.code === 'bk-cors');
  expect(type, 'The stage plugin catalog must include CORS').toBeTruthy();
  const result = unwrapApiData(await pageApiPost(page, pluginPath(fixture), { type_id: type.id, yaml: `allow_origins: '${origin}'\n` }));
  expect(result.id).toBeTruthy();
  await openOwnedStage(page, fixture, '插件管理');
  return `${pluginPath(fixture)}${result.id}/`;
}

test.describe('功能: 环境插件管理 - 环境插件管理', () => {
  test.setTimeout(120000);
  let fixture;
  test.beforeEach(async ({ page }) => { fixture = undefined; fixture = await createOwnedStage(page); await openOwnedStage(page, fixture, '插件管理'); });
  test.afterEach(async ({ page }) => { await disposeOwnedStage(page, fixture); });

  test('场景: 添加环境插件', async ({ page }) => {
    await page.getByRole('button', { name: /^(添加插件|立即添加)$/ }).click();
    await getAvailablePluginSelectionOption(page, cors).click();
    const slider = getActiveSideslider(page);
    await slider.getByRole('button', { name: '下一步', exact: true }).click();
    await fillCors(page, slider, origin);
    const [response] = await Promise.all([
      page.waitForResponse(r => new URL(r.url()).pathname.endsWith(pluginPath(fixture)) && r.request().method() === 'POST'),
      slider.getByRole('button', { name: '确定', exact: true }).click(),
    ]);
    expect(response.status(), await response.text()).toBe(201);
    const id = (await response.json()).data.id;
    expect(unwrapApiData(await pageApiGet(page, `${pluginPath(fixture)}${id}/`)).yaml).toContain(origin);
    await openOwnedStage(page, fixture, '插件管理');
    await expect(getPluginBindingItemByText(page, cors)).toBeVisible();
  });

  test('场景: 编辑环境插件', async ({ page }) => {
    const endpoint = await seed(page, fixture);
    await getPluginBindingItemByText(page, cors).locator('.icon-ag-edit-line').click();
    const slider = getActiveSideslider(page);
    const updated = 'https://bdd-stage-updated.example.com';
    await fillCors(page, slider, updated);
    const [response] = await Promise.all([
      page.waitForResponse(r => new URL(r.url()).pathname.endsWith(endpoint) && r.request().method() === 'PUT'),
      slider.getByRole('button', { name: '确定', exact: true }).click(),
    ]);
    expect(response.ok(), await response.text()).toBe(true);
    expect(unwrapApiData(await pageApiGet(page, endpoint)).yaml).toContain(updated);
    await openOwnedStage(page, fixture, '插件管理');
    await getPluginBindingItemByText(page, cors).locator('.icon-ag-edit-line').click();
    await expect(getActiveSideslider(page).locator('.bk-form-item').filter({ has: page.getByText('allow_origins', { exact: true }) }).locator('input')).toHaveValue(updated);
  });

  test('场景: 删除环境插件', async ({ page }) => {
    const endpoint = await seed(page, fixture);
    await getPluginBindingItemByText(page, cors).locator('.icon-ag-delet').click();
    const [response] = await Promise.all([
      page.waitForResponse(r => new URL(r.url()).pathname.endsWith(endpoint) && r.request().method() === 'DELETE'),
      getActiveDialog(page).getByRole('button', { name: '停用', exact: true }).click(),
    ]);
    expect(response.status(), await response.text()).toBe(204);
    await expect(getPluginBindingItemByText(page, cors)).toHaveCount(0);
    expect(unwrapApiResults(await pageApiGet(page, `/gateways/${fixture.gatewayId}/plugins/stage/${fixture.stage.id}/`))).toEqual([]);
  });

  test('场景: 查看插件列表', async ({ page }) => {
    await page.getByRole('button', { name: /^(添加插件|立即添加)$/ }).click();
    const slider = getActiveSideslider(page);
    const search = slider.getByPlaceholder('请输入插件关键字，按Enter搜索', { exact: true });
    await search.fill('CORS');
    await search.press('Enter');
    await expect(getAvailablePluginSelectionOption(page, cors)).toBeVisible();
    await search.fill('bdd-no-plugin-999999');
    await search.press('Enter');
    await expect(slider.locator('.plugin-list .plugin-card')).toHaveCount(0);
    await expect(slider).toContainText(/搜索结果为空|暂无数据/);
  });
});
