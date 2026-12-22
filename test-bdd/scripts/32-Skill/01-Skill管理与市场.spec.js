// @generated from: test-bdd/cases/32-Skill/01-Skill管理与市场.md
const { execFileSync } = require('node:child_process');
const { test, expect } = require('../../runtime/bdd-test');
const {
  BASE_URL, getGatewayId, getFeatureFlags, getActiveDialog, createTestName,
  pageApiGet, pageApiPut, pageApiDelete, unwrapApiData, listStages,
} = require('../../runtime/helpers');

// Build a fresh archive for this run. Never extract an uploaded or downloaded file.
function archive(name, declaration) {
  const file = declaration ? 'declaration.yaml' : 'README.md';
  const buffer = execFileSync('python3', ['-c', [
    'import io,sys,zipfile',
    'out = io.BytesIO()',
    'with zipfile.ZipFile(out, "w") as z: z.writestr(sys.argv[1], sys.stdin.buffer.read())',
    'sys.stdout.buffer.write(out.getvalue())',
  ].join('\n'), `${name}/${file}`], { input: JSON.stringify(declaration ?? {}) });
  return { name: `${name}.zip`, mimeType: 'application/zip', buffer };
}

async function downloadFiles(page, button) {
  const [download] = await Promise.all([page.waitForEvent('download'), button.click()]);
  expect(await download.failure()).toBeNull();
  return execFileSync('python3', ['-c',
    'import sys,zipfile; print("\\n".join(zipfile.ZipFile(sys.argv[1]).namelist()))',
    await download.path(),
  ], { encoding: 'utf8' }).trim().split('\n');
}

async function checkPackage(page, file) {
  const [response] = await Promise.all([
    page.waitForResponse(r => r.url().endsWith(`/gateways/${getGatewayId()}/skills/-/check/`)
      && r.request().method() === 'POST'),
    page.locator('input[type=file]').setInputFiles(file),
  ]);
  expect(response.status()).toBe(200);
  return (await response.json()).data.errors;
}

