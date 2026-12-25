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
import socket
from unittest.mock import patch

import pytest
import requests
from ddf import G
from django.urls import reverse
from requests.adapters import HTTPAdapter

from apigateway.core.constants import GatewayKindEnum
from apigateway.core.models import GatewayRelatedApp


def _assert_provider_credentials(admin, probe_url, backend_id, stage_id, instances, credentials):
    # Simulate DNS and the provider's HTTP response. The connectivity endpoint must
    # restore each credential from saved configuration and put it on the outbound request.
    getaddrinfo = socket.getaddrinfo

    def resolve(host, port, *args, **kwargs):
        if host == "api.openai.com":
            return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("192.0.2.1", port))]
        return getaddrinfo(host, port, *args, **kwargs)

    for instance in instances:
        provider_response = requests.Response()
        provider_response.status_code = 200
        provider_response._content = b'{"data":[{"id":"available-model"}]}'
        with (
            patch.object(socket, "getaddrinfo", side_effect=resolve),
            patch.object(HTTPAdapter, "send", autospec=True, return_value=provider_response) as send,
        ):
            result = admin.post(
                probe_url,
                json={"backend_id": backend_id, "config": {"stage_id": stage_id, "instance": instance}},
            )
        assert result.status_code == 200, result.content
        assert result.json()["data"] == {"models": ["available-model"]}
        assert all(secret not in result.text for secret in credentials.values())
        send.assert_called_once()
        outbound = send.call_args.args[1]
        assert (outbound.method, outbound.url) == ("GET", "https://api.openai.com/v1/models")
        assert outbound.headers["Authorization"] == f"Bearer {credentials[instance['name']]}"


@pytest.mark.acceptance("backend.ai-masks-bound-to-instance")
def test_web_update_restores_only_matching_synced_instance_masks(
    app_client, gateway_admin_client, fake_gateway, monkeypatch, tmp_path
):
    fake_gateway.kind = GatewayKindEnum.AI.value
    fake_gateway.save(update_fields=["kind"])
    G(GatewayRelatedApp, gateway=fake_gateway, bk_app_code="deployer")
    admin = gateway_admin_client(fake_gateway)
    sync_url = reverse("openapi.v2.sync.gateway.stages.sync", kwargs={"gateway_name": fake_gateway.name})
    credentials = {"main": "alpha-secret", "backup": "beta-backup"}
    instances = [
        {
            "name": name,
            "provider": "openai",
            "priority": 10 if name == "main" else 0,
            "auth": {"header": {"Authorization": f"Bearer {value}"}},
        }
        for name, value in credentials.items()
    ]
    response = app_client("deployer").post(
        sync_url,
        json={
            "name": "prod",
            "description": "pool",
            "ai_backends": [{"name": "pool", "config": {"timeout": 60, "instances": instances}}],
        },
    )
    assert response.status_code == 200, response.content
    assert all(secret not in response.text for secret in credentials.values())
    stage_id = response.json()["data"]["id"]
    stage_url = reverse("stage.backend-list", kwargs={"gateway_id": fake_gateway.id, "id": stage_id})
    listed = admin.get(stage_url)
    assert listed.status_code == 200, listed.content
    assert all(secret not in listed.text for secret in credentials.values())
    row = next(item for item in listed.json()["data"] if item["name"] == "pool")
    url = reverse("backend.retrieve-update-destroy", kwargs={"gateway_id": fake_gateway.id, "id": row["id"]})

    def read():
        result = admin.get(url)
        assert result.status_code == 200, result.content
        assert all(secret not in result.text for secret in credentials.values())
        return result.json()["data"]

    original = read()["configs"][0]["instances"]
    masks = {item["name"]: item["api_key"] for item in original}
    assert masks == {"main": "al****et", "backup": "be****up"}

    def update(pool, description, timeout):
        return admin.put(
            url,
            json={
                "name": "pool",
                "type": "http",
                "kind": "ai",
                "description": description,
                "configs": [{"stage_id": stage_id, "timeout": timeout, "instances": pool}],
            },
        )

    saved = update(original[::-1], "changed", 90)
    assert saved.status_code == 200, saved.content
    before = read()
    assert before["description"] == "changed"
    assert before["configs"][0]["timeout"] == 90
    updated = before["configs"][0]["instances"]
    assert {item["name"]: item["api_key"] for item in updated} == masks

    probe_url = reverse("backend.test-connection", kwargs={"gateway_id": fake_gateway.id})
    # Requests prepares the provider request before the mocked HTTP transport.
    with monkeypatch.context() as provider_env:
        provider_env.setenv("no_proxy", "api.openai.com")
        provider_env.delenv("REQUESTS_CA_BUNDLE", raising=False)
        provider_env.delenv("CURL_CA_BUNDLE", raising=False)
        provider_env.setenv("NETRC", str(tmp_path / "netrc"))
        _assert_provider_credentials(admin, probe_url, row["id"], stage_id, updated, credentials)

    first, second = original
    for invalid, reason in (
        ([{**first, "name": "renamed"}, second], "掩码无法恢复"),
        ([{**first, "api_key": second["api_key"]}, {**second, "api_key": first["api_key"]}], "掩码无法恢复"),
        (
            [*original, {**second, "name": "extra", "api_key": "another-secret", "priority": 0}],
            "最多只能配置一个备用实例",
        ),
    ):
        rejected = update(invalid, "must not persist", 120)
        assert rejected.status_code == 400, rejected.content
        error = rejected.json()["error"]
        assert error["code"] == "INVALID_ARGUMENT"
        assert reason in error["message"]
        assert read() == before
