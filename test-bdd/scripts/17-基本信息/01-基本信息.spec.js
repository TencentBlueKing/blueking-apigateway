// @generated from: test-bdd/cases/17-基本信息/01-基本信息.md
// @generated-date: 2026-03-31

const { test, expect } = require('../../runtime/bdd-test');
const { readFile } = require('node:fs/promises');
const { createOwnedGateway, deleteOwnedGateway } = require('../../runtime/test-data');
const { BASE_URL, getActiveDialog, navigateToGatewayPage, getGatewayId, pageApiGet, pageApiPatch, unwrapApiData } = require("../../runtime/helpers");

test.describe('功能: 基本信息 - 网关基本信息管理', () => {
  test.setTimeout(90000);

  test('场景: 查看基本信息', async ({ page }) => {
    await navigateToGatewayPage(page, getGatewayId(), '基本信息', '/basic-info');

    const gateway = unwrapApiData(await pageApiGet(page, `/gateways/${getGatewayId()}/`));
    expect(gateway.name).toBe(process.env.TEST_GATEWAY_NAME);
    await expect(page.locator('.header-info-name .gateway-name')).toContainText(gateway.name);
    await expect(page.locator('.header-info-description')).toContainText(gateway.description);
    await expect(page.locator('.header-info-tag .enabling')).toContainText('启用中');
  });

  test('场景: 下载网关公钥', async ({ page }) => {
    await navigateToGatewayPage(page, getGatewayId(), '基本信息', '/basic-info');
    const gateway = unwrapApiData(await pageApiGet(page, `/gateways/${getGatewayId()}/`));
    expect(gateway.public_key).toBeTruthy();
    expect(gateway.public_key_fingerprint).toBeTruthy();
    const key = page.locator('.value-public-key');
    await expect(key.locator('.link')).toHaveText(gateway.public_key_fingerprint);
    const [download] = await Promise.all([
      page.waitForEvent('download'), key.locator('.icon-ag-download').click(),
    ]);
    expect(download.suggestedFilename()).toBe(`bk_apigw_public_key_${gateway.name}.pub`);
    expect(await readFile(await download.path(), 'utf8')).toBe(gateway.public_key);
  });

  test('场景: 编辑基本信息', async ({ page }) => {
    const gwId = getGatewayId();
    await navigateToGatewayPage(page, gwId, '基本信息', '/basic-info');

    const endpoint = `/gateways/${gwId}/`;
    const read = async () => unwrapApiData(await pageApiGet(page, endpoint));
    const original = await read();
    const updatedDescription = `bdd basic info ${Date.now().toString(36)}`;
    const edit = page.locator('.info-panel-title').filter({ hasText: '基础信息' }).locator('.area-edit');
    const dialog = getActiveDialog(page);
    const description = dialog.getByPlaceholder('请输入网关描述', { exact: true });

    await edit.click();
    await expect(description).toHaveValue(original.description);
    await description.fill('BDD unsaved description');
    await dialog.getByRole('button', { name: '取消', exact: true }).click();
    await expect(dialog).toBeHidden();
    expect((await read()).description).toBe(original.description);

    try {
      await edit.click();
      await description.fill(updatedDescription);
      await dialog.locator('.bk-form-item').filter({ hasText: '是否公开' }).locator('.bk-switcher').click();
      const [response] = await Promise.all([
        page.waitForResponse(r => r.url().endsWith(endpoint) && r.request().method() === 'PATCH'),
        dialog.getByRole('button', { name: '确定', exact: true }).click(),
      ]);
      expect(response.status(), await response.text()).toBe(204);
      await expect(dialog).toBeHidden();
      expect(await read()).toMatchObject({ description: updatedDescription, is_public: !original.is_public });
    } finally {
      await pageApiPatch(page, endpoint, { description: original.description, is_public: original.is_public });
    }
  });

  test('场景: 网关状态管理', async ({ page }) => {
    await page.goto(BASE_URL);
    const gateway = await createOwnedGateway(page);
    const path = `/gateways/${gateway.id}/`;
    try {
      await navigateToGatewayPage(page, gateway.id, '基本信息', '/basic-info');
      await expect(page.locator('.header-info-name')).toContainText(gateway.name);
      for (const [label, status, text] of [['停用', 0, '已停用'], ['立即启用', 1, '启用中']]) {
        await page.locator('.header-info-button').getByRole('button', { name: label, exact: true }).click();
        const dialog = getActiveDialog(page);
        await expect(dialog).toContainText(status ? '确认要启用网关' : '确认是否停用网关');
        const [saved] = await Promise.all([
          page.waitForResponse(r => r.url().endsWith(`${path}status/`) && r.request().method() === 'PUT'),
          dialog.getByRole('button', { name: '确认', exact: true }).click(),
        ]);
        expect(saved.ok()).toBe(true);
        expect(saved.request().postDataJSON()).toMatchObject({ status });
        await expect(dialog).toBeHidden();
        expect(unwrapApiData(await pageApiGet(page, path))).toMatchObject({ name: gateway.name, status });
        await page.reload();
        await expect(page.locator('.header-info-tag')).toContainText(text);
      }
    } finally {
      await deleteOwnedGateway(page, gateway);
    }
  });
});
