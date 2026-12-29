import pytest
from django.db import connection


def test_unit_does_not_enable_database_access():
    with pytest.raises(RuntimeError, match="Database access not allowed"):
        connection.cursor()
