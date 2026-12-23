// @generated from: test-bdd/cases/12-应用权限/02-权限续期与删除界面.md
const { test, expect } = require('../../runtime/bdd-test');
const {
  cleanupPermissionsByAppCode, cleanupResourcesByName, createGatewayPermission, createTestIdentifier,
  getActiveDialog, getGatewayId, listGatewayPermissions, navigateToGatewayPage, waitForBackendRequests,
} = require('../../runtime/helpers');
const dayMs = 86400000;
const keyOf = p => `${p.grant_dimension}:${p.id}`;
const permissionState = p => ({ id: p.id, dimension: p.grant_dimension, resourceId: p.resource_id, expires: p.expires });

async function ownPermissions(page, app) {
  return (await listGatewayPermissions(page, getGatewayId(), app)).filter(p => p.bk_app_code === app);
}
async function openOwnRows(page, app, count = 2) {
  await navigateToGatewayPage(page, getGatewayId(), '应用权限');
  // Loading application and resource options remounts the search control.
  await waitForBackendRequests(page);
  await page.locator('.content-view .bk-search-select [contenteditable]').click();
  await page.getByText('模糊搜索', { exact: true }).click();
  await page.keyboard.type(app);
  const [response] = await Promise.all([
    page.waitForResponse(r => {
      const url = new URL(r.url());
      return url.pathname === `/backend/gateways/${getGatewayId()}/permissions/app-permissions/`
        && url.searchParams.get('keyword') === app;
    }),
    page.keyboard.press('Enter'),
  ]);
  expect(response.status()).toBe(200);
  const { data } = await response.json();
  expect(data.count).toBe(count);
  expect(data.results.map(row => row.bk_app_code)).toEqual(Array(count).fill(app));
  await expect(page.getByRole('row').filter({ hasText: app })).toHaveCount(count);
}
const ownRow = (page, app, dimension) => page.locator('.content-view').getByRole('row')
  .filter({ hasText: app }).filter({ hasText: dimension === 'api' ? '按网关' : '按资源' });

