// @generated from: test-bdd/cases/03-资源版本/02-版本界面合同.md
// Real UI writes, scoped to the run gateway. Never publishes or changes a stage.
const { test, expect } = require('../../runtime/bdd-test');
const {
  BASE_URL, getGatewayId, createTestIdentifier, pageApiGet, pageApiPut, pageApiDelete,
  unwrapApiData, unwrapApiResults, getActiveSideslider, closeSlider,
} = require('../../runtime/helpers');
const { createOwnedResource } = require('../../runtime/test-data');
const base = BASE_URL.replace(/\/$/, '');
const versionsPath = id => `/gateways/${id}/resource-versions/`;
const versions = async (page, id) => unwrapApiResults(await pageApiGet(page, versionsPath(id), { limit: 100 }));

async function generate(page, gatewayId, comment, ownedVersions) {
  await page.goto(`${base}/${gatewayId}/resource/setting`);
  const button = page.getByRole('button', { name: /生成版本$/ }).filter({ hasNotText: '立即' });
  await expect(button).toBeEnabled();
  await button.click();
  const slider = getActiveSideslider(page);
  await expect(slider).toContainText('生成资源版本');
  await slider.getByRole('button', { name: '下一步', exact: true }).click();
  const versionInput = slider.locator('.form-item-version input');
  await expect(versionInput).not.toHaveValue('');
  const versionNumber = await versionInput.inputValue();
  // A duplicate version rejected by the UI must never make an existing snapshot a cleanup target.
  expect((await versions(page, gatewayId)).some(item => item.version === versionNumber)).toBe(false);
  ownedVersions.push({ version: versionNumber, comment });
  await slider.locator('textarea').fill(comment);
  const submitted = page.waitForResponse(res => new URL(res.url()).pathname
    === `/backend${versionsPath(gatewayId)}` && res.request().method() === 'POST');
  await slider.getByRole('button', { name: '确定', exact: true }).click();
  const response = await submitted;
  expect(response.ok(), await response.text()).toBe(true);
  expect(response.request().postDataJSON()).toMatchObject({ version: versionNumber, comment });
  await expect(slider).toContainText('版本生成成功');
  await slider.getByRole('button', { name: '跳转资源版本', exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`/${gatewayId}/resource/version$`));
  await expect(page.getByRole('button', { name: versionNumber, exact: true })).toBeVisible();
  const record = (await versions(page, gatewayId)).find(item => item.version === versionNumber);
  expect(record, 'UI-generated version must persist').toBeTruthy();
  expect(record.comment).toBe(comment);
  return record;
}

test.describe('功能: 资源版本 - 界面生成与保护', () => {
  test.setTimeout(120000);

  test('场景: UI生成两版并核对详情和精确版本差异', async ({ page }) => {
    const gatewayId = getGatewayId();
    const ownedVersions = [];
    const isOwned = item => ownedVersions.some(owned =>
      owned.version === item.version && owned.comment === item.comment);
    let resource;
    await page.goto(BASE_URL);
    try {
      resource = await createOwnedResource(page, gatewayId);
      const firstComment = createTestIdentifier('bdd_ui_v1');
      const first = await generate(page, gatewayId, firstComment, ownedVersions);
      const nextDescription = `BDD UI version changed ${resource.name}`;
      await pageApiPut(page, `/gateways/${gatewayId}/resources/${resource.id}/`, {
        ...resource.payload, description: nextDescription,
      });
      const second = await generate(page, gatewayId, createTestIdentifier('bdd_ui_v2'), ownedVersions);

      const detailResponse = page.waitForResponse(res => new URL(res.url()).pathname
        === `/backend${versionsPath(gatewayId)}${second.id}/` && res.request().method() === 'GET');
      await page.getByRole('button', { name: second.version, exact: true }).click();
      const detail = (await (await detailResponse).json()).data;
      expect(detail.resources).toEqual(expect.arrayContaining([expect.objectContaining({
        name: resource.name, description: nextDescription,
      })]));
      const slider = getActiveSideslider(page);
      await slider.locator('.resource-nav-item').filter({ hasText: resource.name }).click();
      await expect(slider.locator(`.source-${resource.name}`)).toContainText(nextDescription);
      await closeSlider(page);
      await expect(slider).toBeHidden();

      for (const version of [first, second]) {
        const row = page.locator('tr').filter({ has: page.getByRole('button', { name: version.version, exact: true }) });
        await row.locator('.custom-ag-table-checkbox').click();
        await expect(row.locator('input[type="checkbox"]')).toBeChecked();
      }
      const compared = page.waitForResponse(res => {
        const url = new URL(res.url());
        return url.pathname === `/backend${versionsPath(gatewayId)}diff/`
          && url.searchParams.get('source_resource_version_id') === String(first.id)
          && url.searchParams.get('target_resource_version_id') === String(second.id);
      });
      await page.getByRole('button', { name: '版本对比', exact: true }).click();
      const result = (await (await compared).json()).data;
      expect(result.update).toEqual(expect.arrayContaining([expect.objectContaining({
        source: expect.objectContaining({ name: resource.name, description: resource.description }),
        target: expect.objectContaining({ name: resource.name, description: nextDescription }),
      })]));
      const diff = getActiveSideslider(page).locator('.ag-version-diff-box');
      const search = diff.getByPlaceholder('请输入资源名称、资源地址或请求路径，回车结束', { exact: true });
      await search.fill(resource.name);
      await search.press('Enter');
      const changed = diff.locator('.diff-item').filter({ hasText: resource.name });
      await expect(changed).toHaveCount(1);
      await changed.locator('.source-box .metadata').click();
      await expect(changed.locator('.source-box')).toContainText(resource.description);
      await expect(changed.locator('.target-box')).toContainText(nextDescription);
      await search.fill('bdd_version_resource_no_match');
      await search.press('Enter');
      await expect(diff.locator('.diff-item')).toHaveCount(0);
    } finally {
      for (const version of (await versions(page, gatewayId)).filter(isOwned)) {
        await pageApiDelete(page, `${versionsPath(gatewayId)}${version.id}/`);
      }
      expect((await versions(page, gatewayId)).some(isOwned)).toBe(false);
      if (resource) await pageApiDelete(page, `/gateways/${gatewayId}/resources/${resource.id}/`);
    }
  });

  test('场景: 已发布版本在界面禁止删除且记录保持存在', async ({ page }) => {
    const gatewayId = getGatewayId();
    await page.goto(`${base}/${gatewayId}/resource/version`);
    const stages = unwrapApiResults(await pageApiGet(page, `/gateways/${gatewayId}/stages/`));
    const published = stages.find(item => item.release?.status === 'success' && item.resource_version?.id);
    expect(published, 'Setup must supply a successful published version').toBeTruthy();
    const version = (await versions(page, gatewayId)).find(item => item.id === published.resource_version.id);
    expect(version).toBeTruthy();
    expect(version.deletable).toBe(false);
    await page.getByPlaceholder('搜索版本号', { exact: true }).fill(version.version);
    const row = page.locator('tr').filter({ has: page.getByRole('button', { name: version.version, exact: true }) });
    await expect(row.getByRole('button', { name: '删除', exact: true })).toBeDisabled();
    const detail = unwrapApiData(await pageApiGet(page, `${versionsPath(gatewayId)}${version.id}/`));
    expect(detail.id).toBe(version.id);
    expect(detail.version).toBe(version.version);
  });
});
