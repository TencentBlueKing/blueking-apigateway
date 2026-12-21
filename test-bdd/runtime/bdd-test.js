// Shared Playwright test wrapper for BDD specs that need production-gate checks.
const base = require('@playwright/test');
const {
  BASE_URL,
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
    let status;
    try {
      const account = await session.get(new URL('/backend/accounts/userinfo/', BASE_URL).href, {
        timeout: 10000, maxRedirects: 0,
      });
      status = account.status();
    } finally {
      await session.dispose();
    }
    if (status === 401) {
      const fresh = await browser.newContext({ storageState: { cookies: [], origins: [] } });
      try {
        await login(await fresh.newPage());
        await fresh.storageState({ path: storageState });
        testInfo.annotations.push({ type: 'session', description: 'Saved dashboard session returned 401 and was renewed before the test' });
      } finally {
        await fresh.close();
      }
    } else if (status !== 200) {
      throw new Error(`Dashboard session check failed: HTTP ${status}`);
    }
    await use(storageState);
  },
  page: async ({ page, expectedPageErrors }, use, testInfo) => {
    const state = attachHardFailureGuard(page, { expectedPageErrors });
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
