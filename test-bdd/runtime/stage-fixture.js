// Isolated environment fixtures. API writes prepare/clean data; tested actions use the UI.
const { expect } = require('./bdd-test');
const {
  createTestIdentifier, createTestStage, getGatewayId, listStages, navigateToGatewayPage,
  pageApiGet, pageApiPost, pageApiPut, pageApiDelete, unwrapApiData,
  getActiveDialog, getActiveSideslider,
} = require('./helpers');

const stagePath = f => `/gateways/${f.gatewayId}/stages/${f.stage.id}/`;
const stateOf = s => ({ id: s.id, status: Number(s.status), version: s.resource_version?.id ?? null });

// A pinned footer overlays the in-flow buttons when the form is taller than the drawer.
async function stageFormAction(slider, name) {
  await slider.locator('.footer-btn-wrapper').scrollIntoViewIfNeeded();
  await slider.locator('.footer-btn-wrapper:not(.is-pinned), .fixed-footer-btn-wrapper:visible')
    .getByRole('button', { name, exact: true }).click();
}

async function createOwnedStage(page, { published = false, ui = false } = {}) {
  await navigateToGatewayPage(page, getGatewayId(), '环境概览');
  const gatewayId = getGatewayId();
  const shared = await listStages(page, gatewayId);
  const source = shared.find(s => s.resource_version?.id && s.release?.status === 'success');
  expect(source, 'Setup must provide a successfully published resource version').toBeTruthy();
  const name = createTestIdentifier('bdd_stage', { maxLength: 20 });
  let stage;
  if (ui) {
    await page.locator('.add-stage').click();
    const slider = getActiveSideslider(page);
    await slider.getByPlaceholder('请输入 2-20 字符的字母、数字、连字符(-)、下划线(_)，以字母开头', { exact: true }).fill(name);
    await slider.getByPlaceholder('请输入描述', { exact: true }).fill(`BDD stage ${name}`);
    const hosts = slider.getByPlaceholder('格式: host:port', { exact: true });
    expect(await hosts.count(), 'The stage form must expose its backend configuration').toBeGreaterThan(0);
    for (const host of await hosts.all()) await host.fill('httpbin.org');
    const [response] = await Promise.all([
      page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/gateways/${gatewayId}/stages/`) && r.request().method() === 'POST'),
      stageFormAction(slider, '确定'),
    ]);
    expect(response.status(), await response.text()).toBe(201);
    stage = (await listStages(page, gatewayId)).find(s => s.name === name);
    expect(stage).toBeTruthy();
  } else {
    stage = await createTestStage(page, gatewayId, { name });
  }
  const fixture = {
    gatewayId, version: source.resource_version,
    shared: shared.map(stateOf),
    stage,
  };
  if (published) {
    try {
      await pageApiPost(page, `/gateways/${gatewayId}/releases/`, {
        stage_id: fixture.stage.id, resource_version_id: fixture.version.id, comment: 'BDD isolated stage fixture',
      });
      await waitForRelease(page, fixture, fixture.version.id);
    } catch (error) {
      try { await disposeOwnedStage(page, fixture); }
      catch (cleanupError) { throw new AggregateError([error, cleanupError], 'Stage preparation and cleanup failed'); }
      throw error;
    }
  }
  return fixture;
}

async function waitForRelease(page, fixture, versionId) {
  await expect.poll(async () => {
    const s = unwrapApiData(await pageApiGet(page, stagePath(fixture)));
    return { status: Number(s.status), release: s.release?.status, version: s.resource_version?.id };
  }, { timeout: 60000, message: 'The selected version must finish publishing to the owned stage' })
    .toEqual({ status: 1, release: 'success', version: versionId });
}

async function openOwnedStage(page, fixture, tab = '资源信息') {
  await navigateToGatewayPage(page, fixture.gatewayId, '环境概览');
  await page.locator('.model-type .item').filter({ hasText: '详情模式' }).click();
  const stage = page.locator('.stage-list .stage-item').filter({ hasText: fixture.stage.name });
  await expect(stage).toHaveCount(1);
  await stage.click();
  await expect(stage).toHaveClass(/active/);
  await page.getByRole('tab', { name: tab, exact: true }).click();
}

async function previewOwnedRelease(page, fixture, version) {
  await navigateToGatewayPage(page, fixture.gatewayId, '环境概览');
  const card = page.locator('.stage-card-item').filter({ hasText: fixture.stage.name });
  await card.getByRole('button', { name: '发布资源', exact: true }).click();
  const slider = getActiveSideslider(page);
  await expect(slider).toContainText(fixture.stage.name);
  await slider.locator('.bk-select').last().click();
  // The version renderer handles clicks itself. Match the version span, not a prefix or a badge.
  const option = page.locator('.custom-version-list .version-options:visible')
    .filter({ has: page.getByText(version.version, { exact: true }) });
  await expect(option).toBeVisible();
  await expect(option).not.toHaveClass(/version-options-disabled/);
  const [diff] = await Promise.all([
    page.waitForResponse(r => {
      const url = new URL(r.url());
      return url.pathname === `/backend/gateways/${fixture.gatewayId}/resource-versions/diff/`
        && url.searchParams.get('target_resource_version_id') === String(version.id);
    }),
    option.click(),
  ]);
  expect(diff.status()).toBe(200);
  await slider.getByRole('button', { name: '下一步', exact: true }).click();
  await expect(slider.getByRole('button', { name: '确认发布', exact: true })).toBeVisible();
  return { slider, diff };
}

async function confirmOwnedRelease(page, fixture, version, action) {
  const dialog = getActiveDialog(page);
  await expect(dialog).toContainText(`${action} ${version.version} 版本至 ${fixture.stage.name} 环境`);
  const [response] = await Promise.all([
    page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`/gateways/${fixture.gatewayId}/releases/`) && r.request().method() === 'POST'),
    dialog.getByRole('button', { name: action, exact: true }).click(),
  ]);
  expect(response.ok(), await response.text()).toBe(true);
  expect(response.request().postDataJSON()).toMatchObject({ stage_id: fixture.stage.id, resource_version_id: version.id });
  const { data } = await response.json();
  expect(data).toMatchObject({ id: expect.any(Number), stage: { id: fixture.stage.id }, resource_version_display: version.version });
  await waitForRelease(page, fixture, version.id);
  return data.id;
}

async function publishOwnedStage(page, fixture, version = fixture.version) {
  const { slider } = await previewOwnedRelease(page, fixture, version);
  await slider.getByRole('button', { name: '确认发布', exact: true }).click();
  return confirmOwnedRelease(page, fixture, version, '确认发布');
}

async function unlistOwnedStage(page, fixture) {
  await navigateToGatewayPage(page, fixture.gatewayId, '环境概览');
  const card = page.locator('.stage-card-item').filter({ hasText: fixture.stage.name });
  await card.getByRole('button', { name: '下架', exact: true }).click();
  const dialog = getActiveDialog(page);
  const [response] = await Promise.all([
    page.waitForResponse(r => new URL(r.url()).pathname.endsWith(`${stagePath(fixture)}status/`) && r.request().method() === 'PUT'),
    dialog.getByRole('button', { name: /确定|确认/, exact: true }).click(),
  ]);
  expect(response.ok(), await response.text()).toBe(true);
  await waitForUnlisting(page, fixture);
}

// An inactive stage can still have an unlisting job in progress.
async function waitForUnlisting(page, fixture) {
  await expect.poll(async () => {
    const stage = unwrapApiData(await pageApiGet(page, stagePath(fixture)));
    return { status: Number(stage.status), release: stage.release?.status };
  }, { timeout: 60000, message: 'Unlisting must finish before republishing or deleting the stage' })
    .toEqual({ status: 0, release: expect.stringMatching(/^(success|unreleased)$/) });
}

async function disposeOwnedStage(page, fixture) {
  if (!fixture) return;
  // Wait out an accepted publication before removing this test's environment.
  await expect.poll(async () => unwrapApiData(await pageApiGet(page, stagePath(fixture))).release?.status,
    { timeout: 60000 }).not.toBe('doing');
  const current = unwrapApiData(await pageApiGet(page, stagePath(fixture)));
  expect(current.name, 'Only remove the stage created by this test').toBe(fixture.stage.name);
  if (Number(current.status) !== 0) {
    await pageApiPut(page, `${stagePath(fixture)}status/`, { status: 0 });
    await waitForUnlisting(page, fixture);
  }
  await pageApiDelete(page, stagePath(fixture));
  const remaining = await listStages(page, fixture.gatewayId);
  expect(remaining.some(s => s.id === fixture.stage.id)).toBe(false);
  for (const before of fixture.shared) {
    expect(stateOf(remaining.find(s => s.id === before.id) || {}), 'Shared setup environments must remain unchanged').toEqual(before);
  }
}

module.exports = {
  createOwnedStage, disposeOwnedStage, openOwnedStage, publishOwnedStage, unlistOwnedStage,
  previewOwnedRelease, confirmOwnedRelease, stageFormAction, stagePath,
};
