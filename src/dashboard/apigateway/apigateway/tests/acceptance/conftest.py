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
import json
from contextlib import ExitStack
from datetime import timedelta
from inspect import signature
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

import httpx2
import jwt
import pytest
from apigw_manager.apigw.helper import make_default_public_key_manager
from celery import Celery
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from ddf import G
from django.conf import settings
from django.core.handlers.wsgi import WSGIHandler
from django.core.signals import request_started
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apigateway.apps.rbac.constants import GATEWAY_MEMBER_EXPIRE_DAYS, GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.resource import ResourceHandler
from apigateway.common.factories import SchemaFactory
from apigateway.core.constants import ProxyTypeEnum
from apigateway.core.models import Proxy, Resource

GATEWAY_SIGNER = "acceptance-gateway"
LOGIN_USER_INFO_URL = "https://bk-login.example.test/userinfo/"
SCENARIO_HEADER = "X-Acceptance-Scenario"
_SCENARIO_ID = pytest.StashKey[str]()


@pytest.fixture
def broker_sends(mocker):
    # Real commits run on_commit callbacks. Stop at the broker boundary, before delivery to workers.
    send_signature = signature(Celery.send_task)
    send = mocker.patch.object(Celery, "send_task", autospec=True)

    def sent(*task_names):
        messages = (send_signature.bind(*call.args, **call.kwargs).arguments for call in send.call_args_list)
        return [
            (msg["name"], tuple(msg.get("args") or ()), msg.get("kwargs"))
            for msg in messages
            if msg["name"] in task_names
        ]

    return sent


@pytest.fixture
def http_client(live_server, broker_sends, request):
    """Give each actor a separate cookie jar on this worker's ephemeral server."""
    scenario_id = uuid4().hex
    request.node.stash[_SCENARIO_ID] = scenario_id
    with ExitStack() as clients:

        def create(*, headers=None):
            # Avoid delayed ACK stalls on live_server's loopback sockets. Cookies stay with the actor.
            client = httpx2.Client(
                base_url=live_server.url,
                headers={"Connection": "close", **(headers or {}), SCENARIO_HEADER: scenario_id},
                timeout=15.0,
                trust_env=False,
            )
            return clients.enter_context(client)

        yield create


@pytest.fixture
def anonymous_client(http_client):
    return http_client()


@pytest.fixture(scope="session")
def gateway_signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def app_client(gateway_signing_key, http_client):
    public_key = gateway_signing_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    make_default_public_key_manager().set(GATEWAY_SIGNER, public_key.decode("ascii"))

    def make_client(app_code="acceptance-app", *, username="", tenant_id=None):
        token = jwt.encode(
            {
                "app": {"bk_app_code": app_code, "verified": True, "tenant_id": tenant_id or ""},
                "user": {"bk_username": username, "verified": bool(username), "tenant_id": tenant_id or ""},
            },
            gateway_signing_key,
            algorithm="RS512",
            headers={"kid": GATEWAY_SIGNER},
        )
        headers = {"X-Bkapi-JWT": token}
        if tenant_id is not None:
            headers["X-Bk-Tenant-Id"] = tenant_id
        return http_client(headers=headers)

    return make_client


@pytest.fixture(autouse=True)
def user_login_settings(request):
    if "user_client" not in request.fixturenames:
        yield
        return

    # Enter before the pytest-django settings fixture so test overrides unwind first.
    # Use host-only cookies on loopback.
    with override_settings(
        BKAUTH_USER_INFO_APIGW_URL=LOGIN_USER_INFO_URL,
        BKAUTH_BACKEND_TYPE="bk_token",
        BKAUTH_USE_MOCKED_USER_INFO=False,
        CSRF_USE_SESSIONS=False,
        CSRF_COOKIE_DOMAIN=None,
        SESSION_COOKIE_DOMAIN=None,
    ):
        yield


