"""Anonymous access for Dashboard-owned DRF routes exposed by EndpointEnumerator."""

import re

import pytest
from ddf import G
from django.urls import resolve, reverse
from rest_framework.schemas.generators import EndpointEnumerator
from rest_framework.test import APIClient

from apigateway.apps.skill.constants import SkillStatusEnum
from apigateway.core.constants import GatewayStatusEnum
from apigateway.core.models import Gateway
from apigateway.tests.utils.skill_db import create_skill

pytestmark = pytest.mark.no_meta_schema

PUBLIC_GETS = {
    "openapi.v2.open.well_known.oauth_protected_resource",
    "skill_marketplace.skill.public_download",
    "version_log.list_versions",
}


def _protected_endpoints():
    for template, method, callback in EndpointEnumerator().get_api_endpoints():
        if not callback.cls.__module__.startswith("apigateway."):
            continue
        # A numeric gateway name would match the legacy gateway_id route.
        url = re.sub(r"\{\w+\}", "1", template.replace("{gateway_name}", "demo"))
        match = resolve(url)
        assert match.func is callback, (template, match)
        if method == "GET" and match.url_name in PUBLIC_GETS:
            continue
        if method == "POST" and match.url_name == "openapi.v2.inner.monitor.alarm_callback":
            continue  # Uses a callback token, checked independently below.
        yield pytest.param(method, url, id=f"{method} {template}")


@pytest.mark.parametrize(("method", "url"), _protected_endpoints())
def test_unauthenticated_request_is_rejected_before_business_validation(method, url):
    response = APIClient(enforce_csrf_checks=True).generic(method, url)
    assert response.status_code == 401, response.content
    data = response.json()
    if url.startswith("/backend/api/v1/"):
        assert data["result"] is False
        assert data["code"] == 40101
    else:
        assert data["error"]["code"] == "UNAUTHENTICATED"


@pytest.mark.parametrize("query", ["", "?token=wrong-token"], ids=["missing", "invalid"])
def test_anonymous_callback_requires_valid_token(query, settings, mocker):
    settings.BKMONITOR_CALLBACK_TOKEN = "test-callback-token"
    send_task = mocker.patch("apigateway.apis.v2.inner.monitor_views.monitor_app_request.apply_async")
    url = reverse("openapi.v2.inner.monitor.alarm_callback", kwargs={"alarm_type": "app_request"})
    response = APIClient(enforce_csrf_checks=True).post(f"{url}{query}", {"alert_name": "test-alert"}, format="json")
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "INVALID_ARGUMENT"
    assert "token" in error["message"]
    send_task.assert_not_called()


def test_anonymous_version_log(settings, tmp_path):
    settings.VERSION_LOG_DIR = str(tmp_path)
    (tmp_path / "CHANGELOG.md").write_text("2026-01-05\nv1.0.0\nFirst release", encoding="utf-8")
    response = APIClient().get(reverse("version_log.list_versions"), HTTP_ACCEPT_LANGUAGE="zh-hans")
    assert response.status_code == 200
    assert response.json()["data"] == [{"date": "2026-01-05", "version": "v1.0.0", "content": "v1.0.0\nFirst release"}]


def test_anonymous_oauth_metadata(settings):
    settings.BK_AUTH_SERVER_URL = "https://auth.example.test"
    resource = "https://gateway.example.test/mcp/"
    url = reverse("openapi.v2.open.well_known.oauth_protected_resource")
    response = APIClient().get(url, {"resource": resource})
    assert response.status_code == 200
    assert response.json() == {
        "resource": resource,
        "authorization_servers": [settings.BK_AUTH_SERVER_URL],
        "bearer_methods_supported": ["header"],
    }


@pytest.mark.django_db
def test_anonymous_skill_download_rejects_missing_skill():
    url = reverse("skill_marketplace.skill.public_download", kwargs={"skill_id": "g_demo_missing"})
    response = APIClient().get(url)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.django_db
def test_anonymous_skill_download_allows_published_skill_and_rejects_archived_skill():
    gateway = G(Gateway, name="demo", status=GatewayStatusEnum.ACTIVE.value)
    skill = create_skill("anonymous-download", gateway=gateway)
    url = reverse("skill_marketplace.skill.public_download", kwargs={"skill_id": "g_demo_anonymous-download"})
    client = APIClient()

    response = client.get(url)
    assert response.status_code == 200
    assert response["Content-Disposition"] == 'attachment;filename="g_demo_anonymous-download-1.0.0.zip"'
    response.close()

    skill.status = SkillStatusEnum.ARCHIVED.value
    skill.save(update_fields=["status"])

    response = client.get(url)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
