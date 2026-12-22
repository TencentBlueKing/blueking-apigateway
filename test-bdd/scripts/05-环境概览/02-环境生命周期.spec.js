// @generated from: test-bdd/cases/05-环境概览/02-环境生命周期.md
const { test, expect } = require('../../runtime/bdd-test');
const { getActiveSideslider, getActiveDialog, pageApiGet, unwrapApiData, listStages } = require('../../runtime/helpers');
const { createOwnedStage, disposeOwnedStage, openOwnedStage, stagePath } = require('../../runtime/stage-fixture');

test.describe('功能: 环境概览 - 环境生命周期', () => {
  test('场景: 管理环境本体生命周期', async ({ page }) => {
    test.setTimeout(120000);
    let fixture;
    try {
      fixture = await createOwnedStage(page, { ui: true });
      await openOwnedStage(page, fixture);
      await page.getByRole('button', { name: '编辑', exact: true }).click();
      const slider = getActiveSideslider(page);
      await expect(slider.getByPlaceholder('请输入 2-20 字符的字母、数字、连字符(-)、下划线(_)，以字母开头', { exact: true })).toBeDisabled();
      const description = `BDD updated ${fixture.stage.name}`;
      await slider.getByPlaceholder('请输入描述', { exact: true }).fill(description);
      await slider.getByPlaceholder('格式: host:port', { exact: true }).first().fill('example.com');
      const [response] = await Promise.all([
        page.waitForResponse(r => new URL(r.url()).pathname.endsWith(stagePath(fixture)) && r.request().method() === 'PUT'),
        slider.getByRole('button', { name: '确定', exact: true }).filter({ visible: true }).click(),
      ]);
      expect(response.ok(), await response.text()).toBe(true);
      expect(unwrapApiData(await pageApiGet(page, stagePath(fixture))).description).toBe(description);
      await openOwnedStage(page, fixture);
      await page.getByRole('button', { name: '编辑', exact: true }).click();
      const reopened = getActiveSideslider(page);
      await expect(reopened.getByPlaceholder('请输入描述', { exact: true })).toHaveValue(description);
      await expect(reopened.getByPlaceholder('格式: host:port', { exact: true }).first()).toHaveValue('example.com');
      await reopened.getByRole('button', { name: '取消', exact: true }).filter({ visible: true }).click();
      await page.locator('.more-action-btn').click();
      await page.locator('.stage-more-actions').getByText('删除', { exact: true }).click();
      const [deleted] = await Promise.all([
        page.waitForResponse(r => new URL(r.url()).pathname.endsWith(stagePath(fixture)) && r.request().method() === 'DELETE'),
        getActiveDialog(page).getByRole('button', { name: '确认删除', exact: true }).click(),
      ]);
      expect(deleted.status(), await deleted.text()).toBe(204);
      expect((await listStages(page, fixture.gatewayId)).some(s => s.id === fixture.stage.id)).toBe(false);
      fixture = undefined;
    } finally { await disposeOwnedStage(page, fixture); }
  });
});
