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
from ddf import G

from apigateway.biz.openapi import BaseParser, ResourceDataConvertor
from apigateway.core.constants import BackendKindEnum, GatewayKindEnum, ResourceKindEnum
from apigateway.core.models import Backend, Resource
from apigateway.tests.utils.testing import require_value


class TestResourceDataConvertor:
    def test_convert_ai_resource(self, fake_gateway):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        backend = G(Backend, gateway=fake_gateway, name="openai-primary", kind=BackendKindEnum.AI.value)

        result = ResourceDataConvertor(
            fake_gateway,
            [
                {
                    "kind": ResourceKindEnum.AI.value,
                    "name": "chat",
                    "method": "POST",
                    "path": "/chat",
                    "backend_name": backend.name,
                    "backend_config": None,
                }
            ],
        ).convert()

        assert result[0].kind == ResourceKindEnum.AI.value
        assert result[0].backend == backend
        assert result[0].backend_config is None

    def test_convert(self, fake_gateway, faker):
        resource_1 = G(Resource, gateway=fake_gateway, name="test1", method="GET", path="/test1")
        resource_2 = G(Resource, gateway=fake_gateway, name="test2", method="POST", path="/test2")

        backend_1 = G(Backend, gateway=fake_gateway, name="foo")
        backend_2 = G(Backend, gateway=fake_gateway, name="default")

        resources = [
            {
                "id": resource_1.id,
                "name": "test1",
                "method": "GET",
                "path": "/test1",
                "backend_name": "foo",
                "backend_config": {
                    "method": "GET",
                    "path": "/backend/test1",
                },
            },
            {
                "name": "test2_1",
                "method": "POST",
                "path": "/test2",
                "backend_config": {
                    "method": "POST",
                    "path": "/backend/test2",
                },
            },
        ]
        convertor = ResourceDataConvertor(fake_gateway, resources)
        result = convertor.convert()

        assert result[0].resource == resource_1
        assert result[0].backend == backend_1
        assert require_value(result[0].backend_config).path == "/backend/test1"

        assert result[1].resource == resource_2
        assert result[1].backend == backend_2
        assert require_value(result[1].backend_config).path == "/backend/test2"

    @pytest.mark.parametrize(
        "is_public, auth_config, expected_perm, expected_allow_apply",
        [
            (True, {}, True, True),
            (False, {}, True, False),
            (True, {"app_verified_required": False, "resource_perm_required": True}, False, False),
        ],
    )
    def test_convert_normalizes_auth_hierarchy(
        self, fake_gateway, is_public, auth_config, expected_perm, expected_allow_apply
    ):
        G(Backend, gateway=fake_gateway, name="default")

        result = ResourceDataConvertor(
            fake_gateway,
            [
                {
                    "name": "sync_echo",
                    "method": "GET",
                    "path": "/sync-echo",
                    "is_public": is_public,
                    "allow_apply_permission": True,
                    "auth_config": auth_config,
                    "backend_config": {"method": "GET", "path": "/echo"},
                }
            ],
        ).convert()

        assert result[0].auth_config.resource_perm_required is expected_perm
        assert result[0].allow_apply_permission is expected_allow_apply

    def test_convert__error(self, fake_resource):
        resources = [
            {
                "id": fake_resource.id,
                "name": "test1",
                "method": "GET",
                "path": "/test1",
                "backend_name": "not_exist",
                "backend_config": {
                    "method": "GET",
                    "path": "/backend/test1",
                },
            },
        ]

        convertor = ResourceDataConvertor(fake_resource.gateway, resources)
        with pytest.raises(ValueError):
            convertor.convert()

    def test_get_resource_obj(self, fake_resource):
        resource_id_to_obj = {fake_resource.id: fake_resource}
        resource_key_to_resource_obj = {f"{fake_resource.method}:{fake_resource.path}": fake_resource}

        convertor = ResourceDataConvertor(fake_resource.gateway, [])

        resource_obj = convertor._get_resource_obj(
            {"id": fake_resource.id}, resource_id_to_obj, resource_key_to_resource_obj
        )
        assert resource_obj == fake_resource

        resource_obj = convertor._get_resource_obj(
            {"method": fake_resource.method, "path": fake_resource.path},
            resource_id_to_obj,
            resource_key_to_resource_obj,
        )
        assert resource_obj == fake_resource

        with pytest.raises(ValueError):
            convertor._get_resource_obj({"id": 0}, resource_id_to_obj, resource_key_to_resource_obj)


