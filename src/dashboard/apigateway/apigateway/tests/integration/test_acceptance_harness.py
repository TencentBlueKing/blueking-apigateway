import os
import shutil
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]
pytestmark = pytest.mark.no_meta_schema


def test_acceptance_requires_business_http_and_restores_login_settings(pytester, monkeypatch):
    tests = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("PYTHONPATH", str(tests.parents[1]), prepend=os.pathsep)
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    pytester.makeini(
        """
        [pytest]
        markers =
            acceptance(scenario): acceptance scenario
            no_meta_schema: skip schema creation
        """
    )
    shutil.copyfile(tests / "conftest.py", pytester.path / "conftest.py")
    integration = pytester.mkdir("integration")
    (integration / "test_live_server.py").write_text(
        """
import pytest
from django.conf import settings


@pytest.mark.no_meta_schema
def test_start_shared_server(live_server):
    assert settings.APIGW_JWT_PUBLIC_KEY_CACHE_MINUTES == 0
""",
        encoding="utf-8",
    )
    acceptance = pytester.mkdir("acceptance")
    shutil.copyfile(tests / "acceptance/conftest.py", acceptance / "conftest.py")
    (acceptance / "test_live_http.py").write_text(
        """
from urllib.parse import urlsplit

import httpx2
import pytest
from django.conf import settings as django_settings
from django.test import Client
from django.urls import reverse


@pytest.mark.acceptance("harness.login-only")
def test_login_only(user_client):
    user_client("alice")


@pytest.mark.acceptance("harness.in-process")
def test_in_process(live_server, anonymous_client):
    port = str(urlsplit(live_server.url).port)
    marker = anonymous_client.headers.get("X-Acceptance-Scenario", "")
    Client().get(reverse("accounts.userinfo"), SERVER_PORT=port, HTTP_X_ACCEPTANCE_SCENARIO=marker)


@pytest.mark.acceptance("harness.unrelated-http")
def test_unrelated_http(live_server, anonymous_client):
    httpx2.get(live_server.url + reverse("accounts.userinfo"), trust_env=False)


@pytest.mark.acceptance("harness.business-userinfo")
def test_business_userinfo(settings, user_client):
    settings.LANGUAGE_CODE = "en"
    client = user_client("alice")
    response = client.get(reverse("accounts.userinfo"))
    assert response.status_code == 200, response.content
    assert response.json()["data"]["username"] == "alice"


@pytest.mark.acceptance("harness.restored-settings")
def test_settings_restored(anonymous_client):
    assert getattr(django_settings, "BKAUTH_USER_INFO_APIGW_URL", None) != "https://bk-login.example.test/userinfo/"
    assert django_settings.APIGW_JWT_PUBLIC_KEY_CACHE_MINUTES == 0
    anonymous_client.get(reverse("accounts.userinfo"))
""",
        encoding="utf-8",
    )

    result = pytester.runpytest_subprocess(
        "--ds=apigateway.settings",
        "--nomigrations",
        "-p",
        "no:pretty",
        "--tb=short",
        "integration/test_live_server.py",
        "acceptance/test_live_http.py",
        timeout=45,
    )

    result.assert_outcomes(passed=3, failed=3)
    result.stdout.fnmatch_lines_random(
        [
            "FAILED acceptance/test_live_http.py::test_login_only - AssertionError:*",
            "FAILED acceptance/test_live_http.py::test_in_process - AssertionError:*",
            "FAILED acceptance/test_live_http.py::test_unrelated_http - AssertionError:*",
        ]
    )
    result.stdout.fnmatch_lines(
        [
            "E   AssertionError: L3 must send a business HTTP request*",
            "E   AssertionError: L3 must send a business HTTP request*",
            "E   AssertionError: L3 must send a business HTTP request*",
        ]
    )
