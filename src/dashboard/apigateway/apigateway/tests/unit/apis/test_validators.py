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

from apigateway.apis.validators import (
    BKAppCodeListValidator,
    BKAppCodeValidator,
    SchemeHostInputValidator,
    UpstreamValidator,
    UserManagedBKAppCodeListValidator,
    UserManagedBKAppCodeValidator,
)
from apigateway.common.constants import CallSourceTypeEnum


class TestBKAppCodeListValidator:
    class RecordSLZ(serializers.Serializer):
        bk_app_code_list = serializers.ListField(child=serializers.CharField(), validators=[BKAppCodeListValidator()])

    def test_validate(self):
        # ok, empty
        slz = self.RecordSLZ(data={"bk_app_code_list": []})
        slz.is_valid(raise_exception=True)

        # ok, has app
        slz = self.RecordSLZ(data={"bk_app_code_list": ["exist-app"]})
        slz.is_valid(raise_exception=True)

        # failed
        slz = self.RecordSLZ(data={"bk_app_code_list": ["invalid#"]})
        with pytest.raises(ValidationError):
            slz.is_valid(raise_exception=True)


class TestBKAppCodeValidator:
    class RecordSLZ(serializers.Serializer):
        bk_app_code = serializers.CharField(validators=[BKAppCodeValidator()], allow_blank=True)

    def test_validate(self):
        # ok, bk_app_code is blank
        slz = self.RecordSLZ(data={"bk_app_code": ""})
        slz.is_valid(raise_exception=True)

        # ok, valid bk_app_code
        slz = self.RecordSLZ(data={"bk_app_code": "exist-app"})
        slz.is_valid(raise_exception=True)

        # failed, invalid bk_app_code
        slz = self.RecordSLZ(data={"bk_app_code": "invalid#"})
        with pytest.raises(ValidationError):
            slz.is_valid(raise_exception=True)


class TestUserManagedBKAppCodeValidator:
    @pytest.mark.parametrize("app_code", ["public", "personal"])
    def test_reject_oauth2_builtin_app_code(self, app_code):
        with pytest.raises(ValidationError):
            UserManagedBKAppCodeValidator()(app_code)

    def test_allow_normal_app_code(self):
        assert UserManagedBKAppCodeValidator()("exist-app") is None


class TestUserManagedBKAppCodeListValidator:
    @pytest.mark.parametrize("app_code", ["public", "personal"])
    def test_reject_oauth2_builtin_app_code(self, app_code):
        with pytest.raises(ValidationError):
            UserManagedBKAppCodeListValidator()(["exist-app", app_code])

    def test_allow_normal_app_codes(self):
        assert UserManagedBKAppCodeListValidator()(["app-1", "app-2"]) is None


