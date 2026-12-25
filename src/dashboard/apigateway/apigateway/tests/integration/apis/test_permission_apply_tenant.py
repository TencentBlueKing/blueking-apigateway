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

from apigateway.apps.permission.constants import ApplyStatusEnum, PermissionApplyExpireDaysEnum
from apigateway.apps.permission.models import AppPermissionApply, AppPermissionRecord
from apigateway.biz.resource_version import ResourceVersionHandler

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("surface", "grant_dimension"),
    [("web", "resource"), ("inner", "resource"), ("inner", "api"), ("open", "resource"), ("open", "gateway")],
)
@pytest.mark.parametrize(
    ("multi_tenant", "gateway_mode", "app_mode", "app_tenant_id", "allowed", "lookup"),
    [
        (False, "single", "single", "tenant-b", True, False),
        (False, "global", "single", "tenant-b", True, False),
        (True, "global", "single", "tenant-b", True, False),
        (True, "global", "global", "", True, False),
        (True, "single", "global", "", True, True),
        (True, "single", "single", "tenant-a", True, True),
        (True, "single", "single", "tenant-b", False, True),
    ],
)
def test_permission_application_tenant_contract(
    surface,
    grant_dimension,
    multi_tenant,
    gateway_mode,
    app_mode,
    app_tenant_id,
    allowed,
    lookup,
    settings,
    mocker,
    request_view,
    fake_gateway,
    fake_resource1,
    fake_release,
):
    settings.ENABLE_MULTI_TENANT_MODE = multi_tenant
    settings.ENABLE_ITSM4_PERMISSION_APPLY = False
    fake_gateway.tenant_mode = gateway_mode
    fake_gateway.tenant_id = "tenant-a" if multi_tenant else "default"
    fake_gateway.save(update_fields=["tenant_mode", "tenant_id"])
    get_app_info = mocker.patch(
        "apigateway.components.bkauth.get_app_info",
        return_value={"bk_tenant": {"mode": app_mode, "id": app_tenant_id}},
    )
    get_resources = mocker.patch.object(
        ResourceVersionHandler,
        "get_released_public_resources",
        wraps=ResourceVersionHandler.get_released_public_resources,
    )
    get_apps = mocker.patch(
        "apigateway.apis.web.docs.gateway.permission.views.get_paas_apps_by_username",
        return_value=[{"code": "test-app"}],
    )
    mail_owner = "biz.permission.manager" if surface == "web" else f"apis.v2.{surface}.views"
    send_mail = mocker.patch(f"apigateway.{mail_owner}.apply_async_on_commit")
    user = mocker.MagicMock(username="admin", tenant_id="tenant-a", is_authenticated=True)
    if surface == "web":
        view_name = "docs.gateway.permission.apply"
        data = {"bk_app_code": "test-app", "resource_name": fake_resource1.name, "reason": "tenant test"}
    else:
        view_name = (
            "openapi.v2.inner.gateway.permission.apply"
            if surface == "inner"
            else "openapi.v2.open.gateway.permissions.apply"
        )
        data = {"target_app_code": "test-app", "grant_dimension": grant_dimension, "reason": "tenant test"}
        if surface == "inner" and grant_dimension == "resource":
            data["resource_ids"] = [fake_resource1.id]
        elif surface == "open":
            data["applicant"] = "applicant"
            if grant_dimension == "resource":
                data["resource_names"] = [fake_resource1.name]

    response = request_view(
        method="POST",
        view_name=view_name,
        path_params={"gateway_name": fake_gateway.name},
        app=mocker.MagicMock(app_code="test-app"),
        user=user,
        data=data,
        HTTP_X_BK_TENANT_ID="tenant-a" if multi_tenant else "default",
    )
    result = response.json()
    assert response.status_code == (403 if not allowed else 200 if surface == "open" else 201), result

    if lookup:
        get_app_info.assert_called_once_with("test-app")
    else:
        get_app_info.assert_not_called()
    if surface == "web":
        get_apps.assert_called_once_with("admin", "tenant-a" if multi_tenant else "default")

    if not allowed:
        assert response.status_code == 403
        assert result["error"]["code"] == "NO_PERMISSION"
        if surface == "web":
            expected_message = f"应用【test-app】不属于网关【{fake_gateway.name}】所在租户，不能申请该网关资源权限。"
        else:
            expected_message = (
                "app_code=test-app is belongs to tenant tenant-b, should not apply the gateway of tenant tenant-a"
            )
        assert result["error"]["message"] == expected_message
        assert not AppPermissionRecord.objects.exists()
        assert not AppPermissionApply.objects.exists()
        get_resources.assert_not_called()
        send_mail.assert_not_called()
        return

    assert response.status_code == (200 if surface == "open" else 201)
    _assert_created_application(result["data"], surface, grant_dimension, fake_gateway, fake_resource1)
    send_mail.assert_called_once()


def _assert_created_application(data, surface, grant_dimension, gateway, resource):
    record = AppPermissionRecord.objects.get(id=data["record_id"])
    apply = AppPermissionApply.objects.get(apply_record_id=record.id)
    expected_expiry = (
        PermissionApplyExpireDaysEnum.SIX_MONTH.value
        if surface == "inner"
        else PermissionApplyExpireDaysEnum.FOREVER.value
    )
    for obj in (record, apply):
        assert obj.bk_app_code == "test-app"
        assert obj.gateway_id == gateway.id
        assert obj.resource_ids == ([resource.id] if grant_dimension == "resource" else [])
        assert obj.grant_dimension == ("resource" if grant_dimension == "resource" else "api")
        assert obj.reason == "tenant test"
        assert obj.expire_days == expected_expiry
        assert obj.applied_by == ("applicant" if surface == "open" else "admin")
        assert obj.status == ApplyStatusEnum.PENDING.value
    expected_fields = {"record_id", "itsm_ticket_id", "itsm_ticket_url"}
    if surface == "web":
        expected_fields.update({"bk_app_code", "gateway_name", "resource_name"})
        assert data["resource_name"] == resource.name
    elif surface == "inner":
        expected_fields.add("approval_url")
    assert set(data) == expected_fields
    assert data["itsm_ticket_id"] == ""
