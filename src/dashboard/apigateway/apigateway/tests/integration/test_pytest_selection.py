# -*- coding: utf-8 -*-
#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
# Copyright (C) Tencent. All rights reserved.
# Licensed under the MIT License (the "License"); you may not use this file except
# in compliance with the License. You may obtain a copy of the License at
#
#     http://opensource.org/licenses/MIT
#
# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
# either express or implied. See the License for the specific language governing permissions and
# limitations under the License.
#
# We undertake not to change the open source license (MIT license) applicable
# to the current version of the project delivered to anyone in the future.
#
import os
import shutil
from pathlib import Path

import pytest

from apigateway.tests import conftest as project_tests

pytest_plugins = ["pytester"]
pytestmark = pytest.mark.no_meta_schema


@pytest.mark.parametrize(
    "expression, expected_files",
    [
        ("migration", {"test_migration_unmarked.py", "test_migrations.py", "test_explicit.py"}),
        ("not migration", {"test_plain.py"}),
        ("", {"test_plain.py", "test_migration_unmarked.py", "test_migrations.py", "test_explicit.py"}),
    ],
)
def test_migration_selection_includes_unmarked_migration_files(pytester, expression, expected_files):
    pytester.makeconftest(
        """
        from apigateway.tests import conftest as project_tests

        if hasattr(project_tests, "pytest_collection_modifyitems"):
            pytest_collection_modifyitems = project_tests.pytest_collection_modifyitems
        """
    )
    pytester.makeini("[pytest]\nmarkers = migration: migration tests\n")
    pytester.makepyfile(
        test_plain="def test_plain(): pass",
        test_migration_unmarked="def test_unmarked(): pass",
        test_migrations="def test_unmarked_plural(): pass",
        test_explicit="import pytest\npytestmark = pytest.mark.migration\ndef test_marked(): pass",
    )
    args = ["--ds=apigateway.settings", "--nomigrations", "-p", "no:pretty", "-q"]
    if expression:
        args.extend(["-m", expression])

    result = pytester.inline_run("--collect-only", *args)

    assert result.ret == pytest.ExitCode.OK
    session = result.getcall("pytest_collection_finish").session
    assert {item.path.name for item in session.items} == expected_files


@pytest.mark.parametrize(
    ("layer", "source", "message"),
    [
        ("unit", "@pytest.mark.django_db\ndef test_bad(): pass", "database tests"),
        (
            "unit",
            "from django import test\nclass Base(test.TestCase): pass\nclass TestCase(Base):\n    def test_sql(self): pass",
            "Django TestCase",
        ),
        ("unit", "def test_bad(django_db_blocker): pass", "database tests"),
        ("unit", "def test_bad(django_db_setup): pass", "database tests"),
        ("unit", "def test_bad(live_server): pass", "database tests"),
        ("unit", "def test_bad(unblock): pass", "database tests"),
        ("acceptance", "@pytest.mark.acceptance('case')\ndef test_bad(rf, live_server): pass", "client tests"),
        (
            "acceptance",
            "@pytest.mark.acceptance('case', unknown=True)\ndef test_bad(live_server): pass",
            "scenario-id",
        ),
        (
            "acceptance",
            "@pytest.mark.acceptance('case')\ndef test_one(live_server): pass\n@pytest.mark.acceptance(scenario='case')\ndef test_two(live_server): pass",
            "duplicate scenario",
        ),
        ("unit", "def test_bad(indirect_db): pass", "database tests"),
        ("unit", "def test_bad(indirect_client): pass", "client tests"),
        ("unit", "def test_bad(async_client): pass", "client tests"),
        ("unit", "def test_bad(admin_client): pass", "client tests"),
        ("acceptance", "@pytest.mark.acceptance('case')\ndef test_bad(admin_client): pass", "client tests"),
        ("acceptance", "@pytest.mark.acceptance('case')\ndef test_bad(): pass", "live_server"),
        ("unit", "@pytest.mark.migration\ndef test_bad(): pass", "migrations belong"),
        ("acceptance", "def test_bad(): pass", "scenario-id"),
        ("acceptance", "@pytest.mark.acceptance(' ')\ndef test_bad(): pass", "scenario-id"),
        ("integration", "@pytest.mark.acceptance('case')\ndef test_bad(): pass", "acceptance scenarios belong"),
        ("other", "def test_bad(): pass", "place test"),
    ],
)
def test_rejects_misplaced_tests_at_collection(pytester, monkeypatch, layer, source, message):

    monkeypatch.setattr(project_tests, "_TEST_ROOT", pytester.path)
    pytester.makeconftest(
        """
        import pytest
        from apigateway.tests.conftest import pytest_collection_modifyitems

        @pytest.fixture
        def indirect_client(client):
            return client

        @pytest.fixture
        def unblock(django_db_blocker):
            return django_db_blocker

        @pytest.fixture
        def indirect_db(db):
            pass
        """
    )
    directory = pytester.mkdir(layer)
    if layer == "unit":
        shutil.copyfile(Path(project_tests.__file__).parent / "unit/conftest.py", directory / "conftest.py")
    (directory / "test_layer.py").write_text(f"import pytest\n{source}\n", encoding="utf-8")
    result = pytester.runpytest_inprocess("--collect-only", "--ds=apigateway.settings", "-q", "-p", "no:pretty")
    assert result.ret == pytest.ExitCode.USAGE_ERROR
    assert message in result.stderr.str()


@pytest.mark.parametrize("warm", [False, True], ids=["unit-only", "after-integration"])
def test_unit_rejects_dynamic_db_fixtures_even_when_cached(pytester, monkeypatch, warm):
    tests = Path(project_tests.__file__).parent
    monkeypatch.setenv("PYTHONPATH", str(tests.parents[1]), prepend=os.pathsep)
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    shutil.copyfile(tests / "conftest.py", pytester.path / "conftest.py")
    pytester.makeini("[pytest]\nmarkers = no_meta_schema: skip schema creation")
    (pytester.mkdir("integration") / "test_db.py").write_text(
        "def test_create_tables(db, live_server): assert live_server.url"
    )
    unit = pytester.mkdir("unit")
    shutil.copyfile(tests / "unit/conftest.py", unit / "conftest.py")
    (unit / "test_dynamic.py").write_text(
        """
import pytest
from apigateway.core.models import Gateway

@pytest.fixture
def gateway_count(request):
    request.getfixturevalue("db")
    return Gateway.objects.count()

def test_dynamic(gateway_count):
    assert gateway_count >= 0

@pytest.fixture
def nested_request(request):
    return request.getfixturevalue

@pytest.mark.parametrize("name", ["live_server", "django_db_setup", "django_db_blocker"])
def test_session_fixture(request, nested_request, name):
    for get_fixture in (request.getfixturevalue, nested_request):
        with pytest.raises(pytest.fail.Exception, match="database tests belong under tests/integration/"):
            get_fixture(name)

def test_allowed_fixture(request):
    assert request.getfixturevalue("settings")
    with pytest.raises(RuntimeError, match="Database access not allowed"):
        Gateway.objects.count()
"""
    )
    paths = ["integration", "unit"] if warm else ["unit"]
    result = pytester.runpytest_subprocess(
        *paths, "--ds=apigateway.settings", "--nomigrations", "-p", "no:pretty", timeout=45
    )
    result.assert_outcomes(passed=5 if warm else 4, errors=1)
    assert "database tests belong under tests/integration/" in result.stdout.str()
