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

from unittest import TestCase

import pytest
from rest_framework.exceptions import ValidationError

from apigateway.apis.web.permission import serializers


class TestAppPermissionApplyApprovalInputSLZ(TestCase):
    def test_validate(self):
        data = [
            {
                "params": {
                    "ids": [1, 2, 3],
                    "status": "approved",
                    "comment": "ok",
                },
                "expected": {
                    "ids": [1, 2, 3],
                    "status": "approved",
                    "comment": "ok",
                },
            },
            {
                "params": {
                    "ids": [1, 2, 3],
                    "part_resource_ids": {
                        1: [1, 2],
                    },
                    "status": "approved",
                    "comment": "ok",
                },
                "expected": {
                    "ids": [1, 2, 3],
                    "part_resource_ids": {
                        "1": [1, 2],
                    },
                    "status": "approved",
                    "comment": "ok",
                },
            },
            {
                "params": {
                    "ids": [1, 2, 3],
                    "part_resource_ids": {},
                    "status": "approved",
                    "comment": "ok",
                },
                "expected": {
                    "ids": [1, 2, 3],
                    "part_resource_ids": {},
                    "status": "approved",
                    "comment": "ok",
                },
            },
            {
                "params": {
                    "ids": [1, 2, 3],
                    "part_resource_ids": {1: []},
                    "status": "approved",
                    "comment": "ok",
                },
                "will_error": True,
            },
        ]

        for test in data:
            slz = serializers.AppPermissionApplyApprovalInputSLZ(data=test["params"])
            slz.is_valid()
            if test.get("will_error"):
                self.assertTrue(slz.errors)
            else:
                self.assertEqual(slz.validated_data, test["expected"])


class TestAppPermissionInputSLZ:
    @pytest.fixture(autouse=True)
    def setup_fixtures(self, mocker):
        mocker.patch("apigateway.apis.web.permission.serializers.BKAppCodeValidator.__call__")

    @pytest.mark.parametrize("app_code", ["public", "personal"])
    def test_reject_oauth2_builtin_app_code(self, app_code):
        field = serializers.AppPermissionInputSLZ().fields["bk_app_code"]

        with pytest.raises(ValidationError):
            field.run_validation(app_code)
