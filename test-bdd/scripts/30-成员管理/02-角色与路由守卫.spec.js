// @generated from: test-bdd/cases/30-成员管理/02-角色与路由守卫.md
// Browser-only response simulation; server authentication and membership are never modified.
const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, getGatewayId, pageApiGet, unwrapApiData } = require('../../runtime/helpers');
const base = BASE_URL.replace(/\/$/, '');

test.describe('功能: 成员管理 - 角色与路由守卫（模拟响应）', () => {
  let writes;
  test.beforeEach(async ({ page }) => {
    writes = [];
    await page.route('**/backend/gateways/**', async route => {
      if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(route.request().method())) {
        writes.push({ method: route.request().method(), path: new URL(route.request().url()).pathname });
        return route.abort('blockedbyclient');
      }
      return route.fallback();
    });
    await page.goto(BASE_URL);
    // Simulation can only restrict the real administrator of this run's gateway.
    const realRole = unwrapApiData(await pageApiGet(page, `/gateways/${getGatewayId()}/me/role/`));
    expect(realRole.role, 'Use the actual owner of the setup gateway; do not simulate elevation').toBe('administrator');
  });
  test.afterEach(async () => { expect(writes, 'Role UI tests must not submit gateway mutations').toEqual([]); });

  test('场景: 模拟运营者基本信息只读且拒绝成员管理直达', async ({ page }) => {
    const gatewayId = getGatewayId();
    let roleReads = 0;
    await page.route(`**/backend/gateways/${gatewayId}/me/role/`, async route => {
      if (route.request().method() !== 'GET') return route.fallback();
      roleReads += 1;
      await route.fulfill({ status: 200, json: { data: { role: 'operator' } } });
    });
    await page.goto(`${base}/${gatewayId}/basic-info`);
    await expect(page).toHaveURL(`${base}/${gatewayId}/basic-info`);
    await expect(page.locator('.content-view')).toContainText('基本信息');
    await expect(page.getByRole('button', { name: /^(停用|立即启用)$/ })).toHaveCount(0);
    await expect(page.locator('.header-info-description input, .header-info-description textarea')).toHaveCount(0);
    await expect(page.getByRole('button', { name: '新增成员', exact: true })).toHaveCount(0);
    const memberReads = [];
    const observe = request => {
      if (new URL(request.url()).pathname === `/backend/gateways/${gatewayId}/members/`) memberReads.push(request);
    };
    page.on('request', observe);
    try {
      // A full deep link must reject access rather than falling back as a home-page selection.
      await page.goto(`${base}/${gatewayId}/members`);
      await expect(page).toHaveURL(`${base}/${gatewayId}/not-found`);
      await expect(page.locator('.content-view .bk-exception-title').filter({ hasText: /^页面不存在$/ })).toBeVisible();
      await expect(page.getByRole('button', { name: '新增成员', exact: true })).toHaveCount(0);
      expect(memberReads, 'The denied members page must never mount').toHaveLength(0);
      expect(roleReads).toBeGreaterThanOrEqual(2);
    } finally {
      page.off('request', observe);
      // Leave the expected error page before the shared end-of-test production guard.
      await page.goto(`${base}/${gatewayId}/basic-info`);
      await expect(page).toHaveURL(`${base}/${gatewayId}/basic-info`);
    }
  });

  test('场景: 角色协议异常阻断业务页并可显式重试恢复', async ({ page }) => {
    const gatewayId = getGatewayId();
    let malformed = true;
    let roleReads = 0;
    await page.route(`**/backend/gateways/${gatewayId}/me/role/`, async route => {
      if (route.request().method() !== 'GET') return route.fallback();
      roleReads += 1;
      if (malformed) return route.fulfill({ status: 200, json: { data: { role: 'unknown-role' } } });
      // Recovery uses the actual server response, with unchanged authentication.
      return route.continue();
    });
    const memberReads = [];
    const observe = request => {
      if (new URL(request.url()).pathname === `/backend/gateways/${gatewayId}/members/`) memberReads.push(request);
    };
    page.on('request', observe);
    try {
      await page.goto(`${base}/${gatewayId}/members`);
      await expect(page).toHaveURL(new RegExp(`/${gatewayId}/load-error\\?`));
      expect(new URL(page.url()).searchParams.get('retry')).toBe(`/${gatewayId}/members`);
      await expect(page.locator('.content-view .bk-exception-title').filter({ hasText: /^网关加载失败$/ })).toBeVisible();
      await expect(page.getByRole('button', { name: '新增成员', exact: true })).toHaveCount(0);
      expect(memberReads, 'A failed role query must not mount the members page').toHaveLength(0);
      const beforeRetry = roleReads;
      malformed = false;
      await page.getByRole('button', { name: '重试', exact: true }).click();
      await expect(page).toHaveURL(`${base}/${gatewayId}/members`);
      await expect(page.getByRole('button', { name: '新增成员', exact: true })).toBeVisible();
      expect(roleReads).toBeGreaterThan(beforeRetry);
      await expect.poll(() => memberReads.length).toBeGreaterThan(0);
    } finally { page.off('request', observe); }
  });
});
