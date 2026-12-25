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
from ddf import G
from django.urls import reverse

from apigateway.apps.label.models import APILabel, ResourceLabel
from apigateway.core.models import Gateway
from apigateway.tests.acceptance.helpers import read


@pytest.mark.acceptance("resource.batch-labels-respect-gateway")
def test_foreign_label_rejects_whole_batch_before_writes_or_success_audits(
    admin, fake_gateway, fake_resource, fake_resource1, fake_resource2
):
    old = G(APILabel, gateway=fake_gateway, name="original")
    local = G(APILabel, gateway=fake_gateway, name="local")
    foreign = G(APILabel, gateway=G(Gateway), name="foreign")
    all_resources = (fake_resource, fake_resource1, fake_resource2)
    for resource in all_resources:
        G(ResourceLabel, resource=resource, api_label=old)
    gateway = {"gateway_id": fake_gateway.id}
    batch_url = reverse("resource.batch_update_destroy", kwargs=gateway)

    def details():
        return [
            read(admin, reverse("resource.retrieve_update_destroy", kwargs={**gateway, "id": r.id}))
            for r in all_resources
        ]

    def successes():
        logs = read(admin, reverse("audit.logs.list", kwargs=gateway), op_type="modify", op_object_type="resource")
        return [log for log in logs["results"] if log["op_status"] == "success"]

    original = details()
    assert all(item["labels"] == [{"id": old.id, "name": old.name}] for item in original)
    assert all(item["is_public"] and item["allow_apply_permission"] for item in original)
    payload = {
        "ids": [fake_resource.id, fake_resource1.id],
        "is_public": False,
        "allow_apply_permission": False,
        "is_update_labels": True,
    }
    rejected = admin.put(batch_url, json={**payload, "label_ids": [local.id, foreign.id]})
    assert rejected.status_code == 400, rejected.content
    assert rejected.json()["error"]["code"] == "INVALID_ARGUMENT"
    assert details() == original
    assert successes() == []

    changed = admin.put(batch_url, json={**payload, "label_ids": [local.id]})
    assert changed.status_code == 204, changed.content
    first, second, untouched = details()
    for modified in [first, second]:
        assert modified["is_public"] is False
        assert modified["allow_apply_permission"] is False
        assert modified["labels"] == [{"id": local.id, "name": local.name}]
    assert untouched == original[2]
    (audit,) = successes()
    assert audit["data_after"]["label_ids"] == [local.id]
    assert sorted(audit["op_object_id"].split(";")) == sorted(str(resource_id) for resource_id in payload["ids"])
