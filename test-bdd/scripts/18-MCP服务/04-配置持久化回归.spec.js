// @generated from: test-bdd/cases/18-MCP服务/04-配置持久化回归.md
const { test, expect } = require('../../runtime/bdd-test');
const {
  BASE_URL, getActiveSideslider, getGatewayId, createTestName, createTestMcpServer,
  pageApiGet, pageApiPatch, pageApiDelete, unwrapApiData, unwrapApiResults,
} = require('../../runtime/helpers');

const serverPath = server => `/gateways/${getGatewayId()}/mcp-servers/${server.id}/`;
const detailUrl = server => `${BASE_URL.replace(/\/$/, '')}/${getGatewayId()}/mcp/detail/${server.id}`;

async function removeOwnedServer(page, server, name) {
  if (!server) return;
  const detail = unwrapApiData(await pageApiGet(page, serverPath(server)));
  expect(detail.name, 'Only remove this scenario\'s MCP Server').toBe(name);
  await pageApiPatch(page, `${serverPath(server)}status/`, { status: 0 });
  await pageApiDelete(page, serverPath(server));
  const rows = unwrapApiResults(await pageApiGet(page, `/gateways/${getGatewayId()}/mcp-servers/`, { keyword: name }));
  expect(rows.some(row => row.id === server.id)).toBe(false);
}

async function prepareEditor(page, server) {
  await page.goto(detailUrl(server));
  // The edit button mounts before the detail request supplies the server ID.
  const info = page.locator('.server-info');
  await expect(info.locator('.title')).toContainText(server.name);
  await info.getByRole('button', { name: '编辑', exact: true }).click();
  const slider = getActiveSideslider(page);
  await expect(slider.getByPlaceholder('请输入小写字母、数字、连字符(-)', { exact: true })).toHaveValue(server.name);
  await expect(slider).toContainText('已选1条');
  return slider;
}

async function saveEditor(page, slider, server) {
  const [response] = await Promise.all([
    page.waitForResponse(r => new URL(r.url()).pathname === `/backend${serverPath(server)}` && r.request().method() === 'PATCH'),
    slider.getByRole('button', { name: '确定', exact: true }).click(),
  ]);
  expect(response.status(), await response.text()).toBe(204);
  const payload = response.request().postDataJSON();
  for (const key of ['name', 'stage_id', 'url']) expect(payload).not.toHaveProperty(key);
  await expect(slider).toBeHidden();
  return payload;
}

test.describe('功能: MCP服务 - 配置持久化回归', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    // Only the unrelated remote Prompt catalogue is simulated. Server CRUD,
    // tool metadata and persistence remain real; these tests claim no Prompt coverage.
    testInfo.annotations.push({ type: 'mock-boundary', description: '仅远程 Prompt 候选列表返回空数组，隔离外部服务；MCP 配置/工具读写均为真实接口' });
    await page.route(url => url.pathname.endsWith('/mcp-servers/-/remote-prompts/'), route =>
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ data: { prompts: [] } }) }));
    await page.goto(BASE_URL);
  });

  for (const mode of ['protocol', 'tool-alias']) {
    test(`场景: ${mode === 'protocol' ? '连接协议与原始响应独立保存并回显' : '编辑描述保留工具别名和资源映射'}`, async ({ page }) => {
      const name = createTestName('bdd-mcp-reg');
      let server;
      try {
        // Reuse the already-published setup snapshot without republishing any stage.
        server = await createTestMcpServer(page, getGatewayId(), { name, ensurePublished: false });
        let before = unwrapApiData(await pageApiGet(page, serverPath(server)));
        const categories = unwrapApiData(await pageApiGet(page, `/gateways/${getGatewayId()}/mcp-servers/-/categories/`));
        expect(categories.length, 'Editing requires an existing category; do not mutate the global catalogue').toBeGreaterThan(0);
        const categoryId = categories[0].id;
        const setup = { description: before.description, category_ids: [categoryId] };
        if (mode === 'tool-alias') {
          const alias = 'regtool';
          expect(before.name.length + alias.length).toBeLessThanOrEqual(64);
          expect(before.resource_names).toHaveLength(1);
          Object.assign(setup, { resource_names: before.resource_names, tool_names: [alias] });
        }
        await pageApiPatch(page, serverPath(server), setup);
        before = unwrapApiData(await pageApiGet(page, serverPath(server)));
        const slider = await prepareEditor(page, before);
        const description = `BDD saved description ${Date.now()}`;
        const descriptionInput = slider.getByPlaceholder('请输入10-2048个字符的描述', { exact: true });
        await expect(descriptionInput).toHaveValue(before.description);
        await descriptionInput.fill(description);
        await descriptionInput.blur();
        await expect(descriptionInput).toHaveValue(description);
        if (mode === 'protocol') {
          expect(before.protocol_type).toBe('sse');
          expect(before.raw_response_enabled).toBe(false);
          await slider.getByText('Streamable HTTP', { exact: true }).click();
          await slider.locator('.bk-form-item').filter({ has: page.getByText('是否返回原始响应', { exact: true }) }).locator('.bk-switcher').click();
        } else {
          await expect(slider.locator('.result-preview')).toContainText('regtool');
        }
        const payload = await saveEditor(page, slider, server);
        expect(payload.description).toBe(description);
        const saved = unwrapApiData(await pageApiGet(page, serverPath(server)));
        expect(saved.description).toBe(description);
        expect(saved.resource_names).toEqual(before.resource_names);
        expect(saved.tool_names).toEqual(before.tool_names);
        expect(saved.categories.map(item => item.id)).toContain(categoryId);
        expect(saved.oauth2_public_client_enabled).toBe(before.oauth2_public_client_enabled);
        expect(saved.oauth2_personal_client_enabled).toBe(before.oauth2_personal_client_enabled);
        if (mode === 'protocol') {
          expect(payload.protocol_type).toBe('streamable_http');
          expect(saved.protocol_type).toBe('streamable_http');
          expect(payload.raw_response_enabled).toBe(true);
          expect(saved.raw_response_enabled).toBe(true);
          expect(saved.url).toMatch(/\/mcp\/?$/);
        } else {
          expect(payload.resource_names).toEqual(before.resource_names);
          expect(payload.tool_names).toEqual(['regtool']);
          const tools = unwrapApiResults(await pageApiGet(page, `${serverPath(server)}tools/`));
          expect(tools.some(tool => tool.tool_name === 'regtool' && tool.name === before.resource_names[0])).toBe(true);
        }
        await page.reload();
        await expect(page.locator('.server-info')).toContainText(description);
        if (mode === 'tool-alias') await expect(page.locator('.mcp-tool-wrapper .tool-list')).toContainText('regtool');
        const reopened = await prepareEditor(page, saved);
        await expect(reopened.getByPlaceholder('请输入10-2048个字符的描述', { exact: true })).toHaveValue(description);
        if (mode === 'tool-alias') {
          await expect(reopened.locator('.result-preview')).toContainText('regtool');
        } else {
          await expect(reopened.getByRole('radio', { name: 'Streamable HTTP', exact: true })).toBeChecked();
          const rawSwitch = reopened.locator('.bk-form-item').filter({ has: page.getByText('是否返回原始响应', { exact: true }) }).locator('.bk-switcher');
          await expect(rawSwitch).toBeVisible();
          await expect(rawSwitch).toHaveClass(/is-checked/);
        }
      } finally {
        await removeOwnedServer(page, server, name);
      }
    });
  }
});
