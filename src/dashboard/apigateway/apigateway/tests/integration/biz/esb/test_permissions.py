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
import math

import pytest
from ddf import G

from apigateway.apps.esb.bkcore.models import (
    AppComponentPermission,
    AppPermissionApplyRecord,
    ComponentResourceBinding,
)
from apigateway.apps.permission.constants import ApplyStatusEnum, GrantDimensionEnum
from apigateway.apps.permission.models import AppPermissionRecord as GatewayAppPermissionRecord
from apigateway.apps.permission.models import AppResourcePermission
from apigateway.biz.esb.permissions import (
    ComponentPermissionByEsbManager,
    ComponentPermissionByGatewayManager,
)
from apigateway.tests.utils.testing import require_value
from apigateway.utils.time import to_datetime_from_now

pytestmark = pytest.mark.django_db(databases=["default", "bkcore"])


class TestComponentPermissionByEsbManager:
    def test_create_apply_record(self, unique_id, fake_system, fake_channel):
        manager = ComponentPermissionByEsbManager()
        record = manager.create_apply_record(
            bk_app_code=unique_id,
            system=fake_system,
            component_ids=[fake_channel.id],
            reason="",
            expire_days=180,
            username="admin",
        )

        assert AppPermissionApplyRecord.objects.filter(id=record.id).exists()

    def test_renew_permission(self, unique_id, fake_channel):
        perm = G(
            AppComponentPermission,
            bk_app_code=unique_id,
            component_id=fake_channel.id,
            expires=to_datetime_from_now(days=10),
        )

        manager = ComponentPermissionByEsbManager()
        manager.renew_permission(unique_id, [fake_channel.id], 180)

        perm.refresh_from_db()

        assert to_datetime_from_now(days=170) < perm.expires < to_datetime_from_now(days=190)

    def test_list_permissions(self, mocker, fake_system, fake_channel):
        mocker.patch(
            "apigateway.biz.esb.permissions.get_component_doc_link",
            return_value="",
        )
        mocker.patch(
            "apigateway.biz.esb.permissions.ComponentPermission.expires_in",
            new_callable=mocker.PropertyMock(return_value=-math.inf),
        )
        mocker.patch(
            "apigateway.biz.esb.permissions.ComponentPermission.permission_status",
            new_callable=mocker.PropertyMock(return_value="need_apply"),
        )

        components = [
            {
                "id": fake_channel.id,
                "board": fake_channel.board or "",
                "name": fake_channel.name,
                "description": fake_channel.description,
                "description_en": fake_channel.description_en,
                "system_name": fake_system.name,
                "system_id": fake_system.id,
                "permission_level": fake_channel.permission_level,
            }
        ]

        manager = ComponentPermissionByEsbManager()
        result = manager.list_permissions("test", fake_system.id, components)
        assert result == [
            {
                "id": fake_channel.id,
                "board": fake_channel.board or "",
                "name": fake_channel.name,
                "description": fake_channel.description,
                "description_en": fake_channel.description_en,
                "system_name": fake_system.name,
                "system_id": fake_system.id,
                "permission_level": fake_channel.permission_level,
                "permission_status": "need_apply",
                "expires_in": -math.inf,
                "doc_link": "",
            }
        ]

    def test_list_applied_permissions(self, mocker, unique_id, fake_system, fake_channel):
        mocker.patch(
            "apigateway.biz.esb.permissions.get_component_doc_link",
            return_value="",
        )
        mocker.patch(
            "apigateway.biz.esb.permissions.ComponentPermission.expires_in",
            new_callable=mocker.PropertyMock(return_value=-math.inf),
        )
        mocker.patch(
            "apigateway.biz.esb.permissions.ComponentPermission.permission_status",
            new_callable=mocker.PropertyMock(return_value="need_apply"),
        )

        G(
            AppComponentPermission,
            bk_app_code=unique_id,
            component_id=fake_channel.id,
        )

        manager = ComponentPermissionByEsbManager()
        result = manager.list_applied_permissions(unique_id, None)
        assert result == [
            {
                "id": fake_channel.id,
                "board": fake_channel.board or "",
                "name": fake_channel.name,
                "description": fake_channel.description,
                "description_en": fake_channel.description_en,
                "system_name": fake_system.name,
                "system_id": fake_system.id,
                "permission_level": fake_channel.permission_level,
                "permission_status": "need_apply",
                "expires_in": -math.inf,
                "doc_link": "",
            }
        ]


