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
from django.urls import reverse

from apigateway.tests.acceptance.helpers import data

REQUESTER = "acceptance-requester"
APPLICANT = "app-owner"


def resource_request(client, gateway, *resources):
    return client.post(
        reverse("openapi.v2.open.gateway.permissions.apply", kwargs={"gateway_name": gateway.name}),
        json={
            "target_app_code": REQUESTER,
            "grant_dimension": "resource",
            "resource_names": [r.name for r in resources],
            "applicant": APPLICANT,
            "reason": "Read orders",
        },
    )


def mcp_request(client, *servers, app_code=REQUESTER):
    return client.post(
        reverse("openapi.v2.open.mcp_server.app.permissions.apply"),
        json={
            "bk_app_code": app_code,
            "mcp_server_ids": [server.id for server in servers],
            "applied_by": APPLICANT,
            "reason": "Read orders",
        },
    )


def app_grants(client, dimension="resource", *, gateway_name=None):
    url = reverse("openapi.v2.open.app.permissions.list")
    params = {"grant_dimension": dimension}
    if gateway_name is not None:
        params["gateway_name"] = gateway_name
    return data(client.get(url, params=params))["results"]


def mcp_resource_grants(client, server):
    url = reverse("openapi.v2.open.gateway.app.permissions.list")
    params = {
        "grant_dimension": "resource",
        "gateway_name": server.gateway.name,
        "target_app_code": f"v_mcp_{server.id}_{REQUESTER}",
    }
    return data(client.get(url, params=params))["results"]


def mcp_grants(client):
    url = reverse("openapi.v2.open.mcp_server.app.permissions.list")
    return data(client.get(url, params={"bk_app_code": REQUESTER}))["results"]


def record_url(kind, action, **kwargs):
    prefix = "openapi.v2.inner.mcp_server" if kind == "mcp_server" else "openapi.v2.inner"
    return reverse(f"{prefix}.permission.{action}", kwargs=kwargs)


def record_detail(client, kind, record_id):
    detail = record_url(kind, "apply-record-detail", record_id=record_id)
    item = data(client.get(detail, params={"target_app_code": REQUESTER}))
    record = item["record"] if kind == "mcp_server" else item
    assert record["id"] == record_id
    return record
