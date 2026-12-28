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

from apigateway.core import models
from apigateway.core.constants import (
    PublishEventNameTypeEnum,
    PublishEventStatusEnum,
    ReleaseHistoryStatusEnum,
)

# def test_extra_info_setter_non_programmable_gateway(self):
#     # Test for non-programmable gateway
#     gateway = G(models.Gateway, kind=models.GatewayKindEnum.NORMAL.value)

#     # Setting any extra info should result in empty dict
#     gateway.extra_info = {"key": "value"}
#     assert gateway._extra_info == {}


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


class TestPublishEvent:
    def test_meta_indexes(self):
        assert any(index.fields == ["gateway", "publish"] for index in models.PublishEvent._meta.indexes)

    @pytest.mark.parametrize("status", [PublishEventStatusEnum.DOING.value, PublishEventStatusEnum.SUCCESS.value])
    def test_running_event_without_creation_time_remains_running(self, status):
        event = models.PublishEvent(
            name=PublishEventNameTypeEnum.VALIDATE_CONFIGURATION.value, status=status, created_time=None
        )

        assert event.get_release_history_status() == ReleaseHistoryStatusEnum.DOING.value
