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

import datetime
import json
from typing import TypedDict
from unittest.mock import patch

import pytest
from ddf import G
from django.core.serializers.json import DjangoJSONEncoder

from apigateway.apps.audit.models import AuditEventLog
from apigateway.apps.permission.constants import ApplyStatusEnum, GrantDimensionEnum, GrantTypeEnum
from apigateway.apps.permission.models import (
    AppGatewayPermission,
    AppPermissionApply,
    AppPermissionApplyStatus,
    AppResourcePermission,
)
from apigateway.biz.audit import Auditor
from apigateway.biz.permission import (
    AppPermissionBuilder,
    ResourcePermissionBuilder,
    ResourcePermissionHandler,
    build_resource_permission_display,
)
from apigateway.common.exceptions import RequestValidationError
from apigateway.common.tenant.constants import (
    TENANT_ID_OPERATION,
    TenantModeEnum,
)
from apigateway.core.constants import StageStatusEnum
from apigateway.core.models import Gateway, Release, ReleasedResource, Resource, ResourceVersion, Stage
from apigateway.tests.utils.testing import load_required_json
from apigateway.utils.django import get_model_dict
from apigateway.utils.time import now_datetime

pytestmark = pytest.mark.django_db


class _GrantCase(TypedDict):
    gateway: Gateway
    resource_id: int
    bk_app_code: str


class TestPermissionDisplayNames:
    @pytest.mark.parametrize(
        "size, batch_sizes", [(100, [100]), (101, [100, 1]), (200, [100, 100]), (201, [100, 100, 1])]
    )
    def test_deduplicates_apps_and_users_and_batches(self, mocker, settings, size, batch_sizes):
        settings.ENABLE_MULTI_TENANT_MODE = True
        get_tenant = mocker.patch(
            "apigateway.biz.permission.permission.get_app_tenant_info_cached", return_value=("single", "tenant-1")
        )
        query = mocker.patch(
            "apigateway.components.bkuser.query_display_names_cached",
            side_effect=lambda tenant, names: [
                {"bk_username": name, "display_name": f"{tenant}:{name}"} for name in names.split(",")
            ],
        )
        records = [
            {
                "id": index,
                "bk_app_code": "app",
                "applied_by": f"user-{index}",
                "handled_by": ["user-0", "user-0"],
                "tenant_mode": "single",
                "tenant_id": "tenant-1",
            }
            for index in range(size)
        ]
        result = ResourcePermissionHandler.build_permission_display_names(records, force_convert=True)
        get_tenant.assert_called_once_with("app")
        assert [len(call.args[1].split(",")) for call in query.call_args_list] == batch_sizes
        assert result[size - 1]["applied_by"] == f"tenant-1:user-{size - 1}"
        assert result[0]["handled_by"] == ["tenant-1:user-0", "tenant-1:user-0"]

    def test_inner_tenant_rules_and_per_user_fallback(self, mocker, settings):
        settings.ENABLE_MULTI_TENANT_MODE = True
        tenants = {"local": ("single", "tenant-1"), "global": ("global", ""), "remote": ("single", "tenant-2")}
        mocker.patch(
            "apigateway.biz.permission.permission.get_app_tenant_info_cached", side_effect=tenants.__getitem__
        )
        query = mocker.patch(
            "apigateway.components.bkuser.query_display_names_cached",
            side_effect=lambda tenant, names: [
                {"bk_username": name, **({"display_name": f"{tenant}:{name}"} if name != "missing" else {})}
                for name in names.split(",")
                if name != "absent"
            ],
        )
        records = [
            {
                "id": 1,
                "bk_app_code": "local",
                "applied_by": "user",
                "handled_by": ["user", "absent", "missing", "user"],
                "tenant_mode": "single",
                "tenant_id": "tenant-1",
            },
            {
                "id": 2,
                "bk_app_code": "global",
                "applied_by": "user",
                "handled_by": ["user"],
                "tenant_mode": "single",
                "tenant_id": "tenant-1",
            },
            {
                "id": 3,
                "bk_app_code": "remote",
                "applied_by": "user",
                "handled_by": [],
                "tenant_mode": "global",
                "tenant_id": "",
            },
        ]
        result = ResourcePermissionHandler.build_permission_display_names(records)
        assert result == {
            1: {"applied_by": "user", "handled_by": ["tenant-1:user", "absent", "missing", "tenant-1:user"]},
            2: {"applied_by": "system:user", "handled_by": ["tenant-1:user"]},
            3: {"applied_by": "tenant-2:user", "handled_by": []},
        }
        assert {call.args[0] for call in query.call_args_list} == {"system", "tenant-1", "tenant-2"}

    def test_failures_are_reused_and_isolated_to_the_failed_batch(self, mocker, settings):
        settings.ENABLE_MULTI_TENANT_MODE = True
        get_tenant = mocker.patch(
            "apigateway.biz.permission.permission.get_app_tenant_info_cached", side_effect=RuntimeError("unavailable")
        )
        query = mocker.patch(
            "apigateway.components.bkuser.query_display_names_cached",
            side_effect=[RuntimeError("unavailable"), [{"bk_username": "user-100", "display_name": "last user"}]],
        )
        records = [
            {
                "id": index,
                "bk_app_code": "failed-app",
                "applied_by": "app-user",
                "handled_by": [f"user-{index}"],
                "tenant_mode": "single",
                "tenant_id": "tenant-1",
            }
            for index in range(101)
        ]
        result = ResourcePermissionHandler.build_permission_display_names(records)
        get_tenant.assert_called_once_with("failed-app")
        assert query.call_count == 2
        assert result[0] == {"applied_by": "app-user", "handled_by": ["user-0"]}
        assert result[100] == {"applied_by": "app-user", "handled_by": ["last user"]}

    def test_disabled_multi_tenancy_and_empty_input_make_no_queries(self, mocker, settings):
        settings.ENABLE_MULTI_TENANT_MODE = False
        get_tenant = mocker.patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
        query = mocker.patch("apigateway.components.bkuser.query_display_names_cached")
        assert ResourcePermissionHandler.build_permission_display_names([]) == {}
        assert ResourcePermissionHandler.build_permission_display_names(
            [{"id": 1, "bk_app_code": "app", "applied_by": "user", "handled_by": ["a", "b", "a"]}]
        ) == {1: {"applied_by": "user", "handled_by": ["a", "b", "a"]}}
        settings.ENABLE_MULTI_TENANT_MODE = True
        assert ResourcePermissionHandler.build_permission_display_names(
            [
                {
                    "id": 2,
                    "bk_app_code": "app",
                    "applied_by": "",
                    "handled_by": [],
                    "tenant_mode": "global",
                    "tenant_id": "",
                }
            ]
        ) == {2: {"applied_by": "", "handled_by": []}}
        get_tenant.assert_not_called()
        query.assert_not_called()


