// @generated from: test-bdd/cases/11-权限审批/01-权限审批.md
// Browser-only approval fixtures. Never handles real applications or grants.
const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, getGatewayId, getActiveDialog } = require('../../runtime/helpers');

async function fixture(page, testInfo) {
  const gatewayId = getGatewayId();
  const prefix = `/backend/gateways/${gatewayId}/permissions/`;
  const applications = [910001, 910002].map((id, index) => ({
    id, bk_app_code: `bdd_mock_app_${index}`, resource_ids: [], status: 'pending',
    reason: `bdd-mock-reason-${index}`, expire_days: 30, grant_dimension: 'api',
    created_time: new Date().toISOString(), expire_days_display: '30天', grant_dimension_display: '按网关', applied_by: '',
  }));
  const writes = [];
  const queries = [];
  let handled;
  // Fail closed for every permission write, including accidental cross-gateway
  // requests. Only the exact run-gateway approval POST receives a mock response.
  await page.route(url => /^\/backend\/gateways\/[^/]+\/permissions\//.test(url.pathname), async route => {
    const request = route.request();
    const url = new URL(request.url());
    const respond = data => route.fulfill({ status: 200, contentType: 'application/json',
      body: JSON.stringify({ code: 0, data }) });
    if (request.method() !== 'GET') {
      if (request.method() !== 'POST' || url.pathname !== `${prefix}app-permission-apply/approval/`) {
        await route.abort('blockedbyclient');
        throw new Error(`Unexpected permission write blocked: ${request.method()} ${url.pathname}`);
      }
      const payload = request.postDataJSON();
      writes.push(payload);
      if (payload.ids?.length !== 1 || payload.ids[0] !== applications[0].id
        || !['approved', 'rejected'].includes(payload.status)) {
        await route.abort('blockedbyclient');
        throw new Error('Unexpected approval payload blocked');
      }
      handled = payload;
      return respond(null);
    }
    if (url.pathname === `${prefix}app-permission-apply/`) {
      queries.push(Object.fromEntries(url.searchParams));
      const app = url.searchParams.get('bk_app_code');
      const rows = applications.filter(row => row.id !== handled?.ids[0] && (!app || row.bk_app_code === app));
      return respond({ count: rows.length, results: rows });
    }
    if (url.pathname === `${prefix}app-permission-records/`) {
      const rows = handled ? [{ ...applications[0], ...handled, id: applications[0].id,
        applied_time: applications[0].created_time, handled_by: '', handled_time: new Date().toISOString(), handled_resources: [] }] : [];
      return respond({ count: rows.length, results: rows });
    }
    return route.fallback();
  });
  testInfo.annotations.push({ type: 'mock', description:
    'Browser-only permission applications, approval POST and history list. No real approval, grant, persistence or applicant identity coverage. All unexpected permission writes are blocked.' });
  await page.goto(`${BASE_URL.replace(/\/$/, '')}/${gatewayId}/permission/apply`);
  await expect(page).toHaveURL(new RegExp(`/${gatewayId}/permission/apply$`));
  for (const application of applications) await expect(page.locator('tr').filter({ hasText: application.bk_app_code })).toBeVisible();
  return { gatewayId, prefix, applications, writes, queries };
}

