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
from types import SimpleNamespace

import pytest

from apigateway.apps.permission.models import AppPermissionApply, AppPermissionRecord
from apigateway.biz.permission import apply_web_document_resource_permission, check_app_can_apply_gateway_permission
from apigateway.common.error_codes import APIError
from apigateway.core.models import Release


@pytest.mark.no_meta_schema
def test_tenant_lookup_failure_prevents_eligibility(mocker, settings):
    settings.ENABLE_MULTI_TENANT_MODE = True
    mocker.patch(
        "apigateway.biz.permission.application.get_app_tenant_info",
        side_effect=RuntimeError("app lookup failed"),
    )

    with pytest.raises(RuntimeError, match="app lookup failed"):
        check_app_can_apply_gateway_permission("test-app", SimpleNamespace(tenant_mode="single", tenant_id="a"))


@pytest.mark.django_db
@pytest.mark.parametrize(
    "resource_state",
    ["unreleased", "private", "disabled", "app_auth_off", "permission_check_off", "apply_off", "wrong_name"],
)
def test_web_document_application_requires_applicable_snapshot(
    resource_state, fake_gateway, fake_resource1, fake_resource_version, fake_stage, fake_release, mocker
):
    # Change the published snapshot, keeping the editable resource applicable.
    resources = fake_resource_version.data
    resource = next(item for item in resources if item["id"] == fake_resource1.id)
    if resource_state == "unreleased":
        Release.objects.filter(pk=fake_release.pk).delete()
    elif resource_state == "private":
        resource["is_public"] = False
    elif resource_state == "disabled":
        resource["disabled_stages"] = [fake_stage.name]
    elif resource_state in {"app_auth_off", "permission_check_off"}:
        config = json.loads(resource["contexts"]["resource_auth"]["config"])
        config["app_verified_required" if resource_state == "app_auth_off" else "resource_perm_required"] = False
        resource["contexts"]["resource_auth"]["config"] = json.dumps(config)
    elif resource_state == "apply_off":
        resource["allow_apply_permission"] = False
    fake_resource_version.data = resources
    fake_resource_version.save(update_fields=["_data"])
    manager = mocker.patch("apigateway.biz.permission.application.PermissionDimensionManager.get_manager")

    with pytest.raises(APIError) as exc:
        apply_web_document_resource_permission(
            "test-app", fake_gateway, "missing" if resource_state == "wrong_name" else fake_resource1.name, "", "admin"
        )

    assert exc.value.code.code_name == "NOT_FOUND"
    assert str(exc.value.code.message) == "请检查资源是否已发布、公开、启用应用权限校验并允许申请权限。"
    manager.assert_not_called()
    assert not AppPermissionRecord.objects.exists()
    assert not AppPermissionApply.objects.exists()
