# Playwright BDD

**Even a single spec writes to the target environment.** [Setup](runtime/setup.js)
creates a gateway, configures its backend, creates a resource and publishes a
version to the gateway's `prod` stage (or first available stage). It waits for
that version to succeed. Use an authorized test target and keep credentials
and runtime state out of Git.

- Follow the [runner and result checks](README.md). From the repository root,
  `make test-bdd` includes initialization and environment preparation. From
  `test-bdd/`, `npm test` uses the same Playwright config with an already prepared
  environment. Focused runs also execute global setup and teardown.
- Specs share state sequentially. Use [the shared guard](runtime/bdd-test.js)
  and verify the business result. Restrict writes to this run's data, including
  approvals, permission changes, online debugging and publishing.
- Leave gateway deletion until last. [Teardown](runtime/teardown.js) skips
  cleanup without a saved gateway ID. Otherwise it checks the name, deactivates,
  deletes and verifies removal. Check the result. A failed deletion leaves
  ownership state for retry.
- When generating specs from cases, follow the [generation skill](../.agents/skills/bdd-test-gen/SKILL.md).
  Check [routing](../src/dashboard-front/src/router/index.ts), [helpers](runtime/helpers.js)
  and the live UI for the target edition, flags and role before choosing locators.