test.describe('功能: 应用权限 - 权限续期与删除界面', () => {
  for (const dimension of ['api', 'resource']) {
    test(`场景: ${dimension === 'api' ? '网关' : '资源'}维度权限取消不变且续期删除仅影响目标`, async ({ page }) => {
      const app = `bddui${Date.now().toString(36)}`;
      const resourceName = createTestIdentifier('bdd_ui_permission');
      await navigateToGatewayPage(page, getGatewayId(), '应用权限');
      try {
        await createGatewayPermission(page, getGatewayId(), { bkAppCode: app, resourceName, expireDays: 180 });
        const initial = await ownPermissions(page, app);
        expect(initial).toHaveLength(2);
        const target = initial.find(p => p.grant_dimension === dimension);
        const sibling = initial.find(p => p.grant_dimension !== dimension);
        expect(target).toBeTruthy();
        expect(sibling).toBeTruthy();
        expect(target.renewable).toBe(true);
        await openOwnRows(page, app);
        const row = ownRow(page, app, dimension);
        await expect(row).toHaveCount(1);
        const changes = [];
        const observe = r => {
          if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(r.method()) && /^\/backend\/gateways\/\d+\/permissions\//.test(new URL(r.url()).pathname)) {
            changes.push(r);
          }
        };
        page.on('request', observe);
        try {
          await row.getByRole('button', { name: '续期', exact: true }).click();
          let dialog = getActiveDialog(page);
          await expect(dialog).toContainText(app);
          await dialog.getByText('12个月', { exact: true }).click();
          await dialog.getByRole('button', { name: '取消', exact: true }).click();
          await expect(dialog).toBeHidden();
          await row.getByRole('button', { name: '删除', exact: true }).click();
          dialog = getActiveDialog(page);
          await expect(dialog).toContainText(dimension === 'api' ? '按网关' : '按资源');
          await dialog.getByRole('button', { name: '取消', exact: true }).click();
          await expect(dialog).toBeHidden();
          expect(changes, 'Cancelling both operations must send no permission mutation').toHaveLength(0);
          expect((await ownPermissions(page, app)).map(permissionState)).toEqual(initial.map(permissionState));

          await row.getByRole('button', { name: '续期', exact: true }).click();
          dialog = getActiveDialog(page);
          await dialog.getByText('12个月', { exact: true }).click();
          const [renewed] = await Promise.all([
            page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/gateways/${getGatewayId()}/permissions/app-permissions/renew/`) && r.request().method() === 'POST'),
            dialog.getByRole('button', { name: '确定', exact: true }).click(),
          ]);
          expect(renewed.ok(), await renewed.text()).toBe(true);
          expect(renewed.request().postDataJSON()).toEqual({
            gateway_dimension_ids: dimension === 'api' ? [target.id] : [],
            resource_dimension_ids: dimension === 'resource' ? [target.id] : [],
            expire_days: 360,
          });
          expect(changes.length).toBe(1);
          expect(changes[0] === renewed.request()).toBe(true);
          const afterRenewal = await ownPermissions(page, app);
          const updated = afterRenewal.find(p => keyOf(p) === keyOf(target));
          expect(afterRenewal).toHaveLength(2);
          expect(updated.expires, 'A finite renewal must not silently become permanent').toBeTruthy();
          expect(Date.parse(updated.expires)).toBeGreaterThan(Date.parse(target.expires));
          expect(Date.parse(updated.expires) - Date.parse(target.expires)).toBeGreaterThanOrEqual(359 * dayMs);
          expect(Date.parse(updated.expires) - Date.parse(target.expires)).toBeLessThanOrEqual(361 * dayMs);
          expect(permissionState(afterRenewal.find(p => keyOf(p) === keyOf(sibling)))).toEqual(permissionState(sibling));
          await openOwnRows(page, app);
          await expect(ownRow(page, app, dimension).getByRole('button', { name: '续期', exact: true })).toBeDisabled();
          await ownRow(page, app, dimension).getByRole('button', { name: '删除', exact: true }).click();
          dialog = getActiveDialog(page);
          await expect(dialog).toContainText(app);
          await expect(dialog).toContainText(dimension === 'api' ? '按网关' : '按资源');
          const path = `/gateways/${getGatewayId()}/permissions/app-${dimension === 'api' ? 'gateway' : 'resource'}-permissions/delete/`;
          const [removed] = await Promise.all([
            page.waitForResponse(r => new URL(r.url()).pathname.endsWith(path) && r.request().method() === 'DELETE'),
            dialog.getByRole('button', { name: '确定', exact: true }).click(),
          ]);
          expect(removed.ok(), await removed.text()).toBe(true);
          expect(new URL(removed.url()).searchParams.getAll('ids')).toEqual([String(target.id)]);
          await expect(ownRow(page, app, dimension)).toHaveCount(0);
          await expect(ownRow(page, app, sibling.grant_dimension)).toHaveCount(1);
          const remaining = await ownPermissions(page, app);
          expect(remaining.map(permissionState)).toEqual([permissionState(sibling)]);
          await openOwnRows(page, app, 1);
          await expect(ownRow(page, app, dimension)).toHaveCount(0);
          await expect(ownRow(page, app, sibling.grant_dimension)).toHaveCount(1);
          expect((await ownPermissions(page, app)).map(permissionState)).toEqual([permissionState(sibling)]);
          expect(changes.length, 'Only one renewal and one deletion through the final refresh').toBe(2);
          expect(changes[1] === removed.request()).toBe(true);
        } finally {
          page.off('request', observe);
        }
      } finally {
        try {
          await cleanupPermissionsByAppCode(page, getGatewayId(), app);
          expect(await ownPermissions(page, app), 'Only this test app permissions must be fully cleaned').toEqual([]);
        }
        finally { await cleanupResourcesByName(page, getGatewayId(), resourceName); }
      }
    });
  }
});
