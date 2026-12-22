# V2 API contracts

Check the owning Open, Inner or Sync route and its permissions. Similar gateway
URLs serve different callers. Test affected query bounds, visibility, lookup
scope, response shape and permissions.

## E2E coverage

When adding or removing a v2 API, update the
[Bruno E2E suite](../../../../../../test/README.md#api-v2-业务回归) in the same change.
Match by HTTP method and path. Add or remove the corresponding `.bru` request,
its `requests.js` mapping and its steps in `plan.js` or `integrations.js`.

## Lists and lookup

- Preserve existing response shapes. Inner permission resources and Open MCP
  categories return arrays. [MCP application records](open/views.py) also return
  an array for `bk_aidev` when `ENABLE_BK_AIDEV_MCP_APPLY_RECORDS_COMPAT` is on.
- New discovery lists default to DRF `limit`/`offset` pagination with
  `data: {count, results}`. Respect endpoint-specific bounds. Reuse a downstream
  page and its total without paginating twice.
- Exact batch reads by identifier use `-/lookup/` with an unpaginated array.

## Inner consumers

- [Resource and MCP scopes](../../service/oauth2_client_scope.py) accept different
  client types. Resource app flags combine the version projection with the current
  gateway switch. Scope spans stage releases. A matching scope or lookup does
  not prove that a particular stage has loaded the route.
- The developer center searches public resources, including those requiring no
  permission application. Preserve [Inner listing semantics](inner/views.py)
  and the separate v1 filter. See
  [the OAuth2 design](../../../../../../docs/design/resource-oauth2-app-access-design.md)
  sections 5.5 and 5.6 for the eligibility rules.
