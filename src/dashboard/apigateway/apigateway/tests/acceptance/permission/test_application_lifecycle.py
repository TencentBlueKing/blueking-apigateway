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
from urllib.parse import urlencode

import pytest
from django.urls import reverse

from apigateway.tests.acceptance.helpers import data

from .http_helpers import REQUESTER, app_grants


@pytest.mark.acceptance("permission.app-request-approval-revocation")
def test_request_approval_and_revocation_are_visible_to_the_app(
    app_client, gateway_admin_client, user_client, fake_gateway, settings
):
    settings.ENABLE_ITSM4_PERMISSION_APPLY = False
    settings.ENABLE_MULTI_TENANT_MODE = False
    requester = app_client(REQUESTER)
    admin = gateway_admin_client(fake_gateway)
    unrelated_user = user_client("unrelated-user")
    gateway = {"gateway_id": fake_gateway.id}
    apply_url = reverse("openapi.v2.open.gateway.permissions.apply", kwargs={"gateway_name": fake_gateway.name})
    application_url = reverse("permissions.app-permission-apply", kwargs=gateway)
    approval_url = reverse("permissions.app-permission-apply.approval", kwargs=gateway)

    def grants():
        return app_grants(requester, "gateway", gateway_name=fake_gateway.name)

    submitted = requester.post(
        apply_url,
        json={
            "target_app_code": REQUESTER,
            "applicant": "application-owner",
            "grant_dimension": "gateway",
            "reason": "Read catalog data",
        },
    )
    record_id = data(submitted)["record_id"]
    assert grants() == []

    (application,) = data(admin.get(application_url))["results"]
    assert application["bk_app_code"] == REQUESTER
    assert application["status"] == "pending"

    approval = {"ids": [application["id"]], "status": "approved", "comment": "Approved for catalog access"}
    blocked = unrelated_user.post(approval_url, json=approval)
    assert blocked.status_code == 403, blocked.content
    assert blocked.json()["error"]["code"] == "NO_PERMISSION"
    pending_url = reverse("permissions.app-permission-apply.detail", kwargs={**gateway, "id": application["id"]})
    assert data(admin.get(pending_url))["status"] == "pending"
    assert grants() == []

    approved = admin.post(approval_url, json=approval)
    assert approved.status_code == 201, approved.content
    record_url = reverse("permissions.app-permission-records.detail", kwargs={**gateway, "id": record_id})
    assert data(admin.get(record_url))["status"] == "approved"

    (grant,) = grants()
    assert grant["gateway_name"] == fake_gateway.name
    assert grant["bk_app_code"] == REQUESTER
    revoke_url = reverse("permissions.app-gateway-permissions.delete", kwargs=gateway)
    revoked = admin.delete(f"{revoke_url}?{urlencode({'ids': grant['id']})}")
    assert revoked.status_code == 204, revoked.content
    assert grants() == []
