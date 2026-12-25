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
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from apigateway.apis.web.resource.validators import (
    BackendPathVarsValidator,
    PathVarsValidator,
)


class FakePathVarsSLZ(serializers.Serializer):
    path = serializers.CharField(allow_blank=True)

    class Meta:
        validators = [
            PathVarsValidator(),
        ]


class TestPathVarsValidator:
    @pytest.mark.parametrize(
        "data, expected",
        [
            (
                {"path": ""},
                None,
            ),
            (
                {"path": "/foo"},
                None,
            ),
            (
                {"path": "/color/{my-color}"},
                ValidationError,
            ),
            (
                {"path": "/color/{color}/{color}"},
                ValidationError,
            ),
        ],
    )
    def test_validate(self, data, expected):
        slz = FakePathVarsSLZ(data=data)

        if expected is None:
            slz.is_valid(raise_exception=True)
            return

        with pytest.raises(expected):
            slz.is_valid(raise_exception=True)


class TestBackendPathVarsValidator:
    @pytest.mark.parametrize(
        "backend_path, expected, error",
        [
            (
                "/color",
                ([], []),
                None,
            ),
            (
                "/color/{color}",
                (["color"], []),
                None,
            ),
            (
                "/color/{color1}/{color2}/{env.color3}/{env.color4}",
                (["color1", "color2"], ["color3", "color4"]),
                None,
            ),
            (
                "/color/{color#}",
                None,
                ValidationError,
            ),
        ],
    )
    def test_parse_backend_path(self, backend_path, expected, error):
        validator = BackendPathVarsValidator()

        if not error:
            assert validator._parse_backend_path(backend_path) == expected
            return

        with pytest.raises(error):
            validator._parse_backend_path(backend_path)

    @pytest.mark.parametrize(
        "normal_path_vars, path, error",
        [
            (
                [],
                "/color",
                None,
            ),
            (
                ["color"],
                "/color/{color}",
                None,
            ),
            (
                ["color"],
                "/color",
                ValidationError,
            ),
        ],
    )
    def test_validate_normal_path_vars(self, normal_path_vars, path, error):
        validator = BackendPathVarsValidator()

        if not error:
            assert validator._validate_normal_path_vars("", normal_path_vars, path) is None
            return

        with pytest.raises(error):
            validator._validate_normal_path_vars("", normal_path_vars, path)
