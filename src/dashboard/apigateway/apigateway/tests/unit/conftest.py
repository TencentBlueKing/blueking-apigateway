"""Keep database and live server fixtures out of unit tests."""

import pytest


@pytest.fixture(autouse=True, scope="class")
def _django_setup_unittest():
    """L1 rejects Django TestCase at collection, so its implicit DB blocker is unnecessary."""


# Local fixture definitions take precedence even if another layer has already
# populated pytest-django's session cache. db and transactional_db depend on django_db_setup.
@pytest.fixture(scope="session")
def django_db_setup():
    pytest.fail("database tests belong under tests/integration/")


django_db_blocker = live_server = django_db_setup
