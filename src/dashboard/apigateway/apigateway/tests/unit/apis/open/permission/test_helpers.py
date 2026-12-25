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
import math

import pytest

from apigateway.apis.open.permission.helpers import ResourcePermission


class TestResourcePermission:
    @pytest.fixture
    def mocked_resource(self):
        return {
            "id": 1,
            "name": "test",
            "api_name": "test",
            "description": "desc",
            "description_en": "desc_en",
            "resource_perm_required": True,
            "api_permission": None,
            "resource_permission": None,
            "api_permission_apply_status": "",
            "resource_permission_apply_status": "",
            "doc_link": "",
        }

    @pytest.mark.parametrize(
        "resource, expected",
        [
            (
                {
                    "id": 1,
                    "name": "test",
                    "api_name": "test",
                    "gateway_id": 1,
                    "description": "desc",
                    "description_en": "desc_en",
                    "doc_link": "",
                    "resource_perm_required": True,
                    "api_permission": None,
                    "resource_permission": None,
                    "api_permission_apply_status": "",
                    "resource_permission_apply_status": "pending",
                },
                {
                    "id": 1,
                    "name": "test",
                    "api_name": "test",
                    "gateway_id": 1,
                    "doc_link": "",
                    "description": "desc",
                    "description_en": "desc_en",
                    "permission_status": "pending",
                    "permission_level": "normal",
                    "expires_in": -math.inf,
                },
            ),
        ],
    )
    def test_as_dict(self, resource, expected):
        perm = ResourcePermission.model_validate(resource)
        assert perm.as_dict() == {"gateway_display_name": "", **expected}

    @pytest.mark.parametrize(
        "resource_perm_required, expected",
        [
            (True, "normal"),
            (False, "unlimited"),
        ],
    )
    def test_permission_level(self, mocked_resource, resource_perm_required, expected):
        mocked_resource["resource_perm_required"] = resource_perm_required

        perm = ResourcePermission.model_validate(mocked_resource)
        assert perm.permission_level == expected