class TestBaseParser:
    def test_operation_deprecation(self):
        resources = BaseParser(
            _openapi_data={
                "paths": {
                    "/users": {
                        "get": {
                            "operationId": "list_users",
                            "deprecated": True,
                            "x-bk-apigateway-resource": {"deprecatedNote": "Use list_users_v2"},
                        }
                    }
                }
            }
        ).get_resources()

        assert resources[0]["is_deprecated"] is True
        assert resources[0]["deprecated_note"] == "Use list_users_v2"

    def test_get_ai_resource(self):
        parser = BaseParser(
            _openapi_data={
                "basePath": "/",
                "paths": {
                    "/chat": {
                        "post": {
                            "operationId": "chat",
                            "x-bk-apigateway-resource": {
                                "kind": "ai",
                                "backend": {"name": "openai-primary"},
                            },
                        }
                    }
                },
            }
        )

        resource = parser.get_resources()[0]

        assert resource["kind"] == ResourceKindEnum.AI.value
        assert resource["backend_name"] == "openai-primary"
        assert resource["backend_config"] is None

    def test_get_standard_resource_rejects_name_only_backend(self):
        parser = BaseParser(
            _openapi_data={
                "basePath": "/",
                "paths": {
                    "/users": {
                        "get": {
                            "operationId": "get_users",
                            "x-bk-apigateway-resource": {
                                "backend": {"name": "default"},
                            },
                        }
                    }
                },
            }
        )

        with pytest.raises(ValueError, match="standard resource HTTP backend requires method, path"):
            parser.get_resources()

    @pytest.mark.parametrize(
        "swagger_data, expected",
        [
            (
                {
                    "basePath": "/",
                    "paths": {
                        "/user": {
                            "get": {
                                "operationId": "get_user",
                            }
                        },
                    },
                },
                {
                    "/user": {
                        "get": {
                            "operationId": "get_user",
                        }
                    }
                },
            ),
        ],
    )
    def test_get_paths(self, swagger_data, expected):
        manager = BaseParser(_openapi_data=swagger_data)
        result = manager.get_paths()
        assert result == expected

    @pytest.mark.parametrize(
        "base_path, paths, expected",
        [
            (
                "/",
                {
                    "/users/": {
                        "get": {},
                    }
                },
                {
                    "/users/": {
                        "get": {},
                    }
                },
            ),
            (
                "/v2/",
                {
                    "/users/": {
                        "get": {},
                    }
                },
                {
                    "/v2/users/": {
                        "get": {},
                    }
                },
            ),
        ],
    )
    def test_add_base_path_to_path(self, base_path, paths, expected):
        manager = BaseParser(_openapi_data={})
        result = manager._add_base_path_to_path(base_path, paths)
        assert result == expected

    @pytest.mark.parametrize(
        "paths, expected",
        [
            (
                {
                    "/user": {
                        "get": {},
                        "post": {},
                    },
                    "/user/1": {
                        "invalid": {},
                    },
                    "/user/2": {
                        "delete": {},
                        "invalid": {},
                    },
                },
                {
                    "/user": {
                        "get": {},
                        "post": {},
                    },
                    "/user/2": {
                        "delete": {},
                    },
                },
            )
        ],
    )
    def test_remove_invalid_method(self, paths, expected):
        manager = BaseParser(_openapi_data={})
        result = manager._remove_invalid_method(paths)
        assert result == expected

    @pytest.mark.parametrize(
        "base_path, path, expected",
        [
            ("/", "/user", "/user"),
            ("/v2", "/user", "/v2/user"),
            ("/v2/", "/user", "/v2/user"),
        ],
    )
    def test_join_path(self, base_path, path, expected):
        manager = BaseParser(_openapi_data={})
        result = manager._join_path(base_path, path)
        assert result == expected

    def test_adapt_method(self, fake_openapi_content):
        importer = BaseParser(fake_openapi_content)
        assert importer._adapt_method("get") == "GET"
        assert importer._adapt_method("x-bk-apigateway-method-any") == "ANY"

    def test_adapt_backend__error(self, fake_openapi_content):
        importer = BaseParser(fake_openapi_content)

        with pytest.raises(ValueError):
            importer._adapt_backend({"type": "MOCK"})

    @pytest.mark.parametrize(
        "backend, expected",
        [
            (
                {
                    "type": "HTTP",
                    "method": "get",
                    "path": "/foo",
                    "matchSubpath": True,
                },
                {
                    "method": "GET",
                    "path": "/foo",
                    "match_subpath": True,
                    "timeout": 0,
                    "legacy_upstreams": None,
                    "legacy_transform_headers": None,
                },
            ),
            (
                {
                    "type": "HTTP",
                    "method": "get",
                    "path": "/foo",
                    "matchSubpath": True,
                    "upstreams": {"loadbalance": "roundrobin", "hosts": [{"host": "http://foo.com", "weight": 100}]},
                    "transformHeaders": {"set": {"x-token": "test"}, "delete": ["x-token"]},
                },
                {
                    "method": "GET",
                    "path": "/foo",
                    "match_subpath": True,
                    "timeout": 0,
                    "legacy_upstreams": {
                        "loadbalance": "roundrobin",
                        "hosts": [{"host": "http://foo.com", "weight": 100}],
                    },
                    "legacy_transform_headers": {"set": {"x-token": "test"}, "delete": ["x-token"]},
                },
            ),
        ],
    )
    def test_adapt_backend(self, fake_openapi_content, backend, expected):
        importer = BaseParser(fake_openapi_content)
        result = importer._adapt_backend(backend)
        assert result == expected

    @pytest.mark.parametrize(
        "summary, description, expected",
        [
            (None, None, ""),
            ("summary text", None, "summary text"),
            (None, "description text", "description text"),
            ("summary text", "description text", "description text"),
            ("", "", ""),
            ("summary text", "", "summary text"),
            ("", "description text", "description text"),
        ],
    )
    def test_adapt_description(self, summary, description, expected):
        parser = BaseParser(_openapi_data={})
        result = parser._adapt_description(summary, description)
        assert result == expected

    @pytest.mark.parametrize(
        "auth_config, expected",
        [
            (
                {
                    "userVerifiedRequired": True,
                    "appVerifiedRequired": True,
                    "resourcePermissionRequired": True,
                    "oauth2PublicClientEnabled": True,
                    "oauth2PersonalClientEnabled": False,
                },
                {
                    "auth_verified_required": True,
                    "app_verified_required": True,
                    "resource_perm_required": True,
                    "oauth2_public_client_enabled": True,
                    "oauth2_personal_client_enabled": False,
                },
            ),
            (
                {
                    "userVerifiedRequired": False,
                    "appVerifiedRequired": False,
                    "resourcePermissionRequired": False,
                },
                {
                    "auth_verified_required": False,
                    "app_verified_required": False,
                    "resource_perm_required": False,
                    "oauth2_public_client_enabled": False,
                    "oauth2_personal_client_enabled": False,
                },
            ),
            (
                {
                    "userVerifiedRequired": False,
                    "appVerifiedRequired": False,
                    "resourcePermissionRequired": True,
                },
                {
                    "auth_verified_required": False,
                    "app_verified_required": False,
                    "resource_perm_required": False,
                    "oauth2_public_client_enabled": False,
                    "oauth2_personal_client_enabled": False,
                },
            ),
        ],
    )
    def test_adapt_auth_config(self, fake_openapi_content, auth_config, expected):
        importer = BaseParser(fake_openapi_content)
        result = importer._adapt_auth_config(auth_config)
        assert result == expected