class TestRevokePermissionsByIds:
    @pytest.mark.parametrize("dimension", ["resource", "gateway", "mixed"])
    def test_revoke_selected_permissions_and_audit(self, dimension, fake_gateway, fake_resource):
        resource_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=fake_resource.id,
            bk_app_code="selected-app",
            grant_type=GrantTypeEnum.SYNC.value,
        )
        gateway_permission = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="selected-app")
        retained_resource_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=G(Resource, gateway=fake_gateway).id,
            bk_app_code="selected-app",
            grant_type=GrantTypeEnum.SYNC.value,
        )
        retained_gateway_permission = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="retained-app")
        other_gateway = G(Gateway)
        foreign_resource_permission = G(
            AppResourcePermission,
            gateway=other_gateway,
            resource_id=G(Resource, gateway=other_gateway).id,
            bk_app_code="selected-app",
        )
        foreign_gateway_permission = G(AppGatewayPermission, gateway=other_gateway, bk_app_code="selected-app")
        resource_ids = [resource_permission.id, resource_permission.id, foreign_resource_permission.id, -1]
        gateway_ids = [gateway_permission.id, gateway_permission.id, foreign_gateway_permission.id, -1]
        selected = []
        retained = [
            retained_resource_permission,
            retained_gateway_permission,
            foreign_resource_permission,
            foreign_gateway_permission,
        ]
        if dimension in ["resource", "mixed"]:
            selected.append((resource_permission, "授权维度：资源"))
        else:
            resource_ids = []
            retained.append(resource_permission)
        if dimension in ["gateway", "mixed"]:
            selected.append((gateway_permission, "授权维度：网关"))
        else:
            gateway_ids = []
            retained.append(gateway_permission)
        snapshots = [
            (permission, comment, str(permission), get_model_dict(permission)) for permission, comment in selected
        ]

        ResourcePermissionHandler.revoke_permissions_by_ids(
            gateway=fake_gateway,
            resource_dimension_ids=resource_ids,
            gateway_dimension_ids=gateway_ids,
            username="operator",
        )

        assert AuditEventLog.objects.count() == len(selected)
        for permission, comment, name, snapshot in snapshots:
            assert not type(permission).objects.filter(id=permission.id).exists()
            audit = AuditEventLog.objects.get(op_object_id=str(permission.id), comment=comment)
            assert audit.username == "operator"
            assert audit.op_object_group == str(fake_gateway.id)
            assert audit.op_type == "delete"
            assert audit.op_status == "success"
            assert audit.op_object_type == "permission"
            assert audit.op_object == name
            assert load_required_json(audit.data_before) == json.loads(json.dumps(snapshot, cls=DjangoJSONEncoder))
            assert load_required_json(audit.data_after) == {}
        for permission in retained:
            permission.refresh_from_db()

    @pytest.mark.parametrize("dimension", ["resource", "gateway"])
    @pytest.mark.parametrize("app_code", ["public", "personal"])
    def test_rejects_builtin_permission_before_any_deletion(self, dimension, app_code, fake_gateway, fake_resource):
        resource_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=fake_resource.id,
            bk_app_code=app_code if dimension == "resource" else "normal-app",
        )
        gateway_permission = G(
            AppGatewayPermission,
            gateway=fake_gateway,
            bk_app_code=app_code if dimension == "gateway" else "normal-app",
        )

        with pytest.raises(RequestValidationError, match="API 权限由系统管理"):
            ResourcePermissionHandler.revoke_permissions_by_ids(
                gateway=fake_gateway,
                resource_dimension_ids=[resource_permission.id],
                gateway_dimension_ids=[gateway_permission.id],
                username="operator",
            )

        resource_permission.refresh_from_db()
        gateway_permission.refresh_from_db()
        assert not AuditEventLog.objects.exists()

    def test_preserves_existing_visibility_filters(self, fake_gateway, fake_resource, settings):
        hidden_resource = G(Resource, gateway=fake_gateway)
        orphaned_permission = G(
            AppResourcePermission, gateway=fake_gateway, resource_id=hidden_resource.id, bk_app_code="orphaned-app"
        )
        hidden_resource.delete()
        test_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=fake_resource.id,
            bk_app_code=settings.DEFAULT_TEST_APP["bk_app_code"],
        )
        virtual_resource_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=fake_resource.id,
            bk_app_code="v_mcp_1_app",
        )
        virtual_gateway_permission = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="v_mcp_1_app")
        other_gateway = G(Gateway)
        foreign_resource_permission = G(
            AppResourcePermission,
            gateway=other_gateway,
            resource_id=fake_resource.id,
            bk_app_code="foreign-app",
        )
        foreign_gateway_permission = G(AppGatewayPermission, gateway=other_gateway, bk_app_code="public")
        resource_permissions = [
            orphaned_permission,
            test_permission,
            virtual_resource_permission,
            foreign_resource_permission,
        ]
        gateway_permissions = [virtual_gateway_permission, foreign_gateway_permission]

        with pytest.raises(RequestValidationError, match="权限不存在"):
            ResourcePermissionHandler.revoke_permissions_by_ids(
                gateway=fake_gateway,
                resource_dimension_ids=[permission.id for permission in resource_permissions],
                gateway_dimension_ids=[permission.id for permission in gateway_permissions],
                username="operator",
            )

        for permission in resource_permissions + gateway_permissions:
            permission.refresh_from_db()
        assert not AuditEventLog.objects.exists()

    @pytest.mark.parametrize("resource_ids,gateway_ids", [([], []), ([-1], []), ([], [-1]), ([-1], [-1])])
    def test_no_permissions_found(self, resource_ids, gateway_ids, fake_gateway):
        with pytest.raises(RequestValidationError, match="权限不存在"):
            ResourcePermissionHandler.revoke_permissions_by_ids(
                gateway=fake_gateway,
                resource_dimension_ids=resource_ids,
                gateway_dimension_ids=gateway_ids,
                username="operator",
            )
        assert not AuditEventLog.objects.exists()

    def test_rolls_back_deletions_and_audit_on_failure(self, fake_gateway, fake_resource, mocker):
        resource_permission = G(
            AppResourcePermission, gateway=fake_gateway, resource_id=fake_resource.id, bk_app_code="normal-app"
        )
        gateway_permission = G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="normal-app")
        record = Auditor.record_permission_op_success

        def fail_gateway_audit(**kwargs):
            if kwargs["comment"] == "授权维度：网关":
                raise RuntimeError("audit unavailable")
            record(**kwargs)

        mocker.patch.object(Auditor, "record_permission_op_success", side_effect=fail_gateway_audit)

        with pytest.raises(RuntimeError, match="audit unavailable"):
            ResourcePermissionHandler.revoke_permissions_by_ids(
                gateway=fake_gateway,
                resource_dimension_ids=[resource_permission.id],
                gateway_dimension_ids=[gateway_permission.id],
                username="operator",
            )

        resource_permission.refresh_from_db()
        gateway_permission.refresh_from_db()
        assert not AuditEventLog.objects.exists()


