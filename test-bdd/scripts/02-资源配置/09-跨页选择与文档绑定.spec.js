// @generated from: test-bdd/cases/02-资源配置/09-跨页选择与文档绑定.md
// Uses real run-owned resources and backend bodies. The race case delays one
// real response without replacing its body; no fabricated API responses.
const { test, expect } = require('../../runtime/bdd-test');
const {
  BASE_URL, getGatewayId, createTestIdentifier, createTestResource, getTableRowByText,
  pageApiGet, pageApiPut, cleanupResourcesByName, unwrapApiData, unwrapApiResults, selectDropdownOption,
} = require('../../runtime/helpers');
const template = require('../../fixtures/resource-openapi.json');
const base = BASE_URL.replace(/\/$/, '');
const root = () => `/gateways/${getGatewayId()}/resources/`;

async function pageResult(page, prefix, offset, action) {
  const pending = page.waitForResponse(response => {
    const url = new URL(response.url());
    return url.pathname === `/backend${root()}` && url.searchParams.get('offset') === String(offset)
      && url.searchParams.get('keyword') === prefix && (url.searchParams.get('order_by') || '-updated_time') === '-updated_time'
      && url.searchParams.get('limit') === '10' && !url.searchParams.has('no_page');
  });
  await action();
  const response = await pending;
  expect(response.status()).toBe(200);
  return (await response.json()).data;
}

function resourceRows(page) {
  return page.locator('.primary-table-wrapper:visible tbody tr')
    .filter({ has: page.getByRole('button', { name: '编辑', exact: true }) });
}

async function assertRows(page, expected, checked) {
  const rows = resourceRows(page);
  // Check order through the actual data rows, not checkbox totals alone.
  await expect(rows).toHaveCount(expected.length);
  for (let index = 0; index < expected.length; index++) {
    await expect(rows.nth(index).getByText(expected[index].name, { exact: true })).toBeVisible();
    const checkbox = rows.nth(index).locator('input[type=checkbox]');
    await expect(checkbox).toHaveCount(1);
    if (checked) await expect(checkbox).toBeChecked();
    else await expect(checkbox).not.toBeChecked();
  }
}

