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
from django.db.models import BooleanField
from django_dynamic_fixture import G

from apigateway.core import models
from apigateway.core.constants import (
    BackendKindEnum,
    GatewayKindEnum,
    GatewayStatusEnum,
    PublishEventNameTypeEnum,
    PublishEventStatusEnum,
    ReleaseHistoryStatusEnum,
    ResourceKindEnum,
)

pytestmark = pytest.mark.django_db


class TestGateway:
    @pytest.mark.parametrize(
        "status, is_public, expected",
        [
            (GatewayStatusEnum.ACTIVE.value, True, True),
            (GatewayStatusEnum.INACTIVE.value, True, False),
            (GatewayStatusEnum.ACTIVE.value, False, False),
            (GatewayStatusEnum.INACTIVE.value, False, False),
        ],
    )
    def test_is_active_and_public(self, status, is_public, expected):
        gateway = G(models.Gateway, status=status, is_public=is_public)
        assert gateway.is_active_and_public == expected

    def test_is_programmable(self):
        gateway = G(models.Gateway, kind=models.GatewayKindEnum.PROGRAMMABLE.value)
        assert gateway.is_programmable

        gateway = G(models.Gateway)
        assert not gateway.is_programmable

    def test_is_ai_gateway(self):
        ai_gateway = G(models.Gateway, kind=GatewayKindEnum.AI.value)
        standard_gateway = G(models.Gateway, kind=GatewayKindEnum.NORMAL.value)

        assert ai_gateway.is_ai_gateway is True
        assert standard_gateway.is_ai_gateway is False

    def test_extra_info_getter(self):
        # Test with empty extra_info
        gateway = G(models.Gateway, _extra_info={})
        assert gateway.extra_info == {}

        # Test with non-empty extra_info
        gateway = G(models.Gateway, _extra_info={"key": "value"})
        assert gateway.extra_info == {"key": "value"}

        # Test with non-empty extra_info
        gateway = G(models.Gateway, _extra_info="null")
        assert gateway.extra_info == {}

    def test_extra_info_setter_normal_gateway(self):
        gateway = G(models.Gateway)

        # Test setting empty dict
        gateway.extra_info = {}
        assert gateway._extra_info == {}

        # Test setting non-empty dict
        gateway.extra_info = {"key": "value"}
        assert gateway._extra_info == {}

        # Exercise the defensive fallback for an invalid value.
        gateway.extra_info = None  # ty: ignore[invalid-assignment]
        assert gateway._extra_info == {}

    def test_extra_info_setter_programmable_gateway(self):
        # Test for programmable gateway
        gateway = G(models.Gateway, kind=models.GatewayKindEnum.PROGRAMMABLE.value)

        # Test valid language and repository
        gateway.extra_info = {"language": "python", "repository": "https://example.com/repo"}
        assert gateway._extra_info == {"language": "python", "repository": "https://example.com/repo"}

        # Test invalid language
        with pytest.raises(ValueError, match="language should be one of \\[python, go\\]"):
            gateway.extra_info = {"language": "invalid", "repository": "https://example.com/repo"}

        # Test missing repository
        with pytest.raises(ValueError, match="repository is required"):
            gateway.extra_info = {"language": "python"}

    # def test_extra_info_setter_non_programmable_gateway(self):
    #     # Test for non-programmable gateway
    #     gateway = G(models.Gateway, kind=models.GatewayKindEnum.NORMAL.value)

    #     # Setting any extra info should result in empty dict
    #     gateway.extra_info = {"key": "value"}
    #     assert gateway._extra_info == {}


class TestBackend:
    def test_kind_default_and_is_ai(self, fake_gateway):
        standard_backend = G(models.Backend, gateway=fake_gateway)
        ai_backend = G(models.Backend, gateway=fake_gateway, kind=BackendKindEnum.AI.value)

        assert standard_backend.kind == BackendKindEnum.STANDARD.value
        assert standard_backend.is_ai is False
        assert ai_backend.is_ai is True


class TestResource:
    @pytest.mark.parametrize(
        "field_name",
        ["oauth2_public_client_enabled", "oauth2_personal_client_enabled"],
    )
    def test_oauth2_client_fields_are_unindexed_booleans(self, field_name):
        field = models.Resource._meta.get_field(field_name)

        assert isinstance(field, BooleanField)
        assert field.get_internal_type() == "BooleanField"
        assert field.default is False
        assert getattr(field, "db_index", None) is False

    def test_kind_default_and_is_ai(self, fake_gateway):
        standard_resource = G(models.Resource, gateway=fake_gateway)
        ai_resource = G(models.Resource, gateway=fake_gateway, kind=ResourceKindEnum.AI.value)

        assert standard_resource.kind == ResourceKindEnum.STANDARD.value
        assert standard_resource.is_ai is False
        assert ai_resource.is_ai is True


class TestPublishEvent:
    def test_meta_indexes(self):
        assert any(index.fields == ["gateway", "publish"] for index in models.PublishEvent._meta.indexes)

    @pytest.mark.parametrize(
        "name, expected",
        [
            (PublishEventNameTypeEnum.VALIDATE_CONFIGURATION.value, False),
            (PublishEventNameTypeEnum.LOAD_CONFIGURATION.value, True),
        ],
    )
    def test_is_last(self, name, expected):
        gateway = G(models.PublishEvent, name=name)
        assert gateway.is_last == expected

    @pytest.mark.parametrize(
        "name, status, expected",
        [
            # doing
            (PublishEventNameTypeEnum.VALIDATE_CONFIGURATION.value, PublishEventStatusEnum.DOING.value, True),
            (PublishEventNameTypeEnum.LOAD_CONFIGURATION.value, PublishEventStatusEnum.DOING.value, True),
            # not doing
            (PublishEventNameTypeEnum.VALIDATE_CONFIGURATION.value, PublishEventStatusEnum.PENDING.value, False),
            # not is_last and success
            (PublishEventNameTypeEnum.VALIDATE_CONFIGURATION.value, PublishEventStatusEnum.SUCCESS.value, True),
        ],
    )
    def test_is_running(self, name, status, expected):
        gateway = G(models.PublishEvent, name=name, status=status)
        assert gateway.is_running == expected

    @pytest.mark.parametrize("status", [PublishEventStatusEnum.DOING.value, PublishEventStatusEnum.SUCCESS.value])
    def test_running_event_without_creation_time_remains_running(self, status):
        event = models.PublishEvent(
            name=PublishEventNameTypeEnum.VALIDATE_CONFIGURATION.value, status=status, created_time=None
        )

        assert event.get_release_history_status() == ReleaseHistoryStatusEnum.DOING.value


class TestProxySnapshot:
    @pytest.mark.parametrize("schemas", [None, {}])
    def test_proxy_without_optional_schema_can_be_snapshotted(self, fake_resource, schemas):
        models.Proxy.objects.filter(resource=fake_resource).update(schema=None)
        proxy = models.Proxy.objects.get(resource=fake_resource)

        snapshot = proxy.snapshot(as_dict=True, schemas=schemas)

        assert snapshot["id"] == proxy.pk
        assert snapshot["schema"] == {}
