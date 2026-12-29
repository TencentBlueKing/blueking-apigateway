import runpy
from pathlib import Path

import pytest

DASHBOARD_ROOT = Path(__file__).resolve().parents[5]
GUARD = DASHBOARD_ROOT / "lint/check_test_layers.py"
CHECK_FILE = runpy.run_path(str(GUARD))["check_file"]


@pytest.mark.parametrize(
    ("path", "source", "message"),
    [
        ("unit/test_x.py", "from django import test as t\nclass X(t.TestCase): pass", "django.test.TestCase"),
        ("unit/test_x.py", "from django.test import SimpleTestCase", "cannot import"),
        ("unit/test_x.py", "from django.test import *", "cannot import"),
        ("unit/test_x.py", "import rest_framework.test as t\nt.APIClient()", "rest_framework.test.APIClient"),
        ("unit/test_x.py", "def test_bad(django_db_blocker): pass", "django_db_blocker fixture"),
        ("unit/test_x.py", "def test_bad(django_db_setup): pass", "django_db_setup fixture"),
        ("unit/test_x.py", "def test_bad(live_server): pass", "live_server fixture"),
        ("unit/test_x.py", "def test_bad(client): pass", "client fixture"),
        ("unit/conftest.py", 'def foo(request): request.getfixturevalue("db")', "db fixture"),
        ("unit/test_x.py", 'request.getfixturevalue(argname="django_db_blocker")', "django_db_blocker fixture"),
        ("acceptance/test_x.py", 'request.getfixturevalue("client")', "client fixture"),
        ("unit/conftest.py", "import pytest\n@pytest.fixture\ndef bad(client): pass", "client fixture"),
        (
            "acceptance/conftest.py",
            "from pytest import fixture as fx\n@fx()\nasync def bad(*, async_client): pass",
            "async_client fixture",
        ),
        (
            "acceptance/test_x.py",
            'from unittest.mock import patch\npatch.dict(in_dict="apigateway.core.models.CONFIG")',
            "cannot patch internal",
        ),
        ("acceptance/test_x.py", "from rest_framework import test\ntest.APIClient()", "rest_framework.test.APIClient"),
        ("acceptance/test_x.py", "import django.test\ndjango.test.RequestFactory()", "django.test.RequestFactory"),
        ("acceptance/test_x.py", "from apigateway.tests.utils.testing import create_request", "cannot import"),
        ("acceptance/test_x.py", "def test_bad(async_rf): pass", "async_rf fixture"),
        ("acceptance/test_x.py", "get_view().as_view()", "cannot call as_view"),
        ("acceptance/test_x.py", "get_client().force_authenticate()", "establish request identity"),
        ("acceptance/test_x.py", 'mocker.patch("apigateway.apis.foo.serializers.validate")', "cannot patch internal"),
        ("acceptance/test_x.py", 'mocker.patch("apigateway.core.models.Gateway")', "cannot patch internal"),
        ("test_unclassified.py", "def test_example(): pass", "Place the test in"),
        ("utils/example_test.py", "def test_example(): pass", "Place the test in"),
        (
            "unit/test_example.py",
            "from apigateway.tests.integration.helper import data",
            "across test layers",
        ),
        ("unit/test_example.py", "from .. import acceptance", "across test layers"),
        (
            "integration/conftest.py",
            "from apigateway.tests import unit",
            "across test layers",
        ),
        (
            "unit/test_example.py",
            "from rest_framework.test import APIClient as DashboardClient",
            "cannot import rest_framework.test.APIClient",
        ),
        (
            "unit/test_example.py",
            "from django.test.client import Client as DashboardClient",
            "cannot import django.test.client.Client",
        ),
        (
            "unit/test_example.py",
            "def test_example(request_view): pass",
            "cannot take the request_view fixture",
        ),
        (
            "unit/test_example.py",
            "def test_example(transactional_db): pass",
            "cannot take the transactional_db fixture",
        ),
        (
            "acceptance/test_example.py",
            "def test_example(request_to_view): pass",
            "cannot take the request_to_view fixture",
        ),
        (
            "acceptance/test_example.py",
            "from rest_framework.test import APIRequestFactory",
            "cannot import rest_framework.test.APIRequestFactory",
        ),
        (
            "acceptance/test_example.py",
            "from rest_framework.test import APIClient",
            "cannot import rest_framework.test.APIClient",
        ),
        (
            "acceptance/test_example.py",
            "request.user = some_user",
            "establish request identity through the client",
        ),
        (
            "acceptance/test_example.py",
            'monkeypatch.setattr(http_request, "app", some_app)',
            "establish request identity through the client",
        ),
        (
            "acceptance/test_example.py",
            "client.force_authenticate(user=some_user)",
            "establish request identity through the client",
        ),
        (
            "acceptance/test_example.py",
            "client.force_login(some_user)",
            "establish request identity through the client",
        ),
        (
            "acceptance/test_example.py",
            "response = SomeView.as_view()(request)",
            "cannot call as_view()",
        ),
        (
            "acceptance/conftest.py",
            'mocker.patch("apigateway.apis.v2.open.views.resolve_app")',
            "cannot patch internal behavior",
        ),
        (
            "acceptance/test_example.py",
            'from unittest import mock as fake\nfake.patch("apigateway.biz.resource.exists")',
            "cannot patch internal behavior",
        ),
        (
            "acceptance/test_example.py",
            "from apigateway.service.permission import PermissionHandler as Handler\n"
            'mocker.patch.object(Handler, "check_permission")',
            "cannot patch internal behavior",
        ),
    ],
)
def test_guard_rejects_explicit_layer_violations(tmp_path, path, source, message):
    sample = tmp_path / path
    sample.parent.mkdir(parents=True, exist_ok=True)
    sample.write_text(source)
    assert any(message in issue for _, issue in CHECK_FILE(sample, tmp_path))


