// @generated from: test-bdd/cases/02-资源配置/11-认证方式与表头联动.md
const { test, expect } = require('../../runtime/bdd-test');
const {
  BASE_URL, pageApiGet, pageApiPatch, pageApiPut, unwrapApiData, waitForBackendRequests,
} = require('../../runtime/helpers');
const { createOwnedGateway, createOwnedResource, deleteOwnedGateway } = require('../../runtime/test-data');

test.describe('功能: 资源配置 - 认证方式与表头联动', () => {
  let gateway;
  const root = () => `/gateways/${gateway.id}/`;
  const listUrl = query => new URL(`/${gateway.id}/resource/setting${query}`, BASE_URL).href;

  test.beforeEach(async ({ page }) => {
    await page.goto(BASE_URL);
    gateway = await createOwnedGateway(page);
  });
  test.afterEach(async ({ page }) => {
    if (gateway) await deleteOwnedGateway(page, gateway);
    gateway = undefined;
  });

  async function setProtocol(page, enabled) {
    await pageApiPatch(page, root(), { oauth2_app_enabled: enabled });
    expect(unwrapApiData(await pageApiGet(page, root())).oauth2_app_enabled).toBe(enabled);
  }

  async function seed(page, type, method = 'GET') {
    const resource = await createOwnedResource(page, gateway.id);
    await pageApiPut(page, `${root()}resources/${resource.id}/`, {
      ...resource.payload, method, allow_apply_permission: false,
      auth_config: {
        auth_verified_required: !['none', 'app'].includes(type),
        app_verified_required: ['app', 'oauth'].includes(type),
        resource_perm_required: false,
        oauth2_personal_client_enabled: type === 'personal',
        oauth2_public_client_enabled: type === 'public',
      },
    });
    return resource;
  }

  const filterIcon = (page, key) => page.locator(`th[data-colkey="${key}"]:visible .t-table__filter-icon`).first();
  async function toggle(page, key, labels) {
    await filterIcon(page, key).click();
    const popup = page.locator('.t-table__filter-pop-content:visible');
    for (const label of labels) await popup.getByText(label, { exact: true }).click();
    await popup.locator('.t-table__filter--bottom-buttons .t-button--theme-primary').click();
  }

  async function checkList(page, action, expected, types, method = null) {
    const matches = url => {
      const params = url.searchParams;
      const auth = params.getAll('auth_type');
      return params.get('method') === method
        && (types ? auth.length === 1 && auth[0].split(',').sort().join(',') === types : auth.length === 0);
    };
    const [response] = await Promise.all([
      page.waitForResponse(r => {
        const url = new URL(r.url());
        return url.pathname === `/backend${root()}resources/` && !url.searchParams.has('no_page') && matches(url);
      }),
      action(),
    ]);
    expect(response.status()).toBe(200);
    const { data } = await response.json();
    expect(data.count).toBe(expected.length);
    expect(data.results.map(r => r.id).sort()).toEqual(expected.map(r => r.id).sort());
    const rows = page.locator('.primary-table-wrapper tbody tr:visible').filter({ has: page.locator('td:not([colspan])') });
    await expect(rows).toHaveCount(expected.length);
    for (const item of expected) await expect(rows.getByText(item.name, { exact: true })).toBeVisible();
    return matches;
  }

  test('场景: V2 认证多选与请求方法取交集并在刷新后保留', async ({ page }) => {
    await setProtocol(page, true);
    const app = await seed(page, 'app');
    const post = await seed(page, 'none', 'POST');
    // A second POST outside the selected auth types catches a lost auth filter.
    const oauth = await seed(page, 'oauth', 'POST');
    await checkList(page, () => page.goto(listUrl('')), [app, post, oauth], '');
    const auth = await checkList(page, () => toggle(page, 'auth_config', ['应用认证', '不认证']), [app, post], 'app,none');
    await expect(page).toHaveURL(auth);
    const method = () => toggle(page, 'method', ['POST']);
    const both = await checkList(page, method, [post], 'app,none', 'POST');
    await expect(page).toHaveURL(both);
    await checkList(page, () => page.reload(), [post], 'app,none', 'POST');
    await expect(page).toHaveURL(both);
    await checkList(page, method, [app, post], 'app,none');
    await expect(page).toHaveURL(auth);
  });

  test('场景: V2 用户认证链接清洗无效值并区分三类用户认证', async ({ page }) => {
    await setProtocol(page, true);
    const personal = await seed(page, 'personal');
    const client = await seed(page, 'public');
    const oauth = await seed(page, 'oauth');
    const valid = await checkList(page, () => page.goto(listUrl('?auth_type=personal,invalid,public,personal')),
      [personal, client], 'personal,public');
    await expect(page).toHaveURL(valid);
    for (const [type, expected] of [['personal', personal], ['public', client], ['oauth', oauth]]) {
      await checkList(page, () => page.goto(listUrl(`?auth_type=${type}`)), [expected], type);
    }
  });

  test('场景: V1 忽略旧链接中的认证条件并保留方法筛选', async ({ page }) => {
    await setProtocol(page, false);
    const get = await seed(page, 'app');
    await seed(page, 'none', 'POST');
    const leaked = [];
    page.on('request', request => {
      const url = new URL(request.url());
      if (url.pathname === `/backend${root()}resources/` && url.searchParams.has('auth_type')) leaked.push(url.search);
    });
    await checkList(page, () => page.goto(listUrl('?method=GET&auth_type=none')), [get], '', 'GET');
    await waitForBackendRequests(page);
    await expect(page.locator('th[data-colkey="auth_config"]:visible')).toHaveCount(0);
    expect(leaked).toEqual([]);
  });
});
