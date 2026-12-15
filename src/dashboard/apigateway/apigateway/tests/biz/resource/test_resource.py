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

from typing import TypedDict

import pytest
from django_dynamic_fixture import G

from apigateway.apps.label.models import APILabel, ResourceLabel
from apigateway.biz.resource import ResourceHandler
from apigateway.core.models import Gateway, Resource
from apigateway.service.contexts import ResourceAuthContext


class _AuthConfigCase(TypedDict):
    config: dict[str, bool]
    expected: dict[str, bool]
    expected_public: bool
    expected_personal: bool


class TestResourceHandler:
    @pytest.fixture(autouse=True)
    def setup_fixtures(self):
        self.gateway = G(Gateway)

    def test_save_resource_labels(self, fake_resource):
        fake_gateway = fake_resource.gateway

        label_1 = G(APILabel, gateway=fake_gateway)
        label_2 = G(APILabel, gateway=fake_gateway)
        G(ResourceLabel, resource=fake_resource, api_label=label_1)

        # test save label
        ResourceHandler().save_resource_labels(fake_gateway, fake_resource, [label_2.id, label_1.id])
        assert ResourceLabel.objects.filter(resource=fake_resource).count() == 2

        # test delete invalid labels
        ResourceHandler().save_resource_labels(fake_gateway, fake_resource, [label_2.id])
        assert ResourceLabel.objects.filter(resource=fake_resource).count() == 1

    @pytest.mark.parametrize("label_kind", ["foreign", "mixed", "missing", "local", "empty"])
    def test_batch_update_resource_labels_scopes_resources_and_labels(self, fake_resource, fake_resource1, label_kind):
        gateway = fake_resource.gateway
        old_label = G(APILabel, gateway=gateway)
        local_label = G(APILabel, gateway=gateway)
        foreign_resource = G(Resource)
        foreign_label = G(APILabel, gateway=foreign_resource.gateway)
        G(ResourceLabel, resource=foreign_resource, api_label=foreign_label)
        foreign_labels_before = list(ResourceLabel.objects.filter(resource=foreign_resource).values())
        invalid_label_id = foreign_label.id
        if label_kind == "missing":
            missing_label = G(APILabel, gateway=gateway)
            invalid_label_id = missing_label.id
            missing_label.delete()
        for resource in [fake_resource, fake_resource1]:
            G(ResourceLabel, resource=resource, api_label=old_label)
        label_ids = {
            "foreign": [invalid_label_id],
            "mixed": [local_label.id, invalid_label_id],
            "missing": [invalid_label_id],
            "local": [local_label.id],
            "empty": [],
        }[label_kind]

        ResourceHandler.batch_update_resource_labels(
            gateway, [fake_resource.id, fake_resource1.id, foreign_resource.id], label_ids
        )

        expected_labels = {local_label.id} if label_kind in {"mixed", "local"} else set()
        for resource in [fake_resource, fake_resource1]:
            assert (
                set(ResourceLabel.objects.filter(resource=resource).values_list("api_label_id", flat=True))
                == expected_labels
            )
        assert list(ResourceLabel.objects.filter(resource=foreign_resource).values()) == foreign_labels_before

    def test_get_default_auth_config(self):
        assert ResourceHandler.get_default_auth_config() == {
            "skip_auth_verification": False,
            "auth_verified_required": True,
            "app_verified_required": True,
            "resource_perm_required": True,
        }

    def test_save_auth_config(self):
        resource = G(Resource)
        data: list[_AuthConfigCase] = [
            {
                "config": {
                    "auth_verified_required": True,
                    "app_verified_required": True,
                    "resource_perm_required": True,
                    "oauth2_public_client_enabled": True,
                    "oauth2_personal_client_enabled": False,
                },
                "expected": {
                    "skip_auth_verification": False,
                    "auth_verified_required": True,
                    "app_verified_required": True,
                    "resource_perm_required": True,
                },
                "expected_public": True,
                "expected_personal": False,
            },
            {
                "config": {
                    "skip_auth_verification": True,
                    "auth_verified_required": True,
                    "app_verified_required": True,
                    "resource_perm_required": True,
                },
                "expected": {
                    "skip_auth_verification": True,
                    "auth_verified_required": True,
                    "app_verified_required": True,
                    "resource_perm_required": True,
                },
                "expected_public": True,
                "expected_personal": False,
            },
        ]
        for test in data:
            ResourceHandler.save_auth_config(resource.id, test["config"])
            assert ResourceAuthContext().get_config(resource.id) == test["expected"]
            resource.refresh_from_db()
            assert resource.oauth2_public_client_enabled is test["expected_public"]
            assert resource.oauth2_personal_client_enabled is test["expected_personal"]

        # test skip_auth_verification=True in database
        ResourceHandler.save_auth_config(
            resource.id,
            {
                "skip_auth_verification": True,
                "auth_verified_required": False,
                "app_verified_required": False,
                "resource_perm_required": False,
            },
        )
        data: list[_AuthConfigCase] = [
            {
                "config": {
                    "auth_verified_required": True,
                    "app_verified_required": True,
                    "resource_perm_required": True,
                },
                "expected": {
                    "skip_auth_verification": True,
                    "auth_verified_required": True,
                    "app_verified_required": True,
                    "resource_perm_required": True,
                },
                "expected_public": True,
                "expected_personal": False,
            },
            {
                "config": {
                    "skip_auth_verification": False,
                    "auth_verified_required": True,
                    "app_verified_required": False,
                    "resource_perm_required": True,
                },
                "expected": {
                    "skip_auth_verification": False,
                    "auth_verified_required": True,
                    "app_verified_required": False,
                    "resource_perm_required": True,
                },
                "expected_public": True,
                "expected_personal": False,
            },
        ]
        for test in data:
            ResourceHandler.save_auth_config(resource.id, test["config"])
            assert ResourceAuthContext().get_config(resource.id) == test["expected"]
            resource.refresh_from_db()
            assert resource.oauth2_public_client_enabled is test["expected_public"]
            assert resource.oauth2_personal_client_enabled is test["expected_personal"]

    def test_filter_by_resource_filter_condition(self, fake_gateway):
        resource_1 = G(Resource, gateway=fake_gateway, name="test1", method="GET", path="/test")
        resource_2 = G(Resource, gateway=fake_gateway, name="test2", method="POST", path="/test")
        resource_3 = G(Resource, gateway=fake_gateway, name="color", method="PUT", path="/green")
        resource_4 = G(
            Resource,
            gateway=fake_gateway,
            name="other",
            method="GET",
            path="/other",
            description="unique desc keyword",
        )
        label = G(APILabel, gateway=fake_gateway)
        G(ResourceLabel, api_label=label, resource=resource_1)

        result = ResourceHandler.filter_by_resource_filter_condition(fake_gateway.id, {"name": "test1"})
        assert list(result) == [resource_1]

        result = ResourceHandler.filter_by_resource_filter_condition(fake_gateway.id, {"path": "/green"})
        assert list(result) == [resource_3]

        result = ResourceHandler.filter_by_resource_filter_condition(fake_gateway.id, {"method": "POST"})
        assert list(result) == [resource_2]

        result = ResourceHandler.filter_by_resource_filter_condition(fake_gateway.id, {"label_ids": [label.id]})
        assert list(result) == [resource_1]

        result = ResourceHandler.filter_by_resource_filter_condition(fake_gateway.id, {"keyword": "Test"})
        assert result.count() == 2

        result = ResourceHandler.filter_by_resource_filter_condition(fake_gateway.id, {"keyword": "unique desc"})
        assert list(result) == [resource_4]

        result = ResourceHandler.filter_by_resource_filter_condition(fake_gateway.id, {})
        assert result.count() == 4

    def test_group_by_gateway_id(self):
        gateway_1 = G(Gateway)
        gateway_2 = G(Gateway)

        r1 = G(Resource, gateway=gateway_1)
        r2 = G(Resource, gateway=gateway_2)
        r3 = G(Resource, gateway=gateway_1)

        result = ResourceHandler.group_by_gateway_id([r1.id, r2.id, r3.id])
        assert result == {
            gateway_1.id: [r1.id, r3.id],
            gateway_2.id: [r2.id],
        }
