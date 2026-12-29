// @generated from: test-bdd/cases/01-网关管理/01-创建网关.md
// @generated-date: 2026-10-14
const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, createTestName, getSessionUsername, pageApiGet, unwrapApiData, waitForBackendRequests } = require('../../runtime/helpers');
const { deleteOwnedGateway } = require('../../runtime/test-data');

test.describe('功能: 网关管理 - 创建网关', () => {
  let ownedGateway;
  test.beforeEach(async ({ page }) => {
    await page.goto(`${BASE_URL.replace(/\/$/, '')}/create-gateway`);
    await expect(page.getByRole('button', { name: '确定', exact: true })).toBeVisible();
  });
  test.afterEach(async ({ page }) => {
    if (ownedGateway) await deleteOwnedGateway(page, ownedGateway);
    ownedGateway = undefined;
  });

  async function createGateway(page, isPublic, { ai = false, fromProgrammable = false } = {}) {
    const username = await getSessionUsername(page.request);
    expect(username, 'Creating a gateway requires an authenticated user').toBeTruthy();
    const suffix = createTestName('bdd-ui');
    const nameInput = page.locator('input[placeholder*="小写字母"]');
    await nameInput.fill(suffix);
    const activeType = page.locator('.type-wrapper .item.active');
    if (ai && !fromProgrammable) {
      await page.locator('.type-wrapper').getByText('AI 网关', { exact: true }).click();
    }
    await expect(activeType.getByText(ai ? 'AI 网关' : 'API 网关', { exact: true })).toBeVisible();
    await expect(nameInput).toHaveValue(suffix);
    const displayName = `BDD ${suffix}`;
    await page.getByPlaceholder('请输入网关展示名', { exact: true }).fill(displayName);
    const toggle = page.locator('.bk-switcher');
    await expect(toggle).toBeVisible();
    const checked = await toggle.getAttribute('class');
    if (Boolean(checked.includes('is-checked')) !== isPublic) await toggle.click();
    const pending = page.waitForResponse(r => r.url().endsWith('/backend/gateways/') && r.request().method() === 'POST');
    await page.getByRole('button', { name: '确定', exact: true }).click();
    const response = await pending;
    expect(response.status(), await response.text()).toBe(201);
    const id = (await response.json()).data.id;
    ownedGateway = { id, name: ai ? `bkai-${suffix}` : suffix };
    const payload = response.request().postDataJSON();
    expect(payload).not.toHaveProperty('programmable_gateway_git_info');
    expect(payload).not.toHaveProperty('extra_info');
    expect(payload.kind).toBe(ai ? 2 : 0);
    const detail = unwrapApiData(await pageApiGet(page, `/gateways/${id}/`));
    expect(detail.name).toBe(ownedGateway.name);
    expect(detail.display_name).toBe(displayName);
    expect(detail.maintainers).toContain(username);
    expect(detail.is_public).toBe(isPublic);
    expect(Number(detail.kind)).toBe(ai ? 2 : 0);
    return detail;
  }

  test('场景: 创建普通网关', async ({ page }) => { await createGateway(page, true); });
  test('场景: 创建私有网关', async ({ page }) => { await createGateway(page, false); });
  test('场景: 创建AI网关并自动添加前缀', async ({ page }) => { await createGateway(page, false, { ai: true }); });
  test.describe('可编程网关表单校验', () => {
    test.use({ expectedPageErrors: ['请填写网关 ID', '/xxx.git'] });
    for (const ai of [false, true]) {
      test(`场景: 企业版从可编程网关切换至${ai ? 'AI' : '普通'}网关不提交残留 Git 信息`, async ({ page }) => {
        const env = unwrapApiData(await pageApiGet(page, '/settings/env-vars/'));
        expect(env.EDITION).toBeTruthy();
        test.skip(env.EDITION !== 'ee', '仅企业版新建可编程网关提供 Git 地址表单');
        const types = page.locator('.type-wrapper');
        await types.getByText('可编程网关', { exact: true }).click();
        const repo = page.getByPlaceholder('http(s)://xxx.git', { exact: true });
        await repo.fill('https://bdd@example.invalid/gateway.git');
        await repo.blur();
        await expect(page.locator('.bk-form-error').filter({ hasText: '请输入正确的代码仓库地址' })).toBeVisible();
        await types.getByText(ai ? 'AI 网关' : 'API 网关', { exact: true }).click();
        await expect(repo).toHaveCount(0);
        await expect(types.locator('.item.active .type')).toHaveText(ai ? 'AI 网关' : 'API 网关');
        await createGateway(page, false, { ai, fromProgrammable: true });
      });
    }
  });

  test('场景: 创建可编程网关', async () => {
    test.skip(true, '需要可用代码仓库、开发语言及仓库访问凭证；不能用 example.com 声称发布成功');
  });
  test.describe('网关 ID 校验', () => {
    test.use({ expectedPageErrors: ['请填写网关 ID', '由小写字母、数字、连接符（-）组成，首字符必须是小写字母，长度大于3小于30个字符'] });
    test('场景: 名称校验', async ({ page }) => {
      const creates = [];
      page.on('request', request => {
        if (request.url().endsWith('/backend/gateways/') && request.method() === 'POST') creates.push(request);
      });
      const submit = page.getByRole('button', { name: '确定', exact: true });
      await submit.click();
      await expect(page.locator('.bk-form-error').filter({ hasText: '请填写网关 ID' })).toBeVisible();
      await page.getByPlaceholder('请输入网关展示名', { exact: true }).fill('BDD invalid name check');
      await page.locator('input[placeholder*="小写字母"]').fill('1234invalid');
      await submit.click();
      await expect(page.locator('.bk-form-error').filter({ hasText: /小写字母/ })).toBeVisible();
      await waitForBackendRequests(page);
      expect(creates).toHaveLength(0);
      await expect(page).toHaveURL(/\/create-gateway$/);
    });
  });
});
