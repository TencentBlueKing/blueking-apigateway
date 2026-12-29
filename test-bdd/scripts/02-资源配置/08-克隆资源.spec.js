// @generated from: test-bdd/cases/02-资源配置/08-克隆资源.md
const { test, expect } = require('../../runtime/bdd-test');
const {
  BASE_URL, getGatewayId, createTestIdentifier, pageApiGet, pageApiDelete, unwrapApiData, unwrapApiResults,
} = require('../../runtime/helpers');
const { createOwnedResource } = require('../../runtime/test-data');

test.describe('功能: 资源配置 - 克隆资源', () => {
  const cloneWarning = '请求方法+请求路径在网关下唯一，请至少调整其中一项';
  test.use({ expectedPageErrors: [cloneWarning] });

  test('场景: UI提交克隆副本并保持源资源不变', async ({ page }) => {
    const gatewayId = getGatewayId();
    const root = `/gateways/${gatewayId}/resources/`;
    const cloneName = createTestIdentifier('bdd_clone');
    const clonePath = `/bdd/${cloneName}/`;
    let source;
    await page.goto(BASE_URL);
    try {
      source = await createOwnedResource(page, gatewayId);
      const original = unwrapApiData(await pageApiGet(page, `${root}${source.id}/`));
      await page.goto(`${BASE_URL.replace(/\/$/, '')}/${gatewayId}/resource/clone/${source.id}`);
      const name = page.locator('input[placeholder*="字母"]').first();
      await expect(name).toHaveValue(`${source.name}_clone`);
      await expect(page.locator('input[placeholder*="斜线"]').first()).toHaveValue(source.path);
      await expect(page.getByText(cloneWarning, { exact: true }).first()).toBeVisible();
      await name.fill(cloneName);
      await page.locator('input[placeholder*="斜线"]').first().fill(clonePath);
      const submitted = page.waitForResponse(res => new URL(res.url()).pathname === `/backend${root}`
        && res.request().method() === 'POST');
      await page.getByRole('button', { name: '提交', exact: true }).click();
      const response = await submitted;
      expect(response.status(), await response.text()).toBe(201);
      expect(response.request().postDataJSON()).toMatchObject({ name: cloneName, path: clonePath, method: source.method });
      await expect(page).toHaveURL(new RegExp(`/${gatewayId}/resource/setting$`));
      const matches = unwrapApiResults(await pageApiGet(page, root, { name: cloneName, limit: 100 }))
        .filter(item => item.name === cloneName);
      expect(matches).toHaveLength(1);
      const clone = unwrapApiData(await pageApiGet(page, `${root}${matches[0].id}/`));
      expect(clone.id).not.toBe(source.id);
      expect(clone).toMatchObject({ name: cloneName, path: clonePath, method: original.method,
        description: original.description, backend: original.backend, auth_config: original.auth_config });
      expect(unwrapApiData(await pageApiGet(page, `${root}${source.id}/`)), 'Cloning must leave the complete source detail unchanged').toEqual(original);
      await page.goto(`${BASE_URL.replace(/\/$/, '')}/${gatewayId}/resource/edit/${clone.id}`);
      await expect(page.locator('input[placeholder*="字母"]').first()).toHaveValue(cloneName);
      await expect(page.locator('input[placeholder*="斜线"]').first()).toHaveValue(clonePath);
    } finally {
      const clones = unwrapApiResults(await pageApiGet(page, root, { name: cloneName, limit: 100 }))
        .filter(item => item.name === cloneName);
      for (const clone of clones) await pageApiDelete(page, `${root}${clone.id}/`);
      if (source) await pageApiDelete(page, `${root}${source.id}/`);
      const remaining = unwrapApiResults(await pageApiGet(page, root, { limit: 10000 }));
      expect(remaining.some(item => item.name === cloneName || item.id === source?.id)).toBe(false);
    }
  });
});