@pytest.fixture
def user_client(http_client):
    login_accounts = {}

    def get_login_account(request):
        assert request.method == "GET"
        assert str(request.url.copy_with(query=None)) == LOGIN_USER_INFO_URL
        account = login_accounts.get(request.url.params["bk_token"])
        if account is None:
            return httpx2.Response(401, json={"error": {"message": "Unknown test login ticket"}})
        return httpx2.Response(200, json={"data": account})

    transport = httpx2.MockTransport(get_login_account)
    with (
        httpx2.Client(transport=transport) as bk_login,
        patch("bkpaas_auth.core.http.get_http_client", return_value=bk_login),
    ):

        def login(username, *, tenant_id="default"):
            ticket = f"test-ticket-{username}-{tenant_id}"
            login_accounts[ticket] = {"bk_username": username, "tenant_id": tenant_id}
            client = http_client()
            client.cookies["bk_token"] = ticket
            # Preparing the cookie jar does not count as exercising the scenario.
            response = client.get(reverse("accounts.userinfo"), headers={SCENARIO_HEADER: "login-bootstrap"})
            assert response.status_code == 200, response.content
            assert response.json()["data"]["username"] == username
            client.headers["X-CSRFToken"] = client.cookies[settings.CSRF_COOKIE_NAME]
            return client

        yield login


@pytest.fixture
def gateway_admin_client(user_client):
    def login(gateway, *, username="acceptance-admin"):
        membership = {
            "role": GatewayRoleEnum.ADMINISTRATOR.value,
            "expires": timezone.now() + timedelta(days=GATEWAY_MEMBER_EXPIRE_DAYS),
            "updated_by": username,
        }
        GatewayMember.objects.update_or_create(
            gateway=gateway,
            username=username,
            defaults=membership,
            create_defaults={**membership, "created_by": username},
        )
        return user_client(username, tenant_id=gateway.tenant_id)

    return login


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    """Require a live HTTP exchange during the test beyond login setup."""
    port = str(urlsplit(item.funcargs["live_server"].url).port)
    scenario_id = item.stash.get(_SCENARIO_ID, None)
    scenario_header = "HTTP_" + SCENARIO_HEADER.upper().replace("-", "_")
    received = False

    def observe(sender, environ=None, **kwargs):
        nonlocal received
        if (
            scenario_id
            and isinstance(sender, type)
            and issubclass(sender, WSGIHandler)
            and environ is not None
            and environ.get(scenario_header) == scenario_id
            and environ.get("SERVER_PORT") == port
        ):
            received = True

    request_started.connect(observe)
    try:
        result = yield
    finally:
        request_started.disconnect(observe)
    assert received, "L3 must send a business HTTP request to live_server during the test"
    return result


@pytest.fixture
def make_resource(fake_gateway, fake_backend):
    """Seed distinct public routes with an explicit permission requirement."""

    def create(name):
        path = f"/{name}"
        resource = G(
            Resource,
            gateway=fake_gateway,
            name=name,
            method="GET",
            path=path,
            is_public=True,
            allow_apply_permission=True,
        )
        ResourceHandler.save_auth_config(
            resource.id,
            {
                "skip_auth_verification": False,
                "auth_verified_required": True,
                "app_verified_required": True,
                "resource_perm_required": True,
            },
        )
        G(
            Proxy,
            type=ProxyTypeEnum.HTTP.value,
            resource=resource,
            backend=fake_backend,
            _config=json.dumps({"method": "GET", "path": path, "match_subpath": False, "timeout": 30}),
            schema=SchemaFactory().get_proxy_schema(ProxyTypeEnum.HTTP.value),
        )
        return resource

    return create


@pytest.fixture
def fake_resource(make_resource):
    return make_resource("catalog")


@pytest.fixture
def fake_resource1(make_resource):
    return make_resource("orders")


@pytest.fixture
def fake_resource2(make_resource):
    return make_resource("invoices")
