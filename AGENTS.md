# BlueKing API Gateway

Confirm the target checkout, revision and local changes before editing or running checks.
Follow the guides along the path to each affected file. Components have separate
runtimes and command roots. The repository-level `.envrc` does not configure them all.

| Component | Responsibility |
| --- | --- |
| [Dashboard](src/dashboard/AGENTS.md) | Django management APIs, persistence and publishing |
| [Dashboard front end](src/dashboard-front/AGENTS.md) | Vue dashboard |
| [Core API](src/core-api/AGENTS.md) | Runtime permission and key queries, publish events |
| [Operator](src/operator/AGENTS.md) | Control-plane to APISIX etcd synchronization |
| [MCP Proxy](src/mcp-proxy/AGENTS.md) | MCP protocol and gateway tool calls |
| [Legacy ESB](src/esb/AGENTS.md) | Separate legacy service |
| [Project E2E](test/README.md) | Shared Bruno suite, local Compose (L4) and Kubernetes (L5) |
| [BDD](test-bdd/AGENTS.md) | Playwright cases and runner. Read [bdd-test-gen](.agents/skills/bdd-test-gen/SKILL.md) before generating scripts from cases. |

For shared terminology, identity, lifecycle or cross-component contracts, consult
the relevant sections of the [glossary](docs/ddd-ubiquitous-language.md).
Reuse those sections while their definitions and the task scope are unchanged.
Maintain shared definitions there and check affected producers and consumers.

Use [TESTING.md](TESTING.md) to select component (L1–L3) and project (L4–L5) tests.
Follow each affected component's test selection, full gates and verification reuse
rules. Report skipped checks and limits. For Markdown documentation alone, check
the diff, links and executable examples without running application lint, tests or
builds. Product templates, fixtures and generated outputs follow their consumer's gates.

## Pull request descriptions

When creating or updating any PR, follow the [PR template](.github/PULL_REQUEST_TEMPLATE.md).
Keep all four sections in order, even for small changes. Check the original
request or issue, the full diff against the target branch and the verification
evidence. Flag any gaps or discrepancies. Never infer intent from commit
messages alone or claim results you have not verified.

In `需求`, explain in your own words what you think the user wants to achieve,
what gets in their way, and what outcome would solve the problem. If the
request is ambiguous, explain which interpretation you chose and why. Flag
unconfirmed assumptions that shaped the implementation so reviewers can spot
misunderstandings. Avoid copying the request or summarizing the diff here.

The suggested lengths are flexible. In `改动说明`, `改动边界`, and `验证`,
prefer short bullet lists. Lead with the most important point in each
section and keep each bullet to one idea.