class TestResourcePermissionHandler:
    def test_grant_or_renewal_expire_soon(self, fake_gateway, fake_resource):
        data: list[_GrantCase] = [
            {
                "gateway": fake_gateway,
                "resource_id": fake_resource.id,
                "bk_app_code": "test",
            },
        ]
        for test in data:
            handler = ResourcePermissionHandler()
            handler.grant_or_renewal_expire_soon(test["gateway"], test["resource_id"], test["bk_app_code"], 1, 300)
            app_resource_permission = AppResourcePermission.objects.get_permission_or_none(
                gateway=test["gateway"],
                resource_id=test["resource_id"],
                bk_app_code=test["bk_app_code"],
            )
            assert app_resource_permission.expires > now_datetime()

    def test_sync_from_gateway_permission(self):
        bk_app_code = "test"
        gateway = G(Gateway)
        resource = G(Resource, gateway=gateway)

        # has no api-perm
        handler = ResourcePermissionHandler()
        handler.sync_from_gateway_permission(gateway, bk_app_code, [resource.id])
        assert AppResourcePermission.objects.filter(gateway=gateway, bk_app_code=bk_app_code).count() == 0

        # api-perm expired
        api_perm = G(
            AppGatewayPermission,
            gateway=gateway,
            bk_app_code=bk_app_code,
            expires=now_datetime() - datetime.timedelta(seconds=10),
        )
        ResourcePermissionHandler.sync_from_gateway_permission(gateway, bk_app_code, [resource.id])
        assert AppResourcePermission.objects.filter(gateway=gateway, bk_app_code=bk_app_code).count() == 1

        # api-perm unexpired
        api_perm.expires = now_datetime() + datetime.timedelta(seconds=10)
        api_perm.save()
        ResourcePermissionHandler.sync_from_gateway_permission(gateway, bk_app_code, [resource.id])
        assert AppResourcePermission.objects.filter(gateway=gateway, bk_app_code=bk_app_code).count() == 1

    @pytest.mark.parametrize("permission_model", [AppGatewayPermission, AppResourcePermission])
    @pytest.mark.parametrize("app_code", ["public", "personal"])
    def test_validate_user_managed_permissions_rejects_oauth2_builtin(
        self, permission_model, app_code, fake_gateway, fake_resource
    ):
        kwargs = {
            "gateway": fake_gateway,
            "bk_app_code": app_code,
            "expires": None,
            "grant_type": "oauth2_builtin",
        }
        if permission_model is AppResourcePermission:
            kwargs["resource_id"] = fake_resource.id
        permission = G(permission_model, n=1, **kwargs)

        with pytest.raises(RequestValidationError):
            ResourcePermissionHandler.validate_user_managed_permissions(
                permission_model.objects.filter(id=permission.id)
            )

    @pytest.mark.parametrize("app_code", ["public", "personal"])
    def test_renew_resource_permissions_by_ids_rejects_oauth2_builtin(self, app_code, fake_gateway, fake_resource):
        permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            resource_id=fake_resource.id,
            bk_app_code=app_code,
            expires=None,
            grant_type="oauth2_builtin",
        )

        with pytest.raises(RequestValidationError):
            ResourcePermissionHandler.renew_resource_permissions_by_ids(fake_gateway, [permission.id], 180)

    def test_revoke_gateway_permissions(self, fake_gateway, fake_resource):
        for bk_app_code in ["app1", "app2"]:
            G(AppGatewayPermission, gateway=fake_gateway, bk_app_code=bk_app_code)
        sync_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code="app1",
            resource_id=fake_resource.id,
            grant_type=GrantTypeEnum.SYNC.value,
        )
        another_resource = G(Resource, gateway=fake_gateway)
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code="app1",
            resource_id=another_resource.id,
            grant_type=GrantTypeEnum.APPLY.value,
        )

        gateway_permissions, resource_permissions = ResourcePermissionHandler.revoke_permissions(
            gateway=fake_gateway,
            bk_app_codes=["app1"],
            grant_dimension=GrantDimensionEnum.API.value,
        )

        assert [perm.bk_app_code for perm in gateway_permissions] == ["app1"]
        assert [perm.id for perm in resource_permissions] == [sync_permission.id]
        assert list(
            AppGatewayPermission.objects.filter(gateway=fake_gateway).values_list("bk_app_code", flat=True)
        ) == ["app2"]
        # 仅一并回收由按网关权限同步产生的资源权限，其它资源权限不受影响
        assert list(
            AppResourcePermission.objects.filter(gateway=fake_gateway, bk_app_code="app1").values_list(
                "resource_id", flat=True
            )
        ) == [another_resource.id]

    @pytest.mark.parametrize("stage_status", [StageStatusEnum.ACTIVE.value, StageStatusEnum.INACTIVE.value])
    def test_revoke_resource_permissions_matches_released_resources(self, fake_gateway, fake_resource, stage_status):
        released_version = G(ResourceVersion, gateway=fake_gateway, _data="[]")
        G(
            Release,
            gateway=fake_gateway,
            stage=G(Stage, gateway=fake_gateway, status=stage_status),
            resource_version=released_version,
        )
        unreleased_version = G(ResourceVersion, gateway=fake_gateway, _data="[]")
        for resource_version, resource_id, resource_name in [
            # 同名资源删除后重建，已发布版本中仍为旧的资源 ID
            (released_version, 10001, fake_resource.name),
            # 资源已从编辑区删除，但仍在已发布版本中
            (released_version, 10002, "deleted_resource"),
            # 未被任何环境发布的版本中的资源，不参与匹配
            (unreleased_version, 10003, "deleted_resource"),
        ]:
            G(
                ReleasedResource,
                gateway=fake_gateway,
                resource_version_id=resource_version.id,
                resource_id=resource_id,
                resource_name=resource_name,
                data={},
            )
        for resource_id in [fake_resource.id, 10001, 10002, 10003]:
            G(AppResourcePermission, gateway=fake_gateway, bk_app_code="app1", resource_id=resource_id)

        gateway_permissions, resource_permissions = ResourcePermissionHandler.revoke_permissions(
            gateway=fake_gateway,
            bk_app_codes=["app1"],
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
            resource_names=[fake_resource.name, "deleted_resource"],
        )

        assert gateway_permissions == []
        assert {perm.resource_id for perm in resource_permissions} == {fake_resource.id, 10001, 10002}
        assert list(
            AppResourcePermission.objects.filter(gateway=fake_gateway, bk_app_code="app1").values_list(
                "resource_id", flat=True
            )
        ) == [10003]