class TestUpstreamValidator:
    """测试上游配置校验器"""

    def test_validate_wrr_loadbalance_with_weight(self):
        """测试 WRR 负载均衡类型，所有 host 都有权重"""
        validator = UpstreamValidator()
        attrs = {
            "loadbalance": "weighted-roundrobin",
            "hosts": [
                {"host": "example1.com", "weight": 100},
                {"host": "example2.com", "weight": 200},
            ],
        }
        serializer = None

        # 应该通过验证
        result = validator(attrs, serializer)
        assert result is None

    def test_validate_wrr_loadbalance_without_weight(self):
        """测试 WRR 负载均衡类型，有 host 没有权重"""
        validator = UpstreamValidator()
        attrs = {
            "loadbalance": "weighted-roundrobin",
            "hosts": [
                {"host": "example1.com", "weight": 100},
                {"host": "example2.com"},  # 没有权重
            ],
        }
        serializer = None

        # 应该抛出验证错误
        with pytest.raises(serializers.ValidationError) as exc_info:
            validator(attrs, serializer)
        assert "负载均衡类型为 Weighted-RR 时，Host 权重必填" in str(exc_info.value)

    def test_validate_chash_loadbalance_without_hash_on(self):
        """测试 CHash 负载均衡类型，缺少 hash_on 参数"""
        validator = UpstreamValidator()
        attrs = {"loadbalance": "chash", "key": "some_key", "hosts": [{"host": "example.com"}]}
        serializer = None

        # 应该抛出验证错误
        with pytest.raises(serializers.ValidationError) as exc_info:
            validator(attrs, serializer)
        assert "hash_on is required when loadbalance is chash" in str(exc_info.value)

    def test_validate_chash_loadbalance_without_key(self):
        """测试 CHash 负载均衡类型，缺少 key 参数"""
        validator = UpstreamValidator()
        attrs = {"loadbalance": "chash", "hash_on": "vars", "hosts": [{"host": "example.com"}]}
        serializer = None

        # 应该抛出验证错误
        with pytest.raises(serializers.ValidationError) as exc_info:
            validator(attrs, serializer)
        assert "key is required when loadbalance is chash" in str(exc_info.value)

    def test_validate_chash_vars_hash_on_with_dollar_prefix(self):
        """测试 CHash 负载均衡类型，vars hash_on 且 key 以 $ 开头"""
        validator = UpstreamValidator()
        attrs = {
            "loadbalance": "chash",
            "hash_on": "vars",
            "key": "$valid_key",  # 以 $ 开头
            "hosts": [{"host": "example.com"}],
        }
        serializer = None

        # 应该通过验证
        result = validator(attrs, serializer)
        assert result is None

    def test_validate_chash_vars_combinations_hash_on_without_dollar_prefix(self):
        """测试 CHash 负载均衡类型，vars_combinations hash_on 但 key 不以 $ 开头"""
        validator = UpstreamValidator()
        attrs = {
            "loadbalance": "chash",
            "hash_on": "vars_combinations",
            "key": "invalid_key",  # 不以 $ 开头
            "hosts": [{"host": "example.com"}],
        }
        serializer = None

        # 应该抛出验证错误
        with pytest.raises(serializers.ValidationError) as exc_info:
            validator(attrs, serializer)
        assert "key must start with $ when hash_on is vars" in str(exc_info.value)

    def test_validate_chash_vars_combinations_hash_on_with_dollar_prefix(self):
        """测试 CHash 负载均衡类型，vars_combinations hash_on 且 key 以 $ 开头"""
        validator = UpstreamValidator()
        attrs = {
            "loadbalance": "chash",
            "hash_on": "vars_combinations",
            "key": "$valid_key",  # 以 $ 开头
            "hosts": [{"host": "example.com"}],
        }
        serializer = None

        # 应该通过验证
        result = validator(attrs, serializer)
        assert result is None

    def test_validate_chash_header_hash_on_with_http_prefix(self):
        """测试 CHash 负载均衡类型，header hash_on"""
        validator = UpstreamValidator()
        attrs = {
            "loadbalance": "chash",
            "hash_on": "header",
            "key": "content-type",
            "hosts": [{"host": "example.com"}],
        }
        serializer = None

        # 应该通过验证
        result = validator(attrs, serializer)
        assert result is None

    def test_validate_chash_cookie_hash_on_with_cookie_prefix(self):
        """测试 CHash 负载均衡类型，cookie hash_on 且 key"""
        validator = UpstreamValidator()
        attrs = {
            "loadbalance": "chash",
            "hash_on": "cookie",
            "key": "session_id",
            "hosts": [{"host": "example.com"}],
        }
        serializer = None

        # 应该通过验证
        result = validator(attrs, serializer)
        assert result is None

    def test_validate_other_loadbalance_types(self):
        """测试其他负载均衡类型（RR, EWMA, LEAST_CONN）"""
        validator = UpstreamValidator()
        other_loadbalance_types = ["roundrobin", "ewma", "least_conn"]

        for loadbalance_type in other_loadbalance_types:
            attrs = {"loadbalance": loadbalance_type, "hosts": [{"host": "example.com"}]}
            serializer = None

            # 应该通过验证
            result = validator(attrs, serializer)
            assert result is None


class TestSchemeHostInputValidator:
    @pytest.mark.parametrize(
        "data, expected, will_error",
        [
            (
                {
                    "backend": {
                        "name": "backend-1",
                        "config": {
                            "timeout": 60,
                            "loadbalance": "roundrobin",
                            "hosts": [
                                {"host": "http://test.com", "weight": 100},
                                {"host": "https://example.com", "weight": 100},
                            ],
                        },
                    },
                    "source": CallSourceTypeEnum.OpenAPI.value,
                },
                None,
                False,
            ),
            (
                {
                    "backend": {
                        "name": "backend-2",
                        "config": {
                            "timeout": 60,
                            "loadbalance": "roundrobin",
                            "hosts": [{"host": "http://127.0.0.1", "weight": 100}],
                        },
                    },
                    "source": CallSourceTypeEnum.OpenAPI.value,
                },
                {
                    "error_message": "[ErrorDetail(string='后端服务【Test Backend】的配置，host: 127.0.0.1 不能使用该地址。', code='invalid')]",
                },
                True,
            ),
        ],
    )
    def test_validate_scheme_openapi_backend(self, data, expected, will_error):
        fake_backend_dict = data["backend"]
        backend_name = fake_backend_dict["name"]
        validator = SchemeHostInputValidator(fake_backend_dict, fake_backend_dict["config"]["hosts"])
        if will_error:
            with pytest.raises(Exception) as exc_info:
                validator.validate_scheme(data["source"])
            expected_msg = expected["error_message"].replace("Test Backend", backend_name)
            assert str(exc_info.value) == expected_msg
        else:
            validator.validate_scheme(data["source"])

    def test_forbidden_openapi_host(self):
        validator = SchemeHostInputValidator({"name": "backend"}, [{"host": "http://LOCALHOST:8080"}])
        with pytest.raises(ValidationError, match="不能使用该地址"):
            validator.validate_scheme(CallSourceTypeEnum.OpenAPI.value)
