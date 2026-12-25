# Dashboard tests

Source guides are outside the test tree. Check the guide for the behavior under
test and follow [TESTING.md](../../../TESTING.md) for migration markers and test
selection. Keep tests isolated under `worksteal`. Document any shared resource
that requires explicit grouping.

Follow [test boundaries](../../../TESTING.md#测试分层). Pick the smallest layer
that proves the contract and split mixed files. Keep shared helpers in
`utils/`. Never import tests or fixtures across layers.

- `unit/` covers isolated behavior without database access, clients or Views.
  Use request factories only for constructing function inputs.
- `integration/` covers API contracts, persistence, migrations and component
  interactions. Use APIClient for middleware and authentication.
- `acceptance/` covers user outcomes. Mark each case with
  `@pytest.mark.acceptance("domain.scenario")`. Use [HTTP clients](acceptance/conftest.py)
  against `live_server` and assert observable results. Seed preconditions directly and stub only
  external services. Document the boundary of any simulated dependency.
- The [request_factory fixture](integration/conftest.py) supplies a superuser and login
  cookie. The [helper with the same APIRequestFactory name](utils/testing.py)
  only attaches a user. Set identity and tenant explicitly for denial tests.
- `pytest.mark.no_meta_schema` skips automatic schema rows and their implicit
  database access. Declare `django_db` if ORM access is still needed. Preserve
  transaction and multi-database isolation. Declare extra databases on tests that
  use them, including via fixtures. See [database declarations](../../../TESTING.md#迁移测试与数据库).
  Verify each affected file in isolation.
- Match fixtures to the read path. Editable resources, version snapshots and
  released projections can differ even for the same resource ID.