class TestComponentPermissionByGatewayManager:
    def test_create_apply_record(self, mocker, unique_id, fake_system, fake_channel, fake_gateway, fake_resource):
        if ComponentResourceBinding is None:
            pytest.skip("Component-resource bindings are unavailable in this edition")

        mocker.patch(
            "apigateway.biz.esb.permissions.get_esb_gateway",
            return_value=fake_gateway,
        )
        G(
            ComponentResourceBinding,
            component_id=fake_channel.id,
            resource_id=fake_resource.id,
        )
        manager = ComponentPermissionByGatewayManager()
        record = manager.create_apply_record(
            bk_app_code=unique_id,
            system=fake_system,
            component_ids=[fake_channel.id],
            reason="",
            expire_days=180,
            username="admin",
        )

        assert AppPermissionApplyRecord.objects.filter(id=record.id).exists()
        assert GatewayAppPermissionRecord.objects.filter(id=record.gateway_apply_record_id).exists()

    def test_renew_permission(self, mocker, unique_id, fake_channel, fake_gateway, fake_resource):
        if ComponentResourceBinding is None:
            pytest.skip("Component-resource bindings are unavailable in this edition")

        mocker.patch(
            "apigateway.biz.esb.permissions.get_esb_gateway",
            return_value=fake_gateway,
        )
        G(
            ComponentResourceBinding,
            component_id=fake_channel.id,
            resource_id=fake_resource.id,
        )
        perm1 = G(
            AppComponentPermission,
            bk_app_code=unique_id,
            component_id=fake_channel.id,
            expires=to_datetime_from_now(days=10),
        )
        perm2 = G(
            AppResourcePermission,
            bk_app_code=unique_id,
            gateway=fake_gateway,
            resource_id=fake_resource.id,
            expires=to_datetime_from_now(days=10),
            grant_type="renew",
        )

        manager = ComponentPermissionByGatewayManager()
        manager.renew_permission(unique_id, [fake_channel.id], 180)

        perm1.refresh_from_db()
        perm2.refresh_from_db()

        assert to_datetime_from_now(days=170) < perm1.expires < to_datetime_from_now(days=190)
        assert to_datetime_from_now(days=170) < require_value(perm2.expires) < to_datetime_from_now(days=190)

    def test_list_permissions(self, mocker, unique_id, fake_system, fake_channel, fake_gateway, fake_resource):
        if ComponentResourceBinding is None:
            pytest.skip("Component-resource bindings are unavailable in this edition")

        mocker.patch(
            "apigateway.biz.esb.permissions.get_esb_gateway",
            return_value=fake_gateway,
        )
        mocker.patch(
            "apigateway.biz.esb.permissions.get_component_doc_link",
            return_value="",
        )
        fake_channel.permission_level = "normal"
        fake_channel.save(update_fields=["permission_level"])
        G(
            ComponentResourceBinding,
            component_id=fake_channel.id,
            resource_id=fake_resource.id,
        )
        G(
            AppResourcePermission,
            bk_app_code=unique_id,
            gateway=fake_gateway,
            resource_id=fake_resource.id,
            expires=to_datetime_from_now(days=10),
        )

        components = [
            {
                "id": fake_channel.id,
                "board": fake_channel.board or "",
                "name": fake_channel.name,
                "description": fake_channel.description,
                "description_en": fake_channel.description_en,
                "system_name": fake_system.name,
                "system_id": fake_system.id,
                "permission_level": fake_channel.permission_level,
            }
        ]

        manager = ComponentPermissionByGatewayManager()
        result = manager.list_permissions(unique_id, fake_system.id, components)
        assert 9 * 86400 < result[0]["expires_in"] <= 10 * 86400
        assert result == [
            {
                "id": fake_channel.id,
                "board": fake_channel.board or "",
                "name": fake_channel.name,
                "description": fake_channel.description,
                "description_en": fake_channel.description_en,
                "system_name": fake_system.name,
                "system_id": fake_system.id,
                "permission_level": fake_channel.permission_level,
                "permission_status": "owned",
                "expires_in": result[0]["expires_in"],
                "doc_link": "",
            }
        ]

    def test_list_applied_permissions(self, mocker, unique_id, fake_system, fake_channel, fake_gateway, fake_resource):
        if ComponentResourceBinding is None:
            pytest.skip("Component-resource bindings are unavailable in this edition")

        mocker.patch(
            "apigateway.biz.esb.permissions.get_esb_gateway",
            return_value=fake_gateway,
        )
        mocker.patch(
            "apigateway.biz.esb.permissions.get_component_doc_link",
            return_value="",
        )
        mocker.patch(
            "apigateway.biz.esb.permissions.ComponentPermission.expires_in",
            new_callable=mocker.PropertyMock(return_value=-math.inf),
        )
        mocker.patch(
            "apigateway.biz.esb.permissions.ComponentPermission.permission_status",
            new_callable=mocker.PropertyMock(return_value="need_apply"),
        )

        G(
            ComponentResourceBinding,
            component_id=fake_channel.id,
            resource_id=fake_resource.id,
        )

        G(
            AppResourcePermission,
            bk_app_code=unique_id,
            gateway=fake_gateway,
            resource_id=fake_resource.id,
        )

        manager = ComponentPermissionByGatewayManager()
        result = manager.list_applied_permissions(unique_id, None)
        assert result == [
            {
                "id": fake_channel.id,
                "board": fake_channel.board or "",
                "name": fake_channel.name,
                "description": fake_channel.description,
                "description_en": fake_channel.description_en,
                "system_name": fake_system.name,
                "system_id": fake_system.id,
                "permission_level": fake_channel.permission_level,
                "permission_status": "need_apply",
                "expires_in": -math.inf,
                "doc_link": "",
            }
        ]

    def test_patch_permission_apply_records(self, mocker, unique_id, fake_channel, fake_gateway, fake_resource):
        if ComponentResourceBinding is None:
            pytest.skip("Component-resource bindings are unavailable in this edition")

        mocker.patch(
            "apigateway.biz.esb.permissions.get_esb_gateway",
            return_value=fake_gateway,
        )
        G(
            ComponentResourceBinding,
            component_id=fake_channel.id,
            resource_id=fake_resource.id,
        )

        gateway_record = G(
            GatewayAppPermissionRecord,
            bk_app_code=unique_id,
            gateway=fake_gateway,
            _resource_ids=f"{fake_resource.id}",
            _handled_resource_ids=json.dumps({"approved": [fake_resource.id], "rejected": []}),
            grant_dimension=GrantDimensionEnum.RESOURCE.value,
            status=ApplyStatusEnum.APPROVED.value,
        )
        esb_record = G(
            AppPermissionApplyRecord,
            bk_app_code=unique_id,
            _component_ids=f"{fake_channel.id}",
            handled_component_ids={},
            status=ApplyStatusEnum.PENDING.value,
            gateway_apply_record_id=gateway_record.id,
        )

        manager = ComponentPermissionByGatewayManager()
        manager.patch_permission_apply_records([esb_record])

        assert esb_record.status == gateway_record.status
        assert esb_record.handled_by == gateway_record.handled_by
        assert esb_record.handled_time == gateway_record.handled_time
        assert esb_record.handled_component_ids == {"approved": [fake_channel.id], "rejected": []}

    def test_get_component_id_to_resource_id(self, fake_channel, faker):
        if not ComponentResourceBinding:
            pytest.skip("Component-resource bindings are unavailable in this edition")

        resource_id = faker.pyint()

        G(ComponentResourceBinding, component_id=fake_channel.id, resource_id=resource_id)

        manager = ComponentPermissionByGatewayManager()
        result = manager._get_component_id_to_resource_id([fake_channel.id])
        assert result == {fake_channel.id: resource_id}
