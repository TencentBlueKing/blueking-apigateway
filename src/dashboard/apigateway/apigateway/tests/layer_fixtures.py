"""Fixture boundaries shared by pytest and the standalone layer checker."""

UNIT_DB_FIXTURES = frozenset(
    {
        "db",
        "transactional_db",
        "django_db_blocker",
        "django_db_setup",
        "django_db_reset_sequences",
        "django_db_serialized_rollback",
        "live_server",
    }
)
CLIENT_FIXTURES = frozenset({"client", "async_client", "admin_client"})
ACCEPTANCE_FACTORIES = frozenset({"rf", "async_rf"})