test.describe('功能: 权限审批 - 权限审批管理', () => {
  for (const [title, path, endpoint, heading] of [
    ['待审批', 'apply', 'app-permission-apply', '批量审批'],
    ['审批历史', 'record', 'app-permission-records', '审批状态'],
  ]) {
    test(`场景: 真实${title}列表与响应一致`, async ({ page }) => {
      const id = getGatewayId();
      const [response] = await Promise.all([
        page.waitForResponse(r => new URL(r.url()).pathname === `/backend/gateways/${id}/permissions/${endpoint}/`
          && r.request().method() === 'GET'),
        page.goto(new URL(`/${id}/permission/${path}`, BASE_URL).href),
      ]);
      expect(response.status()).toBe(200);
      const { results, count } = (await response.json()).data;
      expect(results).toEqual(expect.any(Array));
      expect(count).toBeGreaterThanOrEqual(results.length);
      await expect(page).toHaveURL(url => url.pathname === `/${id}/permission/${path}`);
      const view = page.locator('.content-view');
      await expect(view).toContainText(heading);
      if (count === 0) {
        await expect(view.getByText(/^(暂无数据|搜索结果为空)$/).first()).toBeVisible();
      } else {
        expect(results[0].bk_app_code).toBeTruthy();
        await expect(view.getByText(results[0].bk_app_code, { exact: true }).first()).toBeVisible();
      }
    });
  }

  test('场景: 查看审批列表并精确筛选（模拟）', async ({ page }, testInfo) => {
    const data = await fixture(page, testInfo);
    const search = page.getByPlaceholder('请输入应用 ID', { exact: true });
    const filtered = page.waitForResponse(res => new URL(res.url()).pathname === `${data.prefix}app-permission-apply/`
      && new URL(res.url()).searchParams.get('bk_app_code') === data.applications[0].bk_app_code);
    await search.fill(data.applications[0].bk_app_code);
    await filtered;
    expect(data.queries.at(-1).bk_app_code).toBe(data.applications[0].bk_app_code);
    await expect(page.locator('tr').filter({ hasText: data.applications[0].bk_app_code })).toBeVisible();
    await expect(page.locator('tr').filter({ hasText: data.applications[1].bk_app_code })).toHaveCount(0);
    const restored = page.waitForResponse(res => new URL(res.url()).pathname === `${data.prefix}app-permission-apply/`
      && !new URL(res.url()).searchParams.get('bk_app_code'));
    await search.fill('');
    await restored;
    await expect(page.locator('tr').filter({ hasText: data.applications[1].bk_app_code })).toBeVisible();
    expect(data.writes).toHaveLength(0);
  });

  for (const [status, button, label] of [['approved', '全部通过', '全部通过'], ['rejected', '全部驳回', '全部驳回']]) {
    test(`场景: ${label}提交准确单据并更新列表和历史（模拟）`, async ({ page }, testInfo) => {
      const data = await fixture(page, testInfo);
      const application = data.applications[0];
      const row = page.locator('tr').filter({ hasText: application.bk_app_code });
      await row.getByRole('button', { name: button, exact: true }).click();
      const dialog = getActiveDialog(page);
      const comment = `bdd-mock-${status}-comment`;
      await dialog.getByPlaceholder('请输入备注', { exact: true }).fill(comment);
      const submitted = page.waitForResponse(res => new URL(res.url()).pathname === `${data.prefix}app-permission-apply/approval/`
        && res.request().method() === 'POST');
      await dialog.getByRole('button', { name: '确定', exact: true }).click();
      expect((await submitted).status()).toBe(200);
      expect(data.writes).toEqual([{ ids: [application.id], status, comment, part_resource_ids: {} }]);
      await expect(dialog).toBeHidden();
      await expect(row).toHaveCount(0);
      await expect(page.locator('tr').filter({ hasText: data.applications[1].bk_app_code })).toBeVisible();
      await page.goto(`${BASE_URL.replace(/\/$/, '')}/${data.gatewayId}/permission/record`);
      await expect(page).toHaveURL(new RegExp(`/${data.gatewayId}/permission/record$`));
      const history = page.locator('tr').filter({ hasText: application.bk_app_code });
      await expect(history).toBeVisible();
      await expect(history).toContainText(label);
      expect(data.writes).toHaveLength(1);
    });
  }

  test('场景: 审批通过 (read-only verification)', async () => {
    test.skip(true, '缺少本次测试专属的申请方应用和待审批申请；模拟 UI 测试不能证明真实权限生效');
  });

  test('场景: 审批驳回 (read-only verification)', async () => {
    test.skip(true, '缺少本次测试专属的申请方应用和待审批申请；不操作共享申请');
  });
});