def test_build_permission_display_preserves_gateway_name(fake_gateway):
    item = build_resource_permission_display(
        resource_id=1,
        resource_name="get_user",
        gateway_id=fake_gateway.id,
        gateway_name=fake_gateway.name,
        description="desc",
        description_en="desc en",
        resource_perm_required=True,
        doc_link="",
        gateway_permission=None,
        resource_permission=None,
        gateway_permission_apply_status="",
        resource_permission_apply_status="",
    )

    assert item["gateway_name"] == fake_gateway.name
    assert item["name"] == "get_user"


def _released_resource(resource):
    return {
        "id": resource.id,
        "name": resource.name,
        "description": resource.description or "",
        "description_en": resource.description_en,
        "resource_perm_required": True,
    }


def _create_apply_status(*, gateway, resource, bk_app_code, grant_dimension, itsm_ticket_id, status):
    apply = G(
        AppPermissionApply,
        gateway=gateway,
        bk_app_code=bk_app_code,
        applied_by="tester",
        grant_dimension=grant_dimension,
        status=status,
        itsm_ticket_id=itsm_ticket_id,
        _resource_ids="",
    )
    return G(
        AppPermissionApplyStatus,
        apply=apply,
        bk_app_code=bk_app_code,
        gateway=gateway,
        resource=resource,
        grant_dimension=grant_dimension,
        status=status,
    )


