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
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from pydantic import TypeAdapter

from apigateway.apps.data_plane.models import DataPlane, GatewayDataPlaneBinding
from apigateway.apps.rbac.models import GatewayMember
from apigateway.biz.gateway import GatewayData, GatewayHandler, GatewaySaver
from apigateway.common.constants import CallSourceTypeEnum
from apigateway.common.exceptions import RequestValidationError
from apigateway.core.constants import GatewayKindEnum, GatewayStatusEnum, GatewayTypeEnum
from apigateway.core.models import Gateway, GatewayRelatedApp
from apigateway.service.contexts import GatewayAuthContext
from apigateway.tests.utils.testing import require_value


class TestGatewayData:
    @pytest.mark.parametrize(
        "data, expected",
        [
            (
                {
                    "name": "foo",
                    "status": 1,
                },
                {
                    "name": "foo",
                    "description": "",
                    "description_en": None,
                    "maintainers": [],
                    "status": 1,
                    "is_public": False,
                    "gateway_type": None,
                    "user_config": None,
                    "allow_auth_from_params": None,
                    "allow_delete_sensitive_params": None,
                    "oauth2_app_enabled": None,
                    "tenant_id": None,
                    "tenant_mode": None,
                    "kind": GatewayKindEnum.NORMAL.value,
                },
            ),
            (
                {
                    "name": "foo",
                    "description": "desc",
                    "description_en": "desc en",
                    "maintainers": ["admin"],
                    "status": 0,
                    "is_public": True,
                    "gateway_type": 1,
                    "user_config": {"foo": "bar"},
                    "not_exist_key": "",
                    "allow_auth_from_params": False,
                    "allow_delete_sensitive_params": True,
                    "oauth2_app_enabled": None,
                    "tenant_mode": "single",
                    "tenant_id": "default",
                },
                {
                    "name": "foo",
                    "description": "desc",
                    "description_en": "desc en",
                    "maintainers": ["admin"],
                    "status": 0,
                    "is_public": True,
                    "gateway_type": GatewayTypeEnum.OFFICIAL_API,
                    "user_config": {"foo": "bar"},
                    "allow_auth_from_params": False,
                    "allow_delete_sensitive_params": True,
                    "oauth2_app_enabled": None,
                    "tenant_mode": "single",
                    "tenant_id": "default",
                    "kind": GatewayKindEnum.NORMAL.value,
                },
            ),
        ],
    )
    def test(self, data, expected):
        gateway_data = TypeAdapter(GatewayData).validate_python(data)
        assert gateway_data.model_dump() == {"display_name": None, "display_name_en": None, **expected}


