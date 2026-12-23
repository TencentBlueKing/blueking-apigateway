// @generated from: test-bdd/cases/29-AI网关/02-模型服务界面与异常.md
const { test, expect } = require('../../runtime/bdd-test');
const { BASE_URL, pageApiGet, pageApiPost, unwrapApiResults } = require('../../runtime/helpers');
const { createOwnedGateway, deleteOwnedGateway } = require('../../runtime/test-data');

test.describe('功能: AI网关 - 模型服务界面与异常', () => {
  let gateway;
  test.beforeEach(async ({ page }) => {
    await page.goto(BASE_URL);
    gateway = await createOwnedGateway(page, 2);
    await page.goto(`${BASE_URL.replace(/\/$/, '')}/${gateway.id}/model-services`);
    await expect(page.getByPlaceholder('请输入模型服务名称')).toBeVisible();
  });
  test.afterEach(async ({ page }) => {
    if (gateway) await deleteOwnedGateway(page, gateway);
    gateway = undefined;
  });

  async function openForm(page) {
    await page.getByRole('button', { name: '新建', exact: true }).click();
    const form = page.locator('.model-service-slider');
    await expect(form.getByRole('button', { name: '保存', exact: true })).toBeVisible();
    return form;
  }

  test('场景: 模型服务深链接和空列表', async ({ page }) => {
    await expect(page.locator('.model-service-content')).toContainText('暂无数据');
    await page.reload();
    await expect(page.getByPlaceholder('请输入模型服务名称')).toBeVisible();
    await expect(page.locator('.model-service-content')).toContainText('暂无数据');
  });

  const modelName = form => form.getByPlaceholder(/请输入 1-20/);
  const serviceList = () => `/gateways/${gateway.id}/backends/`;
  const blockedMessage = '存在未通过连通测试的实例，请测试通过后再保存';

  async function fillInstance(form, host = 'example.com') {
    await modelName(form).fill('bdd-model');
    await form.getByPlaceholder(/用于区分该实例/).fill('bdd-instance');
    await form.getByPlaceholder('格式如：api.example.com/v1/chat/completions').fill(`${host}/v1/chat/completions`);
  }

  async function assertSaveBlocked(page, form, feedback) {
    const saves = [];
    const recordSave = request => {
      if (request.url().endsWith(serviceList()) && request.method() === 'POST') saves.push(request);
    };
    page.on('request', recordSave);
    try {
      await form.getByRole('button', { name: '保存', exact: true }).click();
      await expect(feedback).toBeVisible();
      await expect(form.getByRole('button', { name: '保存', exact: true })).toBeVisible();
      const backends = unwrapApiResults(await pageApiGet(page, serviceList()));
      expect(backends.some(row => row.name === 'bdd-model')).toBe(false);
      expect(saves).toHaveLength(0);
    } finally {
      page.off('request', recordSave);
    }
  }

  test.describe('模型服务表单校验', () => {
    test.use({ expectedPageErrors: ['请输入 1-20 字符的字母、数字、连字符(-)，以字母开头'] });
    test('场景: 未完成配置和未连接时禁止保存', async ({ page }) => {
      const form = await openForm(page);
      await assertSaveBlocked(page, form, form.locator('.bk-form-error').first());
      await fillInstance(form);
      await expect(form).toContainText('待测试');
      await assertSaveBlocked(page, form, page.getByText(blockedMessage, { exact: true }));
      await modelName(form).fill('invalid_name');
      await form.getByPlaceholder('请输入描述').click();
      await assertSaveBlocked(page, form, form.locator('.bk-form-error').first());
    });
  });

  test('场景: 连通测试失败展示原因并禁止保存', async ({ page }) => {
    const form = await openForm(page);
    await fillInstance(form, 'bdd-unreachable.invalid');
    const [response] = await Promise.all([
      page.waitForResponse(r => r.url().endsWith('/backends/test-connection/') && r.request().method() === 'POST'),
      form.getByRole('button', { name: '连通测试', exact: true }).click(),
    ]);
    expect(response.status(), await response.text()).toBe(400);
    const error = (await response.json()).error;
    expect(error.code).toBe('FAILED_PRECONDITION');
    expect(error.message).toContain('模型服务地址不安全或无法解析');
    await expect(form).toContainText(/测试失败，原因[：:]/);
    await expect(form).toContainText(/无法解析|不安全|连接失败/);
    await assertSaveBlocked(page, form, page.getByText(blockedMessage, { exact: true }));
  });

  test('场景: 超时和Provider异常返回明确校验错误', async ({ page }) => {
    const stages = unwrapApiResults(await pageApiGet(page, `/gateways/${gateway.id}/stages/`));
    expect(stages.length).toBeGreaterThan(0);
    for (const [provider, timeout, field] of [
      ['not-a-provider', 30, 'provider'],
      ['openai-compatible', 0, 'timeout'],
      ['openai-compatible', 301, 'timeout'],
    ]) {
      const result = await pageApiPost(page, serviceList(), {
        name: 'bdd-invalid', type: 'http', kind: 'ai',
        configs: [{
          stage_id: stages[0].id, timeout,
          instances: [{ name: 'bdd-instance', provider, endpoint: 'https://example.com/v1/chat/completions' }],
        }],
      }, { allowFailure: true, retryHtml500: false });
      expect(result.status, JSON.stringify(result.data)).toBe(400);
      expect(result.data.error?.code).toBe('INVALID_ARGUMENT');
      expect(result.data.error?.message).toContain(field);
      const rows = unwrapApiResults(await pageApiGet(page, serviceList()));
      expect(rows.some(row => row.name === 'bdd-invalid'), 'Invalid configuration must not be persisted').toBe(false);
    }
  });
});