def test_resource_permission_builder_prefers_gateway_apply_ticket(fake_gateway, fake_resource):
    _create_apply_status(
        gateway=fake_gateway,
        resource=None,
        bk_app_code="test-app",
        grant_dimension=GrantDimensionEnum.API.value,
        itsm_ticket_id="gw-ticket",
        status=ApplyStatusEnum.PENDING.value,
    )
    _create_apply_status(
        gateway=fake_gateway,
        resource=fake_resource,
        bk_app_code="test-app",
        grant_dimension=GrantDimensionEnum.RESOURCE.value,
        itsm_ticket_id="res-ticket",
        status=ApplyStatusEnum.REJECTED.value,
    )

    result = ResourcePermissionBuilder(fake_gateway, "test-app").build([_released_resource(fake_resource)])

    assert result[0]["permission_status"] == ApplyStatusEnum.PENDING.value
    assert result[0]["itsm_ticket_id"] == "gw-ticket"


def test_resource_permission_builder_uses_resource_apply_ticket(fake_gateway, fake_resource):
    _create_apply_status(
        gateway=fake_gateway,
        resource=fake_resource,
        bk_app_code="test-app",
        grant_dimension=GrantDimensionEnum.RESOURCE.value,
        itsm_ticket_id="res-ticket",
        status=ApplyStatusEnum.PENDING.value,
    )

    result = ResourcePermissionBuilder(fake_gateway, "test-app").build([_released_resource(fake_resource)])

    assert result[0]["itsm_ticket_id"] == "res-ticket"


