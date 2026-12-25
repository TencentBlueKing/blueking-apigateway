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
import pytest
from django.urls import reverse


@pytest.mark.acceptance("stage.invalid-health-check-keeps-config")
def test_rejected_health_check_update_keeps_stage_configuration(gateway_admin_client, fake_stage, fake_backend):
    client = gateway_admin_client(fake_stage.gateway)
    stage = {"gateway_id": fake_stage.gateway_id, "id": fake_stage.id}
    url = reverse("stage.retrieve-update-destroy", kwargs=stage)
    backends_url = reverse("stage.backend-list", kwargs=stage)

    def update(description, http_statuses):
        return client.put(
            url,
            json={
                "name": fake_stage.name,
                "description": description,
                "backends": [
                    {
                        "id": fake_backend.id,
                        "config": {
                            "timeout": 30,
                            "loadbalance": "roundrobin",
                            "hosts": [
                                {"scheme": "https", "host": "first.example.test"},
                                {"scheme": "https", "host": "second.example.test"},
                            ],
                            "checks": {"active": {"type": "https", "healthy": {"http_statuses": http_statuses}}},
                        },
                    }
                ],
            },
        )

    saved = update("valid configuration", [200, 204])
    assert saved.status_code == 204, saved.content
    before = client.get(url)
    assert before.status_code == 200, before.content
    previous = before.json()["data"]
    assert previous["description"] == "valid configuration"
    saved_backends = client.get(backends_url)
    assert saved_backends.status_code == 200, saved_backends.content
    (backend,) = saved_backends.json()["data"]
    assert backend["id"] == fake_backend.id
    assert backend["config"]["checks"]["active"]["healthy"]["http_statuses"] == [200, 204]

    def audits():
        logs = reverse("audit.logs.list", kwargs={"gateway_id": fake_stage.gateway_id})
        result = client.get(logs, params={"op_type": "modify", "op_object_type": "stage"})
        assert result.status_code == 200, result.content
        return result.json()["data"]["count"]

    committed = audits()
    assert committed > 0
    rejected = update("invalid configuration", [])
    assert rejected.status_code == 400, rejected.content
    assert "http_statuses" in rejected.json()["error"]["message"]

    assert audits() == committed
    reread = client.get(url)
    assert reread.status_code == 200, reread.content
    current = reread.json()["data"]
    assert current["description"] == previous["description"]
    reread_backends = client.get(backends_url)
    assert reread_backends.status_code == 200, reread_backends.content
    assert reread_backends.json()["data"] == [backend]