test.describe('功能: Skill 管理与市场', () => {
  test.beforeEach(async ({ page }) => {
    test.skip(!(await getFeatureFlags(page)).ENABLE_SKILL, 'ENABLE_SKILL 未启用');
  });

  test('场景: 缺少声明文件时禁止上传', async ({ page }) => {
    await page.goto(new URL(`/${getGatewayId()}/mcp/skill`, BASE_URL).href);
    await page.getByRole('button', { name: '上传 Skill', exact: true }).click();
    const submit = page.locator('.skill-drawer-footer').getByRole('button', { name: '上传', exact: true });
    await expect(submit).toBeDisabled();
    expect((await checkPackage(page, archive('bdd-invalid'))).length).toBeGreaterThan(0);
    await expect(submit).toBeDisabled();
  });

  test('场景: 上传新版本、查看历史、下载、归档和恢复', async ({ page }) => {
    test.setTimeout(120000);
    const id = getGatewayId();
    await page.goto(new URL(`/${id}/mcp/skill`, BASE_URL).href);
    const gateway = unwrapApiData(await pageApiGet(page, `/gateways/${id}/`));
    expect(gateway.name).toBe(process.env.TEST_GATEWAY_NAME);
    const stage = (await listStages(page, id)).find(s => s.release?.status === 'success');
    expect(stage, 'Setup must publish a version').toBeTruthy();
    const resources = unwrapApiData(await pageApiGet(page, `/gateways/${id}/releases/stages/${stage.id}/resources/`));
    const resource = resources.find(r => r.method === 'GET' && r.name.startsWith('test_resource_'));
    expect(resource, 'Setup GET resource must be published').toBeTruthy();
    const uses = `${gateway.name}/${resource.name}@${stage.name}`;
    const name = createTestName('bdd-skill');
    const skillId = `g_${gateway.name}_${name}`;
    const path = `/gateways/${id}/skills/`;
    const detail = `${path}${skillId}/`;
    const lookup = async () => {
      const data = unwrapApiData(await pageApiGet(page, path, { keyword: name, limit: 100 }));
      return data.results.find(s => s.skill_id === skillId);
    };
    expect(await lookup()).toBeUndefined();
    const row = page.getByRole('row').filter({ hasText: skillId });
    try {
      for (const version of ['1.0.0', '1.0.1']) {
        const first = version === '1.0.0';
        const file = archive(name, {
          name, version, display_name: name, display_name_en: name, description: 'BDD read-only example',
          tags: ['bdd'], changelog: { date: new Date().toISOString().slice(0, 10), content: `BDD ${version}` },
          orchestration: {
            description: 'Read the test endpoint', inputs: {},
            outputs: { endpoint: { type: 'string', description: 'URL', value: '${{ steps.read.outputs.url }}' } },
            steps: [{ id: 'read', uses, description: 'Read the test endpoint' }],
            resources: { [uses]: { parameters: [], responses: { 200: {
              description: 'Sample response', content: { 'application/json': {
                schema: { type: 'object', properties: { url: { type: 'string' } } },
              } },
            } } } },
            guide: { not_for: 'Other gateways', constraints: 'Read only', errors: 'Report errors', example: 'Read the sample' },
          },
        });
        await (first ? page : row).getByRole('button', { name: first ? '上传 Skill' : '更新', exact: true }).click();
        expect(await checkPackage(page, file)).toEqual([]);
        const endpoint = first ? path : `${detail}versions/`;
        const [saved] = await Promise.all([
          page.waitForResponse(r => r.url().endsWith(endpoint) && r.request().method() === 'POST'),
          page.locator('.skill-drawer-footer').getByRole('button', { name: first ? '上传' : '更新', exact: true }).click(),
        ]);
        expect(saved.status()).toBe(201);
        expect((await saved.json()).data.skill_id).toBe(skillId);
        await expect(row).toContainText(version);
      }
      await row.getByRole('button', { name: '历史版本', exact: true }).click();
      await expect(page).toHaveURL(url => url.pathname === `/${id}/mcp/skill-detail/${skillId}`);
      for (const version of ['v1.0.0', 'v1.0.1']) {
        await expect(page.getByText(version, { exact: true }).first()).toBeVisible();
      }
      const files = await downloadFiles(page, page.getByRole('button', { name: '下载', exact: true }).first());
      expect(files.some(f => f.endsWith('/declaration.yaml'))).toBe(true);
      for (const [label, status] of [['归档', 'archived'], ['恢复', 'published']]) {
        await page.getByRole('button', { name: label, exact: true }).filter({ visible: true }).first().click();
        await getActiveDialog(page).getByRole('button', { name: label, exact: true }).click();
        await expect.poll(async () => (await lookup())?.status).toBe(status);
      }
    } finally {
      const saved = await lookup();
      if (saved) {
        if (saved.status !== 'archived') await pageApiPut(page, `${detail}status/`, { status: 'archived' });
        await pageApiDelete(page, detail);
        expect(await lookup()).toBeUndefined();
      }
    }
  });

  test('场景: 市场搜索、查看详情、返回并下载可安装包', async ({ page }) => {
    await page.goto(new URL('/agent/skill-market', BASE_URL).href);
    const input = page.getByPlaceholder('搜索 Skill 名称、描述、标签、关联网关');
    const { results } = unwrapApiData(await pageApiGet(page, '/skill-marketplace/skills/', { limit: 1 }));
    const [skill] = results;
    test.skip(!skill, '市场无可读 Skill');
    async function search(keyword) {
      const [response] = await Promise.all([
        page.waitForResponse(r => {
          const url = new URL(r.url());
          return url.pathname === '/backend/skill-marketplace/skills/' && url.searchParams.get('keyword') === keyword;
        }),
        input.fill(keyword),
      ]);
      expect(response.status()).toBe(200);
      return (await response.json()).data.results;
    }
    expect(await search(createTestName('bdd-missing'))).toEqual([]);
    await page.getByText('清空搜索条件', { exact: true }).click();
    await expect(input).toHaveValue('');
    expect((await search(skill.name)).map(item => item.skill_id)).toContain(skill.skill_id);
    const card = page.locator('.ag-mcp-card-wrapper').filter({ has: page.getByText(skill.skill_id, { exact: true }) });
    await card.click();
    await expect(page).toHaveURL(url => url.pathname === `/agent/skill-market-detail/${skill.skill_id}`);
    await expect(page.locator('.skill-doc')).toContainText(skill.skill_id);
    await page.goBack();
    await expect(input).toHaveValue(skill.name);
    await card.getByRole('button', { name: '安装', exact: true }).click();
    const files = await downloadFiles(page, page.locator('button[title^="下载"]:visible, [role=button][title^="下载"]:visible'));
    expect(files.some(f => f.endsWith('/SKILL.md'))).toBe(true);
    expect(files.some(f => f.endsWith('/declaration.yaml'))).toBe(false);
  });
});