class TestGatewaySaver:
    def test_sync_omitting_app_channel_preserves_a_later_update(self, fake_gateway):
        saver = GatewaySaver(
            fake_gateway.pk,
            GatewayData(name=fake_gateway.name, status=fake_gateway.status, description="synced"),
        )
        Gateway.objects.filter(pk=fake_gateway.pk).update(oauth2_app_enabled=False)

        saver.save()

        fake_gateway.refresh_from_db()
        assert fake_gateway.description == "synced"
        assert fake_gateway.oauth2_app_enabled is False

    def test_save(self, unique_gateway_name, default_data_plane):
        # create
        saver = GatewaySaver(
            None, GatewayData(name=unique_gateway_name, status=0, tenant_mode="single", tenant_id="default")
        )
        gateway = saver.save()

        assert gateway.id == Gateway.objects.get(name=unique_gateway_name).id
        assert gateway.status == 0
        assert gateway.is_official is False

        # update
        saver = GatewaySaver(
            gateway.id, GatewayData(name=unique_gateway_name, status=1, tenant_mode="single", tenant_id="default")
        )
        gateway = saver.save()

        assert gateway.id == Gateway.objects.get(name=unique_gateway_name).id
        assert gateway.status == 0
        assert gateway.is_official is False

    def test_save_oauth2_app_enabled(self, unique_gateway_name, default_data_plane):
        gateway = GatewaySaver(
            None, GatewayData(name=unique_gateway_name, status=1, tenant_mode="single", tenant_id="default")
        ).save()
        assert gateway.oauth2_app_enabled is True

        gateway = GatewaySaver(
            gateway.id,
            GatewayData(
                name=unique_gateway_name, status=1, oauth2_app_enabled=False, tenant_mode="single", tenant_id="default"
            ),
        ).save()
        assert Gateway.objects.get(id=gateway.id).oauth2_app_enabled is False

        # 未传时保留当前值
        gateway = GatewaySaver(
            gateway.id, GatewayData(name=unique_gateway_name, status=1, tenant_mode="single", tenant_id="default")
        ).save()
        assert Gateway.objects.get(id=gateway.id).oauth2_app_enabled is False

        other_name = f"{unique_gateway_name}-other"
        gateway = GatewaySaver(
            None,
            GatewayData(
                name=other_name, status=1, oauth2_app_enabled=False, tenant_mode="single", tenant_id="default"
            ),
        ).save()
        assert gateway.oauth2_app_enabled is False

    def test_create(self, settings, unique_gateway_name, default_data_plane):
        settings.DEFAULT_USER_AUTH_TYPE = "default"
        settings.SPECIAL_GATEWAY_AUTH_CONFIGS = {unique_gateway_name: {"unfiltered_sensitive_keys": ["bar"]}}

        saver = GatewaySaver(
            None,
            GatewayData(
                name=unique_gateway_name,
                description="desc",
                description_en="desc en",
                maintainers=["admin"],
                status=1,
                is_public=True,
                tenant_mode="single",
                tenant_id="default",
                gateway_type=GatewayTypeEnum.OFFICIAL_API.value,
                user_config={"from_bk_token": False},
                allow_auth_from_params=True,
                allow_delete_sensitive_params=False,
            ),
            bk_app_code="app1",
        )
        saver._create_gateway()
        assert require_value(saver._gateway).id

        gateway = Gateway.objects.get(name=unique_gateway_name)
        assert gateway.id == require_value(saver._gateway).id
        assert gateway.description == "desc"
        assert gateway.description_en == "desc en"
        assert GatewayMember.objects.list_gateway_administrators(gateway.id) == ["admin"]
        assert gateway.status == 1
        assert gateway.is_public is True
        assert gateway.is_official is True
        assert gateway.tenant_mode == "single"
        assert gateway.tenant_id == "default"

        auth_config = GatewayHandler.get_gateway_auth_config(gateway.id)
        assert auth_config["user_auth_type"] == "default"
        assert auth_config["api_type"] == 1
        assert auth_config["user_conf"]["from_bk_token"] is False
        assert auth_config["unfiltered_sensitive_keys"] == ["bar"]
        assert auth_config["allow_auth_from_params"] is True
        assert auth_config["allow_delete_sensitive_params"] is False

        assert GatewayRelatedApp.objects.filter(gateway=gateway).count() == 1

    def test_update(self, settings, fake_gateway):
        settings.DEFAULT_USER_AUTH_TYPE = "default"
        settings.SPECIAL_GATEWAY_AUTH_CONFIGS = {fake_gateway.name: {"unfiltered_sensitive_keys": ["bar"]}}
        GatewayAuthContext().save(fake_gateway.id, {"user_auth_type": "default"})

        saver = GatewaySaver(
            fake_gateway.id,
            GatewayData(
                name="",
                description="desc",
                description_en="desc en",
                maintainers=["admin", "admin2"],
                status=0,
                is_public=True,
                gateway_type=GatewayTypeEnum.OFFICIAL_API.value,
                user_config={"from_bk_token": False},
                allow_auth_from_params=False,
            ),
            bk_app_code="app1",
        )
        saved_gateway = saver.save()

        gateway = Gateway.objects.get(name=fake_gateway.name)
        assert gateway.id == saved_gateway.id
        assert gateway.description == "desc"
        assert gateway.description_en == "desc en"
        assert GatewayMember.objects.list_gateway_administrators(gateway.id) == ["admin", "admin2"]
        assert gateway.status == 1
        assert gateway.is_public is True
        assert gateway.is_official is True

        auth_config = GatewayHandler.get_gateway_auth_config(gateway.id)
        assert auth_config["api_type"] == 1
        assert auth_config["user_conf"]["from_bk_token"] is False
        assert auth_config["unfiltered_sensitive_keys"] == ["bar"]
        assert auth_config["allow_auth_from_params"] is False
        assert "allow_delete_sensitive_params" not in auth_config

        assert GatewayRelatedApp.objects.filter(gateway=gateway).count() == 0

    def test_update_without_gateway_type_preserves_is_official(self, fake_gateway):
        fake_gateway.is_official = True
        fake_gateway.save()

        saver = GatewaySaver(
            fake_gateway.id,
            GatewayData(
                name=fake_gateway.name,
                description="desc",
                maintainers=["admin"],
                status=0,
                is_public=True,
            ),
        )
        gateway = saver.save()

        assert gateway.is_official is True
        assert Gateway.objects.get(id=fake_gateway.id).is_official is True

    def test_update_skips_member_sync_when_maintainers_not_provided(self, fake_gateway, mocker):
        mocked_add_gateway_administrators = mocker.patch("apigateway.biz.gateway.gateway.add_gateway_administrators")

        saver = GatewaySaver(
            fake_gateway.id,
            GatewayData(
                name=fake_gateway.name,
                description="desc",
                status=0,
                is_public=True,
                tenant_mode="single",
                tenant_id="default",
            ),
        )
        saver.save()

        mocked_add_gateway_administrators.assert_not_called()

    def test_get_gateway_unfiltered_sensitive_keys(self, settings):
        settings.SPECIAL_GATEWAY_AUTH_CONFIGS = {"foo": {"unfiltered_sensitive_keys": ["bar"]}}

        saver = GatewaySaver(None, GatewayData(name="foo", status=0))

        assert saver._get_gateway_unfiltered_sensitive_keys("foo") == ["bar"]
        assert saver._get_gateway_unfiltered_sensitive_keys("bar") is None

    def test_sync_gateway_uses_gateway_saver(self, fake_gateway, mocker):
        mocked_saver = mocker.patch("apigateway.biz.gateway.gateway.GatewaySaver")
        mocked_saver.return_value.save.return_value = fake_gateway

        result = GatewayHandler.sync_gateway(
            fake_gateway,
            {
                "name": fake_gateway.name,
                "status": GatewayStatusEnum.ACTIVE.value,
                "is_public": True,
            },
            "app",
            "admin",
            CallSourceTypeEnum.OpenAPI,
            [1],
        )

        assert result == fake_gateway
        mocked_saver.assert_called_once()
        assert mocked_saver.call_args.kwargs["id"] == fake_gateway.id
        assert mocked_saver.call_args.kwargs["bk_app_code"] == "app"
        assert mocked_saver.call_args.kwargs["source"] == CallSourceTypeEnum.OpenAPI
        assert mocked_saver.call_args.kwargs["data_plane_ids"] == [1]

    @pytest.mark.parametrize("name", ["bkaidev", "bkaidev-demo"])
    def test_create_ai_gateway_allows_implicit_bkaidev_name(self, name, default_data_plane):
        saver = GatewaySaver(
            None,
            GatewayData(
                name=name,
                status=0,
                kind=GatewayKindEnum.AI.value,
                tenant_mode="single",
                tenant_id="default",
            ),
        )

        gateway = saver.save()

        assert gateway.name == name
        assert gateway.kind == GatewayKindEnum.AI.value

    def test_update_legacy_ai_gateway_skips_create_name_validation(self, fake_gateway):
        fake_gateway.name = "legacy-ai-gateway"
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()

        gateway = GatewaySaver(
            fake_gateway.id,
            GatewayData(name=fake_gateway.name, status=0, kind=GatewayKindEnum.AI.value),
        ).save()

        assert gateway.name == "legacy-ai-gateway"

    def test_save_with_data_plane_ids_creates_bindings(self, unique_gateway_name):
        """Test save with data_plane_ids creates gateway-dataplane bindings on new gateway"""
        # Create data planes
        data_plane1 = G(DataPlane, name="plane-1")
        data_plane2 = G(DataPlane, name="plane-2")

        # Create gateway with data_plane_ids
        saver = GatewaySaver(
            None,
            GatewayData(name=unique_gateway_name, status=0, tenant_mode="single", tenant_id="default"),
            data_plane_ids=[data_plane1.id, data_plane2.id],
        )
        gateway = saver.save()

        # Verify bindings were created
        bindings = GatewayDataPlaneBinding.objects.filter(gateway=gateway)
        assert bindings.count() == 2

        bound_plane_ids = {b.data_plane_id for b in bindings}
        assert data_plane1.id in bound_plane_ids
        assert data_plane2.id in bound_plane_ids

    def test_save_ai_gateway_rejects_older_data_plane_before_persisting(self, unique_gateway_name):
        data_plane = G(DataPlane, name="apisix-3-13", apisix_version="3.13")
        saver = GatewaySaver(
            None,
            GatewayData(
                name=f"bkai-{unique_gateway_name}",
                status=0,
                tenant_mode="single",
                tenant_id="default",
                kind=GatewayKindEnum.AI.value,
            ),
            data_plane_ids=[data_plane.id],
        )

        with pytest.raises(RequestValidationError, match="APISIX 3.16 or later"):
            saver.save()

        assert not Gateway.objects.filter(name=f"bkai-{unique_gateway_name}").exists()

    def test_save_without_data_plane_ids_binds_to_default(self, unique_gateway_name, default_data_plane):
        """Test save without data_plane_ids binds to default data plane on new gateway"""
        # Create gateway without data_plane_ids
        saver = GatewaySaver(
            None,
            GatewayData(name=unique_gateway_name, status=0, tenant_mode="single", tenant_id="default"),
        )
        gateway = saver.save()

        # Verify binding to default was created
        assert GatewayDataPlaneBinding.objects.filter(gateway=gateway, data_plane=default_data_plane).exists()

    def test_save_with_empty_data_plane_ids_binds_to_default(self, unique_gateway_name, default_data_plane):
        """Test save with empty data_plane_ids list binds to default data plane"""

        # Create gateway with empty data_plane_ids
        saver = GatewaySaver(
            None,
            GatewayData(name=unique_gateway_name, status=0, tenant_mode="single", tenant_id="default"),
            data_plane_ids=[],
        )
        gateway = saver.save()

        # Verify binding to default was created (fallback behavior)
        assert GatewayDataPlaneBinding.objects.filter(gateway=gateway, data_plane=default_data_plane).exists()

    def test_save_with_invalid_data_plane_id_raises_error(self, unique_gateway_name):
        """Test save with invalid data_plane_id raises error"""
        invalid_id = 99999

        saver = GatewaySaver(
            None,
            GatewayData(name=unique_gateway_name, status=0, tenant_mode="single", tenant_id="default"),
            data_plane_ids=[invalid_id],
        )
        with pytest.raises(ValueError, match="invalid data_plane_ids"):
            saver.save()

    def test_save_with_partial_invalid_data_plane_ids_raises_error(self, unique_gateway_name):
        """Test save with mix of valid and invalid data_plane_ids raises error"""
        data_plane = G(DataPlane, name="plane-1")
        invalid_id = 99999

        saver = GatewaySaver(
            None,
            GatewayData(name=unique_gateway_name, status=0, tenant_mode="single", tenant_id="default"),
            data_plane_ids=[data_plane.id, invalid_id],
        )
        with pytest.raises(ValueError, match="invalid data_plane_ids"):
            saver.save()

    def test_update_gateway_preserves_data_plane_bindings(self, fake_gateway):
        """Test updating gateway does not modify existing data plane bindings"""
        # Create initial binding
        data_plane = G(DataPlane, name="plane-1")
        G(GatewayDataPlaneBinding, gateway=fake_gateway, data_plane=data_plane)

        # Update gateway (without specifying data_plane_ids)
        saver = GatewaySaver(
            fake_gateway.id,
            GatewayData(
                name=fake_gateway.name, description="updated", status=0, tenant_mode="single", tenant_id="default"
            ),
        )
        gateway = saver.save()

        # Verify binding still exists and wasn't modified
        assert GatewayDataPlaneBinding.objects.filter(gateway=gateway, data_plane=data_plane).exists()
        assert GatewayDataPlaneBinding.objects.filter(gateway=gateway).count() == 1


