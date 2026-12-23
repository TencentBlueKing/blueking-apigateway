// Shared Playwright test wrapper for BDD specs that need production-gate checks.
const base = require('@playwright/test');
const {
  getSessionUsername,
  login,
  attachHardFailureGuard,
  assertNoHardFailure,
  waitForBackendRequests,
} = require('./helpers');

const test = base.test.extend({
  expectedPageErrors: [[], { option: true }],
  storageState: async ({ storageState, playwright, browser }, use, testInfo) => {
    if (typeof storageState !== 'string') {
      await use(storageState);
      return;
    }

    // Probe the saved session before opening the test page. Redirects or API
    // failures during the actual test still belong to that test.
    const session = await playwright.request.newContext({ storageState });
    let username;
    try {
      username = await getSessionUsername(session);
    } finally {
      await session.dispose();
    }
    if (username === null) {
      const fresh = await browser.newContext({ storageState: { cookies: [], origins: [] } });
      try {
        await login(await fresh.newPage());
        if (!await getSessionUsername(fresh.request)) {
          throw new Error('Dashboard session renewal failed: HTTP 401');
        }
        await fresh.storageState({ path: storageState });
        testInfo.annotations.push({ type: 'session', description: 'Saved dashboard session returned 401 and was renewed before the test' });
      } finally {
        await fresh.close();
      }
    }
    await use(storageState);
  },
  page: async ({ page, expectedPageErrors }, use, testInfo) => {
    const state = attachHardFailureGuard(page, { expectedPageErrors });
    await page.addLocatorHandler(page.locator('.bk-release-note-dialog .bk-modal-close'), async close => {
      await close.click();
      testInfo.annotations.push({ type: 'release-notes', description: '已关闭版本更新日志弹窗' });
    });
    await use(page);
    await waitForBackendRequests(page);
    if (state.diagnostics.length) await testInfo.attach('expected-validation-events', {
      body: state.diagnostics.join('\n'), contentType: 'text/plain',
    });
    await assertNoHardFailure(page, testInfo.title);
  },
});

module.exports = {
  ...base,
  test,
  expect: base.expect,
};
