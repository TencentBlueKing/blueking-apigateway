// @generated from: test-bdd/cases/05-环境概览/03-版本回滚.md
const { test, expect } = require('../../runtime/bdd-test');
const {
  closeSlider, createTestVersion, getActiveDialog, getActiveSideslider, listStages, navigateToGatewayPage,
  pageApiGet, pageApiDelete, unwrapApiData,
} = require('../../runtime/helpers');
const { createOwnedResource } = require('../../runtime/test-data');
const {
  createOwnedStage, disposeOwnedStage, publishOwnedStage, previewOwnedRelease, confirmOwnedRelease, stagePath,
} = require('../../runtime/stage-fixture');

test('场景: 取消回滚保持当前版本，确认回滚恢复旧版资源并保留草稿', async ({ page }) => {
  test.setTimeout(240000);
  const fixture = await createOwnedStage(page, { published: true });
  const { gatewayId, stage, version: original } = fixture;
  const root = `/gateways/${gatewayId}`;
  const get = async (path, query) => unwrapApiData(await pageApiGet(page, root + path, query));
  const card = page.locator('.stage-card-item').filter({ hasText: stage.name });
  const versionRow = card.locator('.row.version');
  const newVersionBadge = versionRow.locator('.bk-badge-main .bk-badge.pinned.top-right');
  const checkVersionHint = async (current, hint) => {
    const listed = (await listStages(page, gatewayId)).find(item => item.id === stage.id);
    const detail = unwrapApiData(await pageApiGet(page, stagePath(fixture)));
    for (const result of [listed, detail]) {
      expect(result).toMatchObject({ resource_version: { id: current.id }, new_resource_version: hint });
    }
    await navigateToGatewayPage(page, gatewayId, '环境概览');
    await expect(versionRow.getByText(current.version, { exact: true })).toBeVisible();
    await expect(newVersionBadge).toHaveCount(hint ? 1 : 0);
  };
  const released = async () => {
    const resources = await get(`/releases/stages/${stage.id}/resources/`);
    return resources.map(({ id, name, method, path }) => ({ id, name, method, path })).sort((a, b) => a.id - b.id);
  };
  const history = async () => {
    const { count, results } = await get('/releases/histories/', { stage_id: stage.id, limit: 10 });
    expect(results).toHaveLength(count);
    for (const row of results) expect(row.stage.id).toBe(stage.id);
    return results.map(row => [row.id, row.resource_version_display, row.status]);
  };
  let resource, next;
  try {
    const baseline = await released();
    expect(baseline.length).toBeGreaterThan(0);
    const initial = await history();
    expect(initial).toEqual([[expect.any(Number), original.version, 'success']]);

    resource = await createOwnedResource(page, gatewayId);
    // The setup gateway starts with 1.0.0. A smaller label exercises creation-order comparison.
    next = await createTestVersion(page, gatewayId, {
      createResource: false, version: '0.0.0-0', comment: resource.name,
    });
    expect(next.id).toBeGreaterThan(original.id);
    // Saving a draft and generating a version must not change the published snapshot.
    expect(await released()).toEqual(baseline);
    await checkVersionHint(original, next.version);
    const publishedId = await publishOwnedStage(page, fixture, next);
    await checkVersionHint(next, '');
    await Promise.all([
      page.waitForResponse(r => r.request().method() === 'GET'
        && new URL(r.url()).pathname === `/backend${root}/resource-versions/`),
      card.getByRole('button', { name: '发布资源', exact: true }).click(),
    ]);
    const releaseSlider = getActiveSideslider(page);
    await releaseSlider.locator('.bk-select').last().click();
    const latestOption = page.locator('.custom-version-list .version-options:visible')
      .filter({ has: page.getByText(next.version, { exact: true }) });
    await expect(latestOption.getByText('当前版本', { exact: true })).toBeVisible();
    await expect(latestOption.getByText('最新版本', { exact: true })).toBeVisible();
    await closeSlider(page);
    await expect(releaseSlider).toBeHidden();
    const current = await released();
    expect(current).toContainEqual({ id: resource.id, name: resource.name, method: resource.method, path: resource.path });
    const beforeCancel = [[publishedId, next.version, 'success'], ...initial];
    expect(await history()).toEqual(beforeCancel);

    const writes = [];
    page.on('request', r => {
      if (r.method() === 'POST' && new URL(r.url()).pathname === `/backend${root}/releases/`) writes.push(r.postDataJSON());
    });
    const { slider, diff } = await previewOwnedRelease(page, fixture, original);
    expect(new URL(diff.url()).searchParams.get('source_resource_version_id')).toBe(String(next.id));
    expect((await diff.json()).data.delete).toContainEqual(expect.objectContaining({ name: resource.name }));
    const removed = slider.locator('.diff-item').filter({
      has: page.locator(`.source-box .resource-title[title="【${resource.method}】${resource.path}"]`),
    });
    await expect(removed.locator('.target-box .metadata.danger')).toBeVisible();
    const submit = slider.getByRole('button', { name: '确认发布', exact: true });
    await submit.click();
    const dialog = getActiveDialog(page);
    await expect(dialog).toContainText(`确认回滚 ${original.version} 版本至 ${stage.name} 环境`);
    // The confirmation has a close icon. The Cancel button belongs to the release drawer.
    await dialog.locator('.bk-modal-close').click();
    await expect(page.getByRole('button', { name: '确认回滚', exact: true })).toHaveCount(0);
    const kept = unwrapApiData(await pageApiGet(page, stagePath(fixture)));
    expect(kept.resource_version.id).toBe(next.id);
    expect(await history()).toEqual(beforeCancel);
    expect(await released()).toEqual(current);
    expect(writes).toHaveLength(0);

    await submit.click();
    const rollbackId = await confirmOwnedRelease(page, fixture, original, '确认回滚');
    expect(writes).toHaveLength(1);
    expect(rollbackId).not.toBe(publishedId);
    expect(await history()).toEqual([[rollbackId, original.version, 'success'], ...beforeCancel]);
    expect(await released()).toEqual(baseline);
    expect(await get(`/resources/${resource.id}/`)).toMatchObject({ name: resource.name, path: resource.path });
    await checkVersionHint(original, next.version);
  } finally {
    try {
      await disposeOwnedStage(page, fixture);
    } finally {
      try {
        if (next) await pageApiDelete(page, `${root}/resource-versions/${next.id}/`);
      } finally {
        if (resource) await pageApiDelete(page, `${root}/resources/${resource.id}/`);
      }
    }
  }
});
