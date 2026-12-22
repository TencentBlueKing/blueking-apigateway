// @generated from: test-bdd/cases/05-环境概览/01-环境概览.md
const { test, expect } = require('../../runtime/bdd-test');
const { navigateToGatewayPage, createTestResource, createTestVersion, cleanupResourcesByName, pageApiDelete, createTestIdentifier } = require('../../runtime/helpers');
const { createOwnedStage, disposeOwnedStage, publishOwnedStage, unlistOwnedStage } = require('../../runtime/stage-fixture');

test.describe('功能: 环境概览 - 环境概览', () => {
  test.setTimeout(210000);
  let fixture;
  test.beforeEach(async ({ page }) => { fixture = undefined; fixture = await createOwnedStage(page); });
  test.afterEach(async ({ page }) => { await disposeOwnedStage(page, fixture); });

  test('场景: 查看环境概览', async ({ page }) => {
    await navigateToGatewayPage(page, fixture.gatewayId, '环境概览');
    const card = page.locator('.stage-card-item').filter({ hasText: fixture.stage.name });
    await expect(card).toContainText('未发布');
    await expect(card.getByRole('button', { name: '发布资源', exact: true })).toBeEnabled();
    await expect(card.getByRole('button', { name: '下架', exact: true })).toBeDisabled();
  });

  test('场景: 发布资源', async ({ page }) => {
    await publishOwnedStage(page, fixture);
    await navigateToGatewayPage(page, fixture.gatewayId, '环境概览');
    await expect(page.locator('.stage-card-item').filter({ hasText: fixture.stage.name })).toContainText(fixture.version.version);
  });

  test('场景: 下架资源并重新发布恢复', async ({ page }) => {
    await publishOwnedStage(page, fixture);
    await unlistOwnedStage(page, fixture);
    const name = createTestIdentifier('bdd_restore');
    let version;
    try {
      await createTestResource(page, fixture.gatewayId, { name });
      version = await createTestVersion(page, fixture.gatewayId, { createResource: false });
      await publishOwnedStage(page, fixture, version);
    } finally {
      // Take ownership from afterEach and unbind the stage before deleting its version.
      const owned = fixture;
      fixture = undefined;
      try {
        await disposeOwnedStage(page, owned);
      } finally {
        try {
          if (version) await pageApiDelete(page, `/gateways/${owned.gatewayId}/resource-versions/${version.id}/`);
        } finally {
          await cleanupResourcesByName(page, owned.gatewayId, name);
        }
      }
    }
  });
});
