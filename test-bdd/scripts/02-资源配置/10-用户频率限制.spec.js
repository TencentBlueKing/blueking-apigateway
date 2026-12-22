// @generated from: test-bdd/cases/02-资源配置/10-用户频率限制.md
const { test, expect } = require('../../runtime/bdd-test');
const {
  getActiveSideslider, getGatewayId, getPluginBindingItemByText, getTableRowByText,
  navigateToGatewayPage, pageApiDelete, pageApiGet, pageApiPost, unwrapApiData, unwrapApiResults, waitForBackendRequests,
} = require('../../runtime/helpers');
const { createOwnedResource } = require('../../runtime/test-data');

const code = 'bk-resource-user-rate-limit';
const tokens = row => row.locator('.bk-form-item').filter({ hasText: '次数' }).locator('input');

test.describe('功能: 资源配置 - 用户频率限制', () => {
  let resource, scopePath, configPath, username;

  function rates(defaultTokens, userTokens) {
    return {
      __default: [{ period: 60, tokens: defaultTokens }],
      [username]: [{ period: 90, tokens: userTokens }],
    };
  }

  async function openEditor(page) {
    const item = getPluginBindingItemByText(page, '用户频率限制');
    await item.hover();
    await item.locator('.icon-ag-edit-line').click();
    const form = getActiveSideslider(page);
    const defaults = form.locator('.rate-limit-card').filter({ hasText: '默认用户频率限制' });
    await expect(defaults).toBeVisible();
    return {
      defaultTokens: tokens(defaults),
      specials: form.locator('.special-rate-limit-row'),
      confirm: form.getByRole('button', { name: '确定', exact: true }),
    };
  }

  async function readRates(page) {
    const bindings = unwrapApiResults(await pageApiGet(page, scopePath));
    const matches = bindings.filter(item => item.code === code);
    expect(matches).toHaveLength(1);
    return matches[0].config.rates;
  }

  async function save(page, editor, expected) {
    const [response] = await Promise.all([
      page.waitForResponse(r => r.request().method() === 'PUT' && new URL(r.url()).pathname.endsWith(configPath)),
      editor.confirm.click(),
    ]);
    expect(response.status(), await response.text()).toBe(200);
    await expect(editor.defaultTokens).toBeHidden();
    expect(await readRates(page)).toEqual(expected);
  }

  test.beforeEach(async ({ page }) => {
    const gatewayId = getGatewayId();
    await navigateToGatewayPage(page, gatewayId, '资源配置', '/resource/setting');
    resource = await createOwnedResource(page, gatewayId);
    username = unwrapApiData(await pageApiGet(page, '/accounts/userinfo/')).username;
    expect(username).toMatch(/\S/);
    const plugins = `/gateways/${gatewayId}/plugins/`;
    const catalog = unwrapApiResults(await pageApiGet(page, plugins, {
      scope_type: 'resource', scope_id: resource.id, keyword: code,
    }));
    const type = catalog.find(item => item.code === code);
    expect(type, '资源插件目录应包含用户频率限制').toBeDefined();
    scopePath = `${plugins}resource/${resource.id}/`;
    const configs = `${scopePath}${code}/configs/`;
    const created = await pageApiPost(page, configs, {
      type_id: type.id, name: type.name, yaml: JSON.stringify({ rates: rates(100, 15) }),
    });
    expect(created.status).toBe(201);
    configPath = `${configs}${unwrapApiData(created).id}/`;
    await page.reload();
    const row = getTableRowByText(page, resource.name);
    await row.getByRole('button').filter({ hasText: /^\s*1\s*$/ }).click();
  });

  test.afterEach(async ({ page }) => {
    if (resource) await pageApiDelete(page, `/gateways/${getGatewayId()}/resources/${resource.id}/`);
    resource = undefined;
  });

  test('场景: 分别修改默认和特殊用户次数并保留自定义周期', async ({ page }) => {
    const editor = await openEditor(page);
    await expect(editor.defaultTokens).toHaveValue('100');
    await expect(tokens(editor.specials)).toHaveValue('15');
    await editor.defaultTokens.fill('120');
    await tokens(editor.specials).fill('25');
    await save(page, editor, rates(120, 25));

    const reopened = await openEditor(page);
    await expect(reopened.defaultTokens).toHaveValue('120');
    await expect(tokens(reopened.specials)).toHaveValue('25');
  });

  test('场景: 克隆后未选择用户时拒绝保存，删除特殊规则后仅保留默认规则', async ({ page }) => {
    const editor = await openEditor(page);
    const rows = editor.specials;
    await rows.locator('.icon-ag-copy').click();
    await expect(rows).toHaveCount(2);
    await expect(tokens(rows.last())).toHaveValue('15');
    const writes = [];
    const observe = request => {
      if (request.method() === 'PUT' && new URL(request.url()).pathname.endsWith(configPath)) writes.push(request);
    };
    page.on('request', observe);
    try {
      await editor.confirm.click();
      await expect(rows.last().getByText('请选择用户', { exact: true })).toBeVisible();
      await waitForBackendRequests(page);
      expect(writes).toHaveLength(0);
    } finally {
      page.off('request', observe);
    }
    expect(await readRates(page)).toEqual(rates(100, 15));

    await rows.last().locator('.icon-ag-delet').click();
    await expect(rows).toHaveCount(1);
    await rows.locator('.icon-ag-delet').click();
    await expect(rows).toHaveCount(0);
    await save(page, editor, { __default: [{ period: 60, tokens: 100 }] });
    const reopened = await openEditor(page);
    await expect(reopened.specials).toHaveCount(0);
  });
});