test.describe('功能: 资源配置 - 跨页选择与文档绑定', () => {
  test.setTimeout(150000);

  async function withTiedResources(page, verify) {
    const prefix = createTestIdentifier('bdd_pages');
    const names = Array.from({ length: 12 }, (_, index) => `${prefix}_${index}`);
    const resources = [];
    await page.goto(BASE_URL);
    try {
      for (const name of names) resources.push(await createTestResource(page, getGatewayId(), { name }));
      // One real batch update assigns exactly the same timestamp to all 12.
      await pageApiPut(page, `${root()}batch/`, { ids: resources.map(item => item.id),
        is_public: true, allow_apply_permission: false, is_update_labels: false, label_ids: [] });
      const expected = [...resources].sort((left, right) => right.id - left.id);
      await verify(prefix, expected);
    } finally {
      await cleanupResourcesByName(page, getGatewayId(), names);
    }
  }

  function assertTiedRows(rows, expected) {
    expect(rows.map(item => item.id)).toEqual(expected.map(item => item.id));
    expect(rows[0].updated_time).toBeTruthy();
    expect(new Set(rows.map(item => item.updated_time)).size).toBe(1);
  }

  test('场景: 同更新时间升序分页保持稳定ID次序（API）', async ({ page }) => {
    await withTiedResources(page, async (prefix, expected) => {
      const all = [];
      for (const offset of [0, 10]) {
        const data = unwrapApiData(await pageApiGet(page, root(), {
          keyword: prefix, order_by: 'updated_time', offset, limit: 10,
        }));
        expect(data.count).toBe(12);
        expect(data.results).toHaveLength(offset === 0 ? 10 : 2);
        all.push(...data.results);
      }
      assertTiedRows(all, expected);
    });
  });

  test('场景: 同更新时间降序分页保持选择和稳定ID次序', async ({ page }) => {
    await withTiedResources(page, async (prefix, expected) => {
      await page.goto(`${base}/${getGatewayId()}/resource/setting?keyword=${prefix}`);
      const pagination = page.locator('.primary-table-wrapper:visible .t-pagination');
      const size = pagination.locator('.t-select');
      // The table measures initial capacity. Explicitly select 10 rather than
      // relying on viewport size or persisted preferences.
      await expect(size).toBeVisible();
      if (!/^10\s*条\/页$/.test(await size.locator('input').inputValue())) {
        await pageResult(page, prefix, 0, async () => {
          expect(await selectDropdownOption(page, size, /^10\s*条\/页$/, '.t-select-option')).toBe(true);
        });
      }
      await page.getByRole('button', { name: '批量操作', exact: true }).click();
      await assertRows(page, expected.slice(0, 10), false);
      const header = page.locator('th[data-colkey="row-select"]:visible .custom-ag-table-checkbox');
      await header.click();
      await assertRows(page, expected.slice(0, 10), true);
      await expect(page.locator('.table-first-full-row .count')).toHaveText('10');
      const second = await pageResult(page, prefix, 10, () => pagination.locator('.t-pagination__number').filter({ hasText: /^2$/ }).click());
      expect(second.count).toBe(12);
      expect(second.results.map(item => item.id)).toEqual(expected.slice(10).map(item => item.id));
      await assertRows(page, expected.slice(10), false);
      await expect(header.locator('input')).not.toBeChecked();
      await expect(page.locator('.table-first-full-row .count')).toHaveText('10');
      const first = await pageResult(page, prefix, 0, () => pagination.locator('.t-pagination__number').filter({ hasText: /^1$/ }).click());
      expect(first.results.map(item => item.id)).toEqual(expected.slice(0, 10).map(item => item.id));
      await assertRows(page, expected.slice(0, 10), true);
      await expect(header.locator('input')).toBeChecked();
      await page.getByText('清除选择', { exact: true }).click();
      await assertRows(page, expected.slice(0, 10), false);
      await expect(page.getByRole('button', { name: '编辑资源', exact: true })).toBeDisabled();
      assertTiedRows([...first.results, ...second.results], expected);
    });
  });

  test('场景: 旧资源查询后返回不能覆盖新筛选结果', async ({ page }, testInfo) => {
    const prefix = createTestIdentifier('bdd_race');
    const names = [`${prefix}_old`, `${prefix}_new`];
    const pathPrefix = `/bdd/${prefix}/`;
    let releaseOld;
    const release = new Promise(resolve => { releaseOld = resolve; });
    const events = [];
    const heldBodies = [];
    const isOld = url => url.pathname === `/backend${root()}`
      && url.searchParams.get('path') === pathPrefix
      && !url.searchParams.get('keyword') && !url.searchParams.has('no_page');
    const handler = async route => {
      events.push('old-request');
      // Fetch the actual authorized backend response. Preserve its status,
      // headers and body verbatim; only browser delivery waits on the gate.
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      heldBodies.push((await response.json()).data);
      events.push('old-fetched');
      await release;
      await route.fulfill({ response });
      events.push('old-delivered');
    };
    await page.goto(BASE_URL);
    try {
      const old = await createTestResource(page, getGatewayId(), { name: names[0], path: `${pathPrefix}old/` });
      const current = await createTestResource(page, getGatewayId(), { name: names[1], path: `${pathPrefix}new/` });
      await page.route(isOld, handler);
      await page.goto(`${base}/${getGatewayId()}/resource/setting?path=${encodeURIComponent(pathPrefix)}`);
      await expect.poll(() => heldBodies.length, { timeout: 15000 }).toBeGreaterThan(0);
      for (const body of heldBodies) {
        expect(body.count).toBe(2);
        expect(body.results.map(row => row.id).sort((a, b) => a - b)).toEqual([old.id, current.id].sort((a, b) => a - b));
      }
      // The search control is outside the table loading mask. Use ordinary
      // clicks/typing so an unusable loading UI fails instead of being bypassed.
      const search = page.locator('.content-view .bk-search-select:visible').first();
      await search.click();
      await page.keyboard.type(current.name);
      const fresh = page.waitForResponse(response => {
        const url = new URL(response.url());
        return url.pathname === `/backend${root()}` && url.searchParams.get('path') === pathPrefix
          && url.searchParams.get('keyword') === current.name && !url.searchParams.has('no_page');
      });
      await page.keyboard.press('Enter');
      const freshResponse = await fresh;
      expect(freshResponse.status()).toBe(200);
      const freshBody = (await freshResponse.json()).data;
      expect(freshBody.count).toBe(1);
      expect(freshBody.results.map(row => row.id)).toEqual([current.id]);
      await expect(getTableRowByText(page, current.name)).toBeVisible();
      await expect(getTableRowByText(page, old.name)).toHaveCount(0);
      events.push('new-rendered');
      const stale = page.waitForResponse(response => isOld(new URL(response.url())));
      releaseOld();
      const oldResponse = await stale;
      expect(await oldResponse.finished()).toBeNull();
      await expect.poll(() => events.includes('old-delivered')).toBe(true);
      // Wait through the browser's response callbacks and Vue's render frame.
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      await expect(page).toHaveURL(url => url.searchParams.get('path') === pathPrefix
        && url.searchParams.get('keyword') === current.name);
      await expect(search).toContainText(current.name);
      await expect(getTableRowByText(page, current.name)).toBeVisible();
      await expect(getTableRowByText(page, old.name)).toHaveCount(0);
      await expect(resourceRows(page)).toHaveCount(1);
      expect(events.indexOf('old-request')).toBeLessThan(events.indexOf('new-rendered'));
      expect(events.indexOf('new-rendered')).toBeLessThan(events.indexOf('old-delivered'));
      await testInfo.attach('real-response-delivery-order', { body: JSON.stringify({
        events, gateway: getGatewayId(), path: pathPrefix, oldIds: heldBodies.map(body => body.results.map(row => row.id)),
        currentKeyword: current.name, currentIds: freshBody.results.map(row => row.id),
      }), contentType: 'application/json' });
    } finally {
      releaseOld();
      await page.unroute(isOld, handler);
      await cleanupResourcesByName(page, getGatewayId(), names);
    }
  });

  test('场景: Swagger文档导入绑定目标资源且不修改另一资源', async ({ page }) => {
    const names = [createTestIdentifier('bdd_doc_bind'), createTestIdentifier('bdd_doc_keep')];
    await page.goto(BASE_URL);
    try {
      const target = await createTestResource(page, getGatewayId(), { name: names[0] });
      const untouched = await createTestResource(page, getGatewayId(), { name: names[1] });
      const beforeOther = unwrapApiResults(await pageApiGet(page, `${root()}${untouched.id}/docs/`));
      const marker = `BDD document binding ${target.name}`;
      const document = structuredClone(template);
      const operation = document.paths['/bdd_import/'].get;
      operation.operationId = target.name;
      operation.description = marker;
      document.paths = { [target.path]: { get: operation } };
      await page.goto(`${base}/${getGatewayId()}/resource/import-doc`);
      await page.getByRole('radio', { name: /Swagger/ }).click();
      await page.locator('input[type=file]').setInputFiles({ name: 'owned-doc.json', mimeType: 'application/json',
        buffer: Buffer.from(JSON.stringify(document)) });
      await expect(page.locator('.monaco-editor .view-lines')).toContainText(target.name);
      await page.getByRole('button', { name: '下一步', exact: true }).click();
      const row = page.locator('.import-docs-container tr').filter({ hasText: target.path });
      await expect(row).toHaveCount(1);
      await expect(row).toContainText('GET');
      await expect(row).toContainText('新建');
      const submitted = page.waitForResponse(response => new URL(response.url()).pathname
        === `/backend/gateways/${getGatewayId()}/docs/import/by-swagger/` && response.request().method() === 'POST');
      await page.getByRole('button', { name: '确定导入', exact: true }).click();
      const response = await submitted;
      expect(response.ok(), await response.text()).toBe(true);
      const payload = response.request().postDataJSON();
      expect(payload.language).toBe('zh');
      expect(payload.selected_resource_docs.map(item => item.resource_name)).toEqual([target.name]);
      expect(JSON.parse(payload.swagger).paths[target.path].get.operationId).toBe(target.name);
      await expect(page).toHaveURL(new RegExp(`/${getGatewayId()}/resource/setting$`));
      const docs = unwrapApiResults(await pageApiGet(page, `${root()}${target.id}/docs/`));
      // The editor also returns templates for untranslated languages with a null ID.
      const saved = docs.filter(doc => doc.id !== null);
      expect(saved).toEqual([expect.objectContaining({
        id: expect.any(Number), language: 'zh', content: expect.stringContaining(marker),
      })]);
      expect(unwrapApiResults(await pageApiGet(page, `${root()}${untouched.id}/docs/`))).toEqual(beforeOther);
      const source = unwrapApiData(await pageApiGet(page, `${root()}${target.id}/`));
      expect(source).toMatchObject({ id: target.id, name: target.name, method: target.method, path: target.path });
    } finally {
      await cleanupResourcesByName(page, getGatewayId(), names);
    }
  });
});
