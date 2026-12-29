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
import datetime

import pytest
from dateutil.tz import tzutc
from ddf import G
from rest_framework.exceptions import ValidationError

from apigateway.apis.web.resource.serializers import (
    ResourceBatchUpdateInputSLZ,
    ResourceExportOutputSLZ,
    ResourceInputSLZ,
    ResourceListOutputSLZ,
)
from apigateway.apps.label.models import APILabel
from apigateway.core.constants import ResourceKindEnum
from apigateway.core.models import (
    Backend,
    Proxy,
    Resource,
    Stage,
)


class TestResourceBatchUpdateInputSLZ:
    @pytest.mark.parametrize("is_update_labels", [True, False])
    @pytest.mark.parametrize("label_kind", ["foreign", "mixed", "missing", "local", "empty"])
    def test_validate_label_ids(self, fake_resource, label_kind, is_update_labels):
        local_label = G(APILabel, gateway=fake_resource.gateway)
        foreign_label = G(APILabel)
        missing_label_id = foreign_label.id
        if label_kind == "missing":
            foreign_label.delete()
        label_ids = {
            "foreign": [foreign_label.id],
            "mixed": [local_label.id, foreign_label.id],
            "missing": [missing_label_id],
            "local": [local_label.id],
            "empty": [],
        }[label_kind]
        slz = ResourceBatchUpdateInputSLZ(
            data={
                "ids": [fake_resource.id],
                "is_public": True,
                "allow_apply_permission": True,
                "is_update_labels": is_update_labels,
                "label_ids": label_ids,
            },
            context={"gateway_id": fake_resource.gateway.id},
        )

        if not is_update_labels or label_kind in {"local", "empty"}:
            slz.is_valid(raise_exception=True)
            assert slz.validated_data["label_ids"] == label_ids
        else:
            assert not slz.is_valid()
            assert set(slz.errors) == {"label_ids"}


class TestResourceListOutputSLZ:
    @pytest.mark.parametrize(
        "context, expected",
        [
            (
                {"latest_version_created_time": None},
                False,
            ),
            (
                {"latest_version_created_time": datetime.datetime(2020, 1, 1, tzinfo=tzutc())},
                True,
            ),
            (
                {"latest_version_created_time": datetime.datetime(2220, 1, 1, tzinfo=tzutc())},
                False,
            ),
        ],
    )
    def test_has_updated(self, fake_resource, context, expected):
        slz = ResourceListOutputSLZ(fake_resource, context=context)
        assert slz.get_has_updated(fake_resource) is expected


class TestResourceInputSLZ:
    def test_validate(self, fake_resource, faker):
        fake_gateway = fake_resource.gateway
        backend = G(Backend, gateway=fake_gateway)
        data = {
            "name": "test",
            "description": faker.pystr(),
            "method": "GET",
            "path": "/test/",
            "match_subpath": False,
            "is_public": True,
            "allow_apply_permission": True,
            "auth_config": {
                "auth_verified_required": True,
                "app_verified_required": True,
                "resource_perm_required": True,
            },
            "backend": {
                "id": backend.id,
                "config": {
                    "method": "GET",
                    "path": "/test",
                    "match_subpath": False,
                    "timeout": 0,
                },
            },
            "label_ids": [],
        }

        slz = ResourceInputSLZ(
            data=data,
            context={
                "gateway": fake_gateway,
                "stages": Stage.objects.filter(gateway=fake_gateway),
            },
        )
        slz.is_valid(raise_exception=True)

        assert slz.validated_data["backend"] == backend
        assert slz.validated_data["resource"] is None

        slz = ResourceInputSLZ(
            fake_resource,
            data=data,
            context={
                "gateway": fake_gateway,
                "stages": Stage.objects.filter(gateway=fake_gateway),
            },
        )
        slz.is_valid(raise_exception=True)
        assert slz.validated_data["resource"] == fake_resource

        invalid_name_data = data.copy()
        invalid_name_data["name"] = "test-"
        slz = ResourceInputSLZ(
            fake_resource,
            data=invalid_name_data,
            context={
                "gateway": fake_gateway,
                "stages": Stage.objects.filter(gateway=fake_gateway),
            },
        )
        assert not slz.is_valid(raise_exception=False)

    def test_validate_method(self, fake_gateway):
        r1 = G(Resource, gateway=fake_gateway, method="POST", path="/foo")
        r2 = G(Resource, gateway=fake_gateway, method="ANY", path="/bar")

        with pytest.raises(ValidationError):
            slz = ResourceInputSLZ()
            slz._validate_method(fake_gateway, "/foo", "ANY")

        with pytest.raises(ValidationError):
            slz = ResourceInputSLZ()
            slz._validate_method(fake_gateway, "/bar", "GET")

        slz = ResourceInputSLZ(r1)
        slz._validate_method(fake_gateway, "/foo", "ANY")

        slz = ResourceInputSLZ(r2)
        slz._validate_method(fake_gateway, "/bar", "GET")

    def test_validate_backend_id(self, fake_gateway):
        backend = G(Backend, gateway=fake_gateway)

        slz = ResourceInputSLZ()
        with pytest.raises(ValidationError):
            slz._validate_backend_id(fake_gateway, 0)

        result = slz._validate_backend_id(fake_gateway, backend.id)
        assert result == backend


class TestResourceExportOutputSLZ:
    def test_to_representation(self, fake_resource, echo_plugin_resource_binding):
        fake_resource.kind = ResourceKindEnum.AI.value
        fake_resource.save()
        proxies = {proxy.resource_id: proxy for proxy in Proxy.objects.filter(resource__in=[fake_resource])}
        backends = {backend.id: backend for backend in Backend.objects.filter(gateway=fake_resource.gateway)}

        slz = ResourceExportOutputSLZ(
            [fake_resource],
            many=True,
            context={
                "labels": {fake_resource.id: [{"id": 1, "name": "foo"}]},
                "proxies": proxies,
                "backends": backends,
                "auth_configs": {fake_resource.id: {"foo": True}},
                "resource_id_to_plugin_bindings": {fake_resource.id: [echo_plugin_resource_binding]},
                "resource_id_to_schema": {},
            },
        )
        assert len(slz.data) == 1
        assert slz.data[0]["kind"] == ResourceKindEnum.AI.value
