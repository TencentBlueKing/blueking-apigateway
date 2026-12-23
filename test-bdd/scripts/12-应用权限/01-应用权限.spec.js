// @generated from: test-bdd/cases/12-应用权限/01-应用权限.md
// @generated-date: 2026-06-04

const { test, expect } = require('../../runtime/bdd-test');
const {
  cleanupPermissionsByAppCode,
  cleanupResourcesByName,
  createGatewayPermission,
  createTestIdentifier,
  getGatewayId,
  navigateToGatewayPage,
  waitForBackendRequests,
  pageApiDelete,
  pageApiGet,
  pageApiPost,
  unwrapApiData,
} = require('../../runtime/helpers');

async function listPermissions(page, gatewayId, bkAppCode) {
  const data = unwrapApiData(await pageApiGet(page,
    `/gateways/${gatewayId}/permissions/app-permissions/`, { bk_app_code: bkAppCode }));
  expect(data.results).toEqual(expect.any(Array));
  expect(data.count).toBe(data.results.length);
  return data.results.filter(item => item.bk_app_code === bkAppCode);
}

function splitPermissionIds(permissions) {
  return {
    gatewayIds: permissions.filter(item => item.grant_dimension === 'api').map(item => item.id),
    resourceIds: permissions.filter(item => item.grant_dimension === 'resource').map(item => item.id),
  };
}

test.describe('功能: 应用权限 - 应用权限管理', () => {
  test('场景: 主动授权、续期和删除应用权限', async ({ page }) => {
    const gatewayId = getGatewayId();
    const bkAppCode = `bddapp${Date.now().toString(36).slice(-8)}`;
    const resourceName = createTestIdentifier('bdd_perm_resource');
    await navigateToGatewayPage(page, gatewayId, '应用权限', '/permission/app');
    await expect(page).toHaveURL(new RegExp(`/${gatewayId}/permission/app`));

    try {
      const { resource } = await createGatewayPermission(page, gatewayId, {
        bkAppCode, resourceName, expireDays: 180,
      });
      let permissions = await listPermissions(page, gatewayId, bkAppCode);
      expect(permissions).toHaveLength(2);
      const initialGateway = permissions.find(item => item.grant_dimension === 'api');
      const initialResource = permissions.find(item => item.grant_dimension === 'resource');
      expect(initialResource.resource_id).toBe(resource.id);

      let { gatewayIds, resourceIds } = splitPermissionIds(permissions);
      expect(gatewayIds.length).toBeGreaterThan(0);
      expect(resourceIds.length).toBeGreaterThan(0);

      await pageApiPost(page, `/gateways/${gatewayId}/permissions/app-gateway-permissions/renew/`, {
        ids: gatewayIds,
        expire_days: 360,
      });

      permissions = await listPermissions(page, gatewayId, bkAppCode);
      const gatewayPermission = permissions.find(item => item.grant_dimension === 'api');
      expect(gatewayPermission).toBeTruthy();
      expect(gatewayPermission.renewable).toBe(false);
      expect(Date.parse(gatewayPermission.expires)).toBeGreaterThan(Date.parse(initialGateway.expires));

      ({ gatewayIds, resourceIds } = splitPermissionIds(permissions));
      await pageApiPost(page, `/gateways/${gatewayId}/permissions/app-permissions/renew/`, {
        gateway_dimension_ids: gatewayIds,
        resource_dimension_ids: resourceIds,
        expire_days: 360,
      });

      permissions = await listPermissions(page, gatewayId, bkAppCode);
      expect(permissions).toHaveLength(2);
      const renewed = permissions.find(item => item.grant_dimension === 'resource' && item.id === initialResource.id);
      expect(Date.parse(renewed.expires)).toBeGreaterThan(Date.parse(initialResource.expires));
      expect(permissions.find(item => item.grant_dimension === 'api').id).toBe(initialGateway.id);

      ({ gatewayIds, resourceIds } = splitPermissionIds(permissions));
      await pageApiDelete(page, `/gateways/${gatewayId}/permissions/app-resource-permissions/delete/`, { ids: resourceIds }, { query: true });
      await pageApiDelete(page, `/gateways/${gatewayId}/permissions/app-gateway-permissions/delete/`, { ids: gatewayIds }, { query: true });

      permissions = await listPermissions(page, gatewayId, bkAppCode);
      expect(permissions.length).toBe(0);
    } finally {
      try {
        await cleanupPermissionsByAppCode(page, gatewayId, bkAppCode);
      } finally {
        await cleanupResourcesByName(page, gatewayId, resourceName);
      }
    }
  });

  test('场景: 权限筛选', async ({ page }) => {
    const gatewayId = getGatewayId();
    await navigateToGatewayPage(page, gatewayId, '应用权限', '/permission/app');
    const keyword = `bddmissing${Date.now().toString(36)}`;
    // Loading application and resource options remounts the search control.
    await waitForBackendRequests(page);
    await page.locator('.content-view .bk-search-select [contenteditable]').click();
    await page.getByText('模糊搜索', { exact: true }).click();
    await page.keyboard.type(keyword);
    const [response] = await Promise.all([
      page.waitForResponse(r => {
        const url = new URL(r.url());
        return url.pathname === `/backend/gateways/${gatewayId}/permissions/app-permissions/`
          && url.searchParams.get('keyword') === keyword;
      }),
      page.keyboard.press('Enter'),
    ]);
    expect(response.status()).toBe(200);
    expect((await response.json()).data).toMatchObject({ results: [], count: 0 });
    await expect(page.getByText('搜索结果为空', { exact: true }).first()).toBeVisible();
  });
});
