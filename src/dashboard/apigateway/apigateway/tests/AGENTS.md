# Dashboard tests

Source guides are outside the test tree. Check the guide for the behavior under
test and follow [TESTING.md](../../../TESTING.md) for migration markers and test
selection. Keep tests isolated under `worksteal`. Document any shared resource
that requires explicit grouping.

- The [request_factory fixture](conftest.py) supplies a superuser and login
  cookie. The [helper with the same APIRequestFactory name](utils/testing.py)
  only attaches a user. Set identity and tenant explicitly for denial tests.
- `pytest.mark.no_meta_schema` skips automatic schema rows and their implicit
  database access. Declare `django_db` if ORM access is still needed. Preserve
  transaction and multi-database isolation.
- Match fixtures to the read path. Editable resources, version snapshots and
  released projections can differ even for the same resource ID.