def test_resource_permission_builder_omits_ticket_when_permission_is_permanent(fake_gateway, fake_resource):
    G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="test-app", expires=None)
    _create_apply_status(
        gateway=fake_gateway,
        resource=None,
        bk_app_code="test-app",
        grant_dimension=GrantDimensionEnum.API.value,
        itsm_ticket_id="gw-ticket",
        status=ApplyStatusEnum.PENDING.value,
    )

    result = ResourcePermissionBuilder(fake_gateway, "test-app").build([_released_resource(fake_resource)])

    assert result[0]["permission_status"] == "owned"
    assert result[0]["itsm_ticket_id"] == ""


def test_app_permission_builder_uses_released_resource_version_data(fake_gateway, fake_resource_version, fake_release):
    G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="test", expires=None)

    result = AppPermissionBuilder("test").build()

    expected_resource_ids = {item["id"] for item in fake_resource_version.data if item["is_public"]}
    assert {item["id"] for item in result} == expected_resource_ids


class TestConvertAppliedByToDisplayName:
    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", False)
    def test_multi_tenant_mode_disabled(self):
        """When multi-tenant mode is disabled, should return applied_by unchanged"""
        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "admin"

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    def test_same_tenant_mode_and_id(self, mock_get_app_tenant_info):
        """When app and gateway have same tenant mode and id, should return applied_by unchanged"""
        mock_get_app_tenant_info.return_value = ("global", "tenant-1")

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "admin"
        mock_get_app_tenant_info.assert_called_once_with("test-app")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    @patch("apigateway.biz.permission.permission.query_display_names_cached")
    def test_force_convert_same_tenant(self, mock_query_display_names, mock_get_app_tenant_info):
        """When force_convert is True, should convert display name even in same tenant"""
        mock_get_app_tenant_info.return_value = ("global", "tenant-1")
        mock_query_display_names.return_value = [{"display_name": "Admin User"}]

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="",
            gateway_tenant_id="",
            force_convert=True,
        )
        assert result == "Admin User"
        mock_get_app_tenant_info.assert_called_once_with("test-app")
        mock_query_display_names.assert_called_once_with(TENANT_ID_OPERATION, "admin")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    @patch("apigateway.biz.permission.permission.query_display_names_cached")
    def test_different_tenant_with_display_name_found(self, mock_query_display_names, mock_get_app_tenant_info):
        """When tenants are different and display name is found, should return the display name"""
        mock_get_app_tenant_info.return_value = ("private", "tenant-2")
        mock_query_display_names.return_value = [{"display_name": "Admin User"}]

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "Admin User"
        mock_get_app_tenant_info.assert_called_once_with("test-app")
        mock_query_display_names.assert_called_once_with("tenant-2", "admin")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    @patch("apigateway.biz.permission.permission.query_display_names_cached")
    def test_different_tenant_with_display_name_without_key(self, mock_query_display_names, mock_get_app_tenant_info):
        """When display name dict doesn't have display_name key, should return applied_by"""
        mock_get_app_tenant_info.return_value = ("private", "tenant-2")
        mock_query_display_names.return_value = [{"username": "admin"}]

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "admin"
        mock_get_app_tenant_info.assert_called_once_with("test-app")
        mock_query_display_names.assert_called_once_with("tenant-2", "admin")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    @patch("apigateway.biz.permission.permission.query_display_names_cached")
    def test_different_tenant_with_empty_display_names(self, mock_query_display_names, mock_get_app_tenant_info):
        """When display names list is empty, should return applied_by"""
        mock_get_app_tenant_info.return_value = ("private", "tenant-2")
        mock_query_display_names.return_value = []

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "admin"
        mock_get_app_tenant_info.assert_called_once_with("test-app")
        mock_query_display_names.assert_called_once_with("tenant-2", "admin")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    @patch("apigateway.biz.permission.permission.query_display_names_cached")
    def test_app_tenant_is_global(self, mock_query_display_names, mock_get_app_tenant_info):
        """When app tenant mode is GLOBAL, should use TENANT_ID_OPERATION"""
        mock_get_app_tenant_info.return_value = (TenantModeEnum.GLOBAL.value, "original-tenant-id")
        mock_query_display_names.return_value = [{"display_name": "Global Admin"}]

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="private",
            gateway_tenant_id="tenant-1",
        )
        assert result == "Global Admin"
        mock_get_app_tenant_info.assert_called_once_with("test-app")
        mock_query_display_names.assert_called_once_with(TENANT_ID_OPERATION, "admin")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    def test_exception_during_tenant_info_retrieval(self, mock_get_app_tenant_info):
        """When an exception occurs during tenant info retrieval, should return applied_by"""
        mock_get_app_tenant_info.side_effect = Exception("Connection error")

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "admin"
        mock_get_app_tenant_info.assert_called_once_with("test-app")

    @patch("apigateway.biz.permission.permission.settings.ENABLE_MULTI_TENANT_MODE", True)
    @patch("apigateway.biz.permission.permission.get_app_tenant_info_cached")
    @patch("apigateway.biz.permission.permission.query_display_names_cached")
    def test_exception_during_display_name_query(self, mock_query_display_names, mock_get_app_tenant_info):
        """When an exception occurs during display name query, should return applied_by"""
        mock_get_app_tenant_info.return_value = ("private", "tenant-2")
        mock_query_display_names.side_effect = Exception("Query error")

        result = ResourcePermissionHandler.convert_applied_by_to_display_name(
            bk_app_code="test-app",
            applied_by="admin",
            gateway_tenant_mode="global",
            gateway_tenant_id="tenant-1",
        )
        assert result == "admin"
        mock_get_app_tenant_info.assert_called_once_with("test-app")
        mock_query_display_names.assert_called_once_with("tenant-2", "admin")
