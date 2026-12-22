// @generated from: test-bdd/cases/17-基本信息/02-网关与资源弃用.md

const { test, expect } = require('../../runtime/bdd-test');
const {
  BASE_URL, getDefaultBackend, getTableRowByText, listStages, navigateToGatewayPage,
  pageApiGet, pageApiPatch, pageApiPut, unwrapApiData,
} = require('../../runtime/helpers');
const { createOwnedGateway, createOwnedResource, deleteOwnedGateway } = require('../../runtime/test-data');

async function configureBackend(page, gatewayId) {
  const backend = await getDefaultBackend(page, gatewayId);
  const stages = await listStages(page, gatewayId);
  expect(stages.length).toBeGreaterThan(0);
  await pageApiPut(page, `/gateways/${gatewayId}/backends/${backend.id}/`, {
    name: backend.name,
    type: 'http',
    configs: stages.map(stage => ({
      stage_id: stage.id, type: 'node', timeout: 30, loadbalance: 'roundrobin',
      hosts: [{ scheme: 'http', host: 'httpbin.org', weight: 100 }],
    })),
  });
}

test.describe('功能: 基本信息 - 网关与资源弃用', () => {
  test.setTimeout(120000);
  let gateway;

  test.afterEach(async ({ page }) => {
    if (gateway) await deleteOwnedGateway(page, gateway);
    gateway = undefined;
  });

  test('场景: 网关和资源独立标记弃用并分别清空说明', async ({ page }) => {
    await page.goto(BASE_URL);
    gateway = await createOwnedGateway(page);
    await configureBackend(page, gateway.id);
    const resource = await createOwnedResource(page, gateway.id);
    const gatewayPath = `/gateways/${gateway.id}/`;
    const resourcePath = `${gatewayPath}resources/${resource.id}/`;
    const gatewayNote = '请迁移至新版网关';
    const resourceNote = '请改用新版查询接口';

    async function checkDetails(expectedGateway, expectedResource) {
      expect(unwrapApiData(await pageApiGet(page, gatewayPath))).toMatchObject({
        name: gateway.name, status: 1, is_public: false, ...expectedGateway,
      });
      expect(unwrapApiData(await pageApiGet(page, resourcePath))).toMatchObject({
        name: resource.name, is_public: resource.payload.is_public, ...expectedResource,
      });
    }

    async function checkTag(scope, deprecated) {
      const tag = scope.getByText('deprecated', { exact: true });
      if (deprecated) await expect(tag).toBeVisible();
      else await expect(tag).toHaveCount(0);
    }

    async function checkGatewayTag(deprecated) {
      await navigateToGatewayPage(page, gateway.id, '基本信息');
      const header = page.locator('.header-info-name');
      await expect(header).toContainText(gateway.name);
      await checkTag(header, deprecated);
    }

    async function checkResourceTag(deprecated) {
      await navigateToGatewayPage(page, gateway.id, '资源配置');
      const row = getTableRowByText(page, resource.name);
      await expect(row).toBeVisible();
      await checkTag(row, deprecated);
    }

    const notDeprecated = { is_deprecated: false, deprecated_note: '' };
    const deprecatedGateway = { is_deprecated: true, deprecated_note: gatewayNote };
    const deprecatedResource = { is_deprecated: true, deprecated_note: resourceNote };
    await checkDetails({ is_deprecated: false }, notDeprecated);

    await pageApiPatch(page, gatewayPath, deprecatedGateway);
    await checkDetails(deprecatedGateway, notDeprecated);
    await checkGatewayTag(true);

    await pageApiPatch(page, `${resourcePath}deprecation/`, deprecatedResource);
    await checkDetails(deprecatedGateway, deprecatedResource);
    await checkResourceTag(true);

    await pageApiPatch(page, gatewayPath, notDeprecated);
    await checkDetails(notDeprecated, deprecatedResource);
    await checkGatewayTag(false);

    // 即使客户端回传旧说明，取消资源弃用时服务端也应清空它。
    await pageApiPatch(page, `${resourcePath}deprecation/`, { is_deprecated: false, deprecated_note: resourceNote });
    await checkDetails(notDeprecated, notDeprecated);
    await checkResourceTag(false);
  });
});