@pytest.mark.parametrize("value", [None, "", "  "])
def test_saver_explicit_default_clear_and_english_clear(fake_gateway, value):
    fake_gateway.display_name = "Before"
    fake_gateway.display_name_en = "Before English"
    fake_gateway.save(update_fields=["display_name", "display_name_en"])
    saver = GatewaySaver(
        fake_gateway.pk, GatewayData(name=fake_gateway.name, status=1, display_name=value, display_name_en=value)
    )
    gateway = saver.save()
    gateway.refresh_from_db()
    assert gateway.display_name == fake_gateway.name
    assert gateway.display_name_en is None


def test_saver_default_omission_preserves_display_name(fake_gateway):
    fake_gateway.display_name = "Initial"
    fake_gateway.save(update_fields=["display_name"])
    saver = GatewaySaver(fake_gateway.pk, GatewayData(name=fake_gateway.name, status=1))
    gateway = saver.save()
    gateway.refresh_from_db()
    assert gateway.display_name == "Initial"


def test_saver_same_field_conflict_rolls_back_metadata_and_members(fake_gateway, mocker):
    fake_gateway.display_name = "Shared"
    fake_gateway.display_name_en = "Before English"
    fake_gateway.save(update_fields=["display_name", "display_name_en"])
    G(Gateway, display_name="Taken")
    members = mocker.patch("apigateway.biz.gateway.gateway.add_gateway_administrators")
    auth = mocker.patch("apigateway.biz.gateway.gateway.GatewayHandler.save_auth_config")
    saver = GatewaySaver(
        fake_gateway.pk,
        GatewayData(
            name=fake_gateway.name, display_name="Taken", status=1, description="changed", maintainers=["new"]
        ),
    )
    with pytest.raises(IntegrityError):
        saver.save()
    fake_gateway.refresh_from_db()
    assert fake_gateway.display_name_en == "Before English"
    assert fake_gateway.description != "changed"
    members.assert_not_called()
    auth.assert_not_called()


@pytest.mark.parametrize("field", ["display_name", "display_name_en"])
@pytest.mark.parametrize("length", [64, 65])
def test_saver_trims_before_length_validation(field, length, fake_gateway):
    data = GatewayData(name=fake_gateway.name, status=1, **{field: " " + "A" * length + " "})
    saver = GatewaySaver(fake_gateway.pk, data)
    if length == 65:
        with pytest.raises(DjangoValidationError):
            saver.save()
        return
    saver.save()
    fake_gateway.refresh_from_db()
    assert getattr(fake_gateway, field) == "A" * 64
    assert field in data.model_fields_set
    omitted = GatewayData(name=fake_gateway.name, status=1)
    assert field not in omitted.model_fields_set
