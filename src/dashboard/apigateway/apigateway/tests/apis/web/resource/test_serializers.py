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
    BackendPathCheckInputSLZ,
    HttpBackendConfigSLZ,
    ResourceAuthConfigSLZ,
    ResourceBatchUpdateInputSLZ,
    ResourceDataImportSLZ,
    ResourceExportOutputSLZ,
    ResourceImportCheckInputSLZ,
    ResourceImportInfoSLZ,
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


class TestResourceAuthConfigSLZ:
    def test_omitted_fields_are_not_added(self):
        slz = ResourceAuthConfigSLZ(data={})
        slz.is_valid(raise_exception=True)

        assert slz.validated_data == {}

    @pytest.mark.parametrize(
        "oauth2_config",
        [
            {"oauth2_public_client_enabled": True},
            {"oauth2_personal_client_enabled": True},
        ],
    )
    def test_oauth2_client_requires_user_authentication(self, oauth2_config):
        slz = ResourceAuthConfigSLZ(
            data={
                "auth_verified_required": False,
                **oauth2_config,
            }
        )

        assert not slz.is_valid()
        assert "non_field_errors" in slz.errors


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


class TestHttpBackendConfigSLZ:
    @pytest.mark.parametrize(
        "data, expected",
        [
            (
                {
                    "method": "GET",
                    "path": "/test",
                },
                {
                    "method": "GET",
                    "path": "/test",
                    "legacy_upstreams": None,
                    "legacy_transform_headers": None,
                },
            ),
            (
                {
                    "method": "GET",
                    "path": "/test",
                    "legacy_upstreams": None,
                    "legacy_transform_headers": None,
                },
                {
                    "method": "GET",
                    "path": "/test",
                    "legacy_upstreams": None,
                    "legacy_transform_headers": None,
                },
            ),
            (
                {
                    "method": "GET",
                    "path": "/test",
                    "legacy_upstreams": {
                        "hosts": [{"host": "http://{env.foo}", "weight": 20}],
                        "loadbalance": "roundrobin",
                    },
                    "legacy_transform_headers": {"set": {"x-token": "test"}, "delete": ["x-token"]},
                },
                {
                    "method": "GET",
                    "path": "/test",
                    "legacy_upstreams": {
                        "hosts": [{"host": "http://{env.foo}", "weight": 20}],
                        "loadbalance": "roundrobin",
                    },
                    "legacy_transform_headers": {"set": {"x-token": "test"}, "delete": ["x-token"]},
                },
            ),
        ],
    )
    def test_validate(self, data, expected):
        slz = HttpBackendConfigSLZ(data=data)
        slz.is_valid(raise_exception=True)
        assert slz.data == expected


class TestResourceInputSLZ:
    @pytest.mark.parametrize(
        "description_en, expected",
        [
            ("test", "test"),
            ("", None),
            (None, None),
        ],
    )
    def test_validate_description_en(self, description_en, expected):
        slz = ResourceInputSLZ()
        result = slz.validate_description_en(description_en)
        assert result == expected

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

    @pytest.mark.parametrize(
        "data",
        [
            {"match_subpath": True, "backend": {"config": {"match_subpath": False}}},
            {"match_subpath": False, "backend": {"config": {"match_subpath": True}}},
        ],
    )
    def test_validate_match_subpath__error(self, data):
        slz = ResourceInputSLZ()
        with pytest.raises(ValidationError, match="值必须相同"):
            slz._validate_match_subpath(data)

    def test_validate_backend_id(self, fake_gateway):
        backend = G(Backend, gateway=fake_gateway)

        slz = ResourceInputSLZ()
        with pytest.raises(ValidationError):
            slz._validate_backend_id(fake_gateway, 0)

        result = slz._validate_backend_id(fake_gateway, backend.id)
        assert result == backend


class TestResourceDataImportSLZ:
    @pytest.mark.parametrize(
        "description_en, expected",
        [
            ("test", "test"),
            ("", None),
            (None, None),
        ],
    )
    def test_validate_description_en(self, description_en, expected):
        slz = ResourceDataImportSLZ()
        result = slz.validate_description_en(description_en)
        assert result == expected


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


class TestBackendPathCheckInputSLZ:
    def test_validate(self):
        data = {
            "path": "/foo/{color}",
            "backend_id": 1,
            "backend_path": "/bar/{color}",
        }

        slz = BackendPathCheckInputSLZ(data=data, context={"stages": []})
        slz.is_valid(raise_exception=True)

        assert slz.validated_data["path"] == data["path"]
        assert slz.validated_data["backend_config"]["path"] == data["backend_path"]


def test_web_import_preserves_yaml_during_preview_and_apply():
    content = "pluginConfigs:\n  - type: echo\n    yaml: |\n      body: |\n        hello  \n"
    check = ResourceImportCheckInputSLZ(data={"content": content})
    assert check.is_valid(), check.errors
    assert check.validated_data["content"] == content
    configs = [{"type": "echo", "yaml": "body: |\n  hello  \n"}]
    preview = ResourceImportInfoSLZ().fields["plugin_configs"].run_validation(configs)
    assert preview == configs
    assert ResourceDataImportSLZ().fields["plugin_configs"].run_validation(preview) == configs
