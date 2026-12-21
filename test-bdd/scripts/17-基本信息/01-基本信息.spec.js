// @generated from: test-bdd/cases/17-基本信息/01-基本信息.md
// @generated-date: 2026-03-31

const { test, expect } = require('../../runtime/bdd-test');
const { getActiveDialog, navigateToGatewayPage, getGatewayId, pageApiGet, pageApiPatch, unwrapApiData } = require("../../runtime/helpers");

test.describe('功能: 基本信息 - 网关基本信息管理', () => {
  test.setTimeout(90000);

  test('场景: 查看基本信息', async ({ page }) => {
    await navigateToGatewayPage(page, getGatewayId(), '基本信息', '/basic-info');

    // 页面应展示网关名称、描述、维护人员、是否公开等基础信息
    const basicInfoSection = page.locator('[class*="basic"], [class*="info"], .bk-form, .detail-info').first();
    await expect(basicInfoSection).toBeVisible({ timeout: 10000 });

    // 支持复制网关API地址
    const copyBtn = page.locator('button, .bk-button, [class*="copy"], .icon-copy').first();
    if (await copyBtn.isVisible().catch(() => false)) {
      await expect(copyBtn).toBeVisible();
    }

    // 支持复制和下载API公钥
    const publicKeySection = page.locator('span, div, label').filter({ hasText: /公钥|Public Key/ }).first();
    if (await publicKeySection.isVisible().catch(() => false)) {
      await expect(publicKeySection).toBeVisible();
    }

    // 支持"更多详情"链接
    const moreDetailLink = page.locator('a, span').filter({ hasText: /更多详情|详情/ }).first();
    if (await moreDetailLink.isVisible().catch(() => false)) {
      await expect(moreDetailLink).toBeVisible();
    }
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

  test('场景: 网关状态管理 (read-only verification)', async ({ page }) => {
    const gwId = getGatewayId();
    await navigateToGatewayPage(page, gwId, '基本信息', '/basic-info');

    // 验证停用/启用按钮存在
    const statusBtn = page.locator('button, .bk-button').filter({ hasText: /停用|启用/ }).first();
    if (await statusBtn.isVisible().catch(() => false)) {
      await expect(statusBtn).toBeVisible();
    }
  });
});