@pytest.mark.parametrize(
    ("path", "source"),
    [
        (
            "acceptance/helpers.py",
            "def read(client): pass",
        ),
        ("unit/test_example.py", "def test_factory(rf): pass"),
        ("acceptance/test_example.py", "def test_scenario(live_server): pass"),
        ("utils/testing.py", "from rest_framework.test import APIRequestFactory"),
        (
            "unit/test_example.py",
            "from apigateway.tests.utils.testing import dummy_time\nfrom django.test import override_settings",
        ),
        (
            "unit/test_example.py",
            "from rest_framework.test import APIRequestFactory\nfrom django.test import RequestFactory",
        ),
        (
            "unit/test_x.py",
            "from django import test as t\nt.RequestFactory()",
        ),
        ("unit/apis/test_example.py", "from .. import helper"),
        (
            "integration/test_example.py",
            "from rest_framework.test import APIClient\ndef test_example(db, request_view):\n    return APIClient()",
        ),
        (
            "acceptance/conftest.py",
            "import httpx2\n"
            'mocker.patch("apigateway.components.bk_login.fetch_user")\n'
            'mocker.patch("apigateway.components.external_service.call")\n'
            "data.user = some_user",
        ),
    ],
)
def test_guard_allows_shared_helpers_and_supported_clients(tmp_path, path, source):
    sample = tmp_path / path
    sample.parent.mkdir(parents=True, exist_ok=True)
    sample.write_text(source)
    assert CHECK_FILE(sample, tmp_path) == []


@pytest.mark.parametrize("symlink", [True, False])
def test_active_overlay_is_checked_once_and_inactive_external_checkout_is_ignored(
    tmp_path, monkeypatch, capsys, symlink
):
    monkeypatch.chdir(tmp_path)
    package = tmp_path / "apigateway/apigateway"
    te = package / "editions/te"
    dormant = (tmp_path / "external" if symlink else te) / "tests"
    dormant.mkdir(parents=True)
    (dormant / "test_old_layout.py").write_text("def test_old(): pass")
    source = package / "editions/ee/tests/unit/test_bad.py"
    source.parent.mkdir(parents=True)
    source.write_text("from django.test import TestCase")
    if symlink:
        te.symlink_to(dormant.parent)
    active = package / "tests/unit/test_bad.py"
    active.parent.mkdir(parents=True)
    active.symlink_to(source)
    assert runpy.run_path(str(GUARD))["main"]() == 1
    (diagnostic,) = capsys.readouterr().out.splitlines()
    assert "tests/unit/test_bad.py" in diagnostic
    assert "django.test.TestCase" in diagnostic

    # The same external source must be checked once activated by editionctl.
    (package / "tests/test_old_layout.py").symlink_to(dormant / "test_old_layout.py")
    assert runpy.run_path(str(GUARD))["main"]() == 1
    assert "Place the test in" in capsys.readouterr().out
