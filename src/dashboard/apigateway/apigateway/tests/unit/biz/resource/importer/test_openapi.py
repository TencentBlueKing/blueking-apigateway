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
from openapi_spec_validator.versions import get_spec_version

from apigateway.apps.support.constants import OpenAPIFormatEnum
from apigateway.biz.openapi import OpenAPIImportManager
from apigateway.biz.openapi.schema import openapi_validator_mapping
from apigateway.service.resource_version import BaseExporter, OpenAPIExportManager


class TestOpenAPIImportManagerParse:
    """Regression tests for OpenAPIImportManager.parse() — ensures dict data
    is serialized as valid JSON (not Python repr) before passing to ResolvingParser."""

    @pytest.mark.parametrize("openapi_version", ["2.0", "3.0.1", "3.1.0"])
    @pytest.mark.parametrize("resource_kind", [None, "standard"])
    def test_schema_rejects_name_only_backend_for_standard_resource(self, openapi_version, resource_kind):
        data = self._name_only_backend_document(openapi_version, resource_kind)

        errors = list(openapi_validator_mapping[get_spec_version(data)].cls(data).iter_errors())

        assert errors

    @pytest.mark.parametrize("openapi_version", ["2.0", "3.0.1", "3.1.0"])
    def test_schema_accepts_name_only_backend_for_ai_resource(self, openapi_version):
        data = self._name_only_backend_document(openapi_version, "ai")
        data["paths"]["/chat"]["post"]["x-bk-apigateway-resource"]["backend"]["extra"] = "ignored"

        errors = list(openapi_validator_mapping[get_spec_version(data)].cls(data).iter_errors())

        assert not errors

    @pytest.mark.parametrize("openapi_version", ["2.0", "3.0.1", "3.1.0"])
    @pytest.mark.parametrize(
        "oauth2_value, expect_errors",
        [
            (True, False),
            ("true", True),
        ],
    )
    def test_schema_validates_oauth2_client_fields(self, openapi_version, oauth2_value, expect_errors):
        data = self._name_only_backend_document(openapi_version, "ai")
        data["paths"]["/chat"]["post"]["x-bk-apigateway-resource"]["authConfig"] = {
            "oauth2PublicClientEnabled": oauth2_value,
            "oauth2PersonalClientEnabled": False,
        }

        errors = list(openapi_validator_mapping[get_spec_version(data)].cls(data).iter_errors())

        assert bool(errors) is expect_errors

    @staticmethod
    def _name_only_backend_document(openapi_version, resource_kind):
        extension = {"backend": {"name": "openai-primary"}}
        if resource_kind is not None:
            extension["kind"] = resource_kind

        version = {"swagger": openapi_version} if openapi_version == "2.0" else {"openapi": openapi_version}
        return {
            **version,
            "info": {"version": "0.1", "title": "Test"},
            "paths": {
                "/chat": {
                    "post": {
                        "operationId": "chat",
                        "responses": {"200": {"description": "OK"}},
                        "x-bk-apigateway-resource": extension,
                    }
                }
            },
        }


class TestOpenAPIExporter:
    def test_get_swagger_by_paths(self):
        paths = {
            "/user": {
                "get": {
                    "operationId": "get_user",
                },
            }
        }

        result = OpenAPIExportManager().get_swagger_by_paths(paths=paths, openapi_format=OpenAPIFormatEnum.YAML)
        assert not result.startswith("{")

        result = OpenAPIExportManager().get_swagger_by_paths(paths=paths, openapi_format=OpenAPIFormatEnum.JSON)
        assert result.startswith("{")

    def test_adapt_method(self):
        exporter = BaseExporter()

        result = exporter._adapt_method("ANY")
        assert result == "x-bk-apigateway-method-any"

        result = exporter._adapt_method("POST")
        assert result == "post"

    @pytest.mark.parametrize(
        "data, expected",
        [
            (
                {
                    "backend": {
                        "name": "foo",
                        "config": {"method": "GET", "path": "/foo"},
                    },
                    "proxy_type": "http",
                    "proxy_configs": {},
                },
                {
                    "name": "foo",
                    "type": "HTTP",
                    "method": "get",
                    "path": "/foo",
                    "matchSubpath": False,
                    "timeout": 0,
                },
            ),
            (
                {
                    "backend": {},
                    "proxy_type": "http",
                    "proxy_configs": {
                        "http": {
                            "method": "GET",
                            "path": "/bar",
                            "match_subpath": False,
                            "timeout": 30,
                        }
                    },
                },
                {
                    "type": "HTTP",
                    "method": "get",
                    "path": "/bar",
                    "matchSubpath": False,
                    "timeout": 30,
                    "upstreams": {},
                    "transformHeaders": {},
                },
            ),
        ],
    )
    def test_adapt_backend(self, data, expected):
        exporter = BaseExporter()

        result = exporter._adapt_backend(**data)
        assert result == expected

    def test_adapt_backend__error(self):
        data = {
            "backend": {},
            "proxy_type": "mock",
            "proxy_configs": {},
        }

        exporter = BaseExporter()
        with pytest.raises(ValueError):
            exporter._adapt_backend(**data)

    @pytest.mark.parametrize(
        "auth_config, expected",
        [
            (
                {
                    "auth_verified_required": True,
                },
                {
                    "userVerifiedRequired": True,
                    "appVerifiedRequired": True,
                    "resourcePermissionRequired": True,
                    "oauth2PublicClientEnabled": False,
                    "oauth2PersonalClientEnabled": False,
                },
            ),
            (
                {
                    "auth_verified_required": False,
                    "app_verified_required": False,
                    "resource_perm_required": False,
                },
                {
                    "userVerifiedRequired": False,
                    "appVerifiedRequired": False,
                    "resourcePermissionRequired": False,
                    "oauth2PublicClientEnabled": False,
                    "oauth2PersonalClientEnabled": False,
                },
            ),
            (
                {
                    "auth_verified_required": False,
                    "app_verified_required": False,
                    "resource_perm_required": True,
                },
                {
                    "userVerifiedRequired": False,
                    "appVerifiedRequired": False,
                    "resourcePermissionRequired": False,
                    "oauth2PublicClientEnabled": False,
                    "oauth2PersonalClientEnabled": False,
                },
            ),
        ],
    )
    def test_adapt_auth_config(self, auth_config, expected):
        exporter = BaseExporter()
        result = exporter._adapt_auth_config(auth_config)
        assert result == expected

    def test_generate_paths__plugin_configs_orm_obj(self, fake_plugin_config):
        """plugin_configs 为 PluginConfig ORM 对象列表时（资源配置导出路径），应兼容。"""
        resource = {
            "method": "GET",
            "path": "/test",
            "name": "test_api",
            "description": "",
            "description_en": None,
            "labels": [],
            "is_public": True,
            "allow_apply_permission": True,
            "match_subpath": False,
            "enable_websocket": False,
            "backend": {
                "name": "default",
                "config": {"method": "GET", "path": "/test", "timeout": 0},
            },
            "auth_config": {"auth_verified_required": True},
            "plugin_configs": [fake_plugin_config],
        }
        exporter = BaseExporter()
        paths = exporter._gen_swagger_paths([resource])
        operation = paths["/test"]["get"]

        plugin_configs = operation["x-bk-apigateway-resource"]["pluginConfigs"]
        assert len(plugin_configs) == 1
        assert plugin_configs[0]["type"] == "bk-cors"
        assert "allow_origins" in plugin_configs[0]["yaml"]


class TestOpenAPIImportManagerValidateRefs:
    """Tests for _validate_refs — ensures external $ref values are rejected."""

    @pytest.mark.parametrize("ref_value", ["#/definitions/User", "#User", "#"])
    def test_internal_ref_allowed(self, ref_value):
        """Pure internal fragment refs should pass validation."""
        data = {
            "swagger": "2.0",
            "basePath": "/",
            "info": {"version": "0.1", "title": "Test"},
            "definitions": {
                "User": {"type": "object", "properties": {"name": {"type": "string"}}},
            },
            "paths": {
                "/test/": {
                    "get": {
                        "operationId": "get_test",
                        "responses": {
                            "200": {"schema": {"$ref": ref_value}},
                        },
                        "x-bk-apigateway-resource": {
                            "isPublic": True,
                            "backend": {"type": "HTTP", "path": "/test/", "method": "get", "timeout": 30},
                        },
                    }
                }
            },
        }
        OpenAPIImportManager._validate_refs(data)

    def test_openapi_31_anchor_ref_allowed(self):
        data = {
            "openapi": "3.1.0",
            "info": {"version": "0.1", "title": "Test"},
            "paths": {
                "/test/": {
                    "get": {
                        "operationId": "get_test",
                        "responses": {
                            "200": {
                                "content": {
                                    "application/json": {
                                        "schema": {"$ref": "#userSchema"},
                                    }
                                }
                            },
                        },
                        "x-bk-apigateway-resource": {
                            "isPublic": True,
                            "backend": {"type": "HTTP", "path": "/test/", "method": "get", "timeout": 30},
                        },
                    }
                }
            },
        }

        OpenAPIImportManager._validate_refs(data)

    def test_external_url_ref_rejected(self):
        """HTTP(S) URL $ref should be rejected to prevent SSRF."""
        data = {
            "swagger": "2.0",
            "basePath": "/",
            "info": {"version": "0.1", "title": "Test"},
            "paths": {
                "/test/": {
                    "get": {
                        "operationId": "get_test",
                        "responses": {
                            "200": {"schema": {"$ref": "http://evil.com/schema.json#/definitions/User"}},
                        },
                        "x-bk-apigateway-resource": {
                            "isPublic": True,
                            "backend": {"type": "HTTP", "path": "/test/", "method": "get", "timeout": 30},
                        },
                    }
                }
            },
        }
        with pytest.raises(ValueError, match="external \\$ref"):
            OpenAPIImportManager._validate_refs(data)

    def test_local_file_ref_rejected(self):
        """Local file path $ref should be rejected to prevent file read."""
        data = {
            "swagger": "2.0",
            "basePath": "/",
            "info": {"version": "0.1", "title": "Test"},
            "paths": {
                "/test/": {
                    "get": {
                        "operationId": "get_test",
                        "responses": {
                            "200": {"schema": {"$ref": "/etc/passwd"}},
                        },
                        "x-bk-apigateway-resource": {
                            "isPublic": True,
                            "backend": {"type": "HTTP", "path": "/test/", "method": "get", "timeout": 30},
                        },
                    }
                }
            },
        }
        with pytest.raises(ValueError, match="external \\$ref"):
            OpenAPIImportManager._validate_refs(data)

    def test_relative_file_ref_rejected(self):
        """Relative file path $ref should be rejected."""
        data = {
            "swagger": "2.0",
            "basePath": "/",
            "info": {"version": "0.1", "title": "Test"},
            "paths": {
                "/test/": {
                    "get": {
                        "operationId": "get_test",
                        "responses": {
                            "200": {"schema": {"$ref": "../common/models.yaml#/User"}},
                        },
                        "x-bk-apigateway-resource": {
                            "isPublic": True,
                            "backend": {"type": "HTTP", "path": "/test/", "method": "get", "timeout": 30},
                        },
                    }
                }
            },
        }
        with pytest.raises(ValueError, match="external \\$ref"):
            OpenAPIImportManager._validate_refs(data)

    def test_literal_ref_text_in_description_is_not_misclassified(self):
        data = {
            "swagger": "2.0",
            "basePath": "/",
            "info": {"version": "0.1", "title": "Test"},
            "paths": {
                "/test/": {
                    "get": {
                        "operationId": "get_test",
                        "description": 'example text with {"$ref": "http://evil.com/schema.json"}',
                        "responses": {
                            "200": {"description": "success"},
                        },
                        "x-bk-apigateway-resource": {
                            "isPublic": True,
                            "backend": {"type": "HTTP", "path": "/test/", "method": "get", "timeout": 30},
                        },
                    }
                }
            },
        }

        OpenAPIImportManager._validate_refs(data)

    def test_xss_like_ref_value_is_not_echoed_in_error_message(self):
        data = {
            "swagger": "2.0",
            "basePath": "/",
            "info": {"version": "0.1", "title": "Test"},
            "paths": {
                "/test/": {
                    "get": {
                        "operationId": "get_test",
                        "responses": {
                            "200": {"schema": {"$ref": "<img src=x onerror=alert(1)>"}},
                        },
                        "x-bk-apigateway-resource": {
                            "isPublic": True,
                            "backend": {"type": "HTTP", "path": "/test/", "method": "get", "timeout": 30},
                        },
                    }
                }
            },
        }

        with pytest.raises(ValueError) as err:
            OpenAPIImportManager._validate_refs(data)

        assert "<img src=x onerror=alert(1)>" not in str(err.value)

    def test_xss_like_key_is_not_echoed_in_error_message(self):
        data = {
            "swagger": "2.0",
            "basePath": "/",
            "info": {"version": "0.1", "title": "Test"},
            "paths": {
                "/<img src=x onerror=alert(1)>/": {
                    "get": {
                        "operationId": "get_test",
                        "responses": {
                            "200": {"schema": {"$ref": "http://evil.com/schema.json#/definitions/User"}},
                        },
                        "x-bk-apigateway-resource": {
                            "isPublic": True,
                            "backend": {"type": "HTTP", "path": "/test/", "method": "get", "timeout": 30},
                        },
                    }
                }
            },
        }

        with pytest.raises(ValueError) as err:
            OpenAPIImportManager._validate_refs(data)

        assert "/<img src=x onerror=alert(1)>/" not in str(err.value)
        assert "http://evil.com/schema.json" not in str(err.value)

    def test_no_ref_passes(self):
        """Document with no $ref at all should pass validation."""
        data = {
            "swagger": "2.0",
            "basePath": "/",
            "info": {"version": "0.1", "title": "Test"},
            "paths": {
                "/test/": {
                    "get": {
                        "operationId": "get_test",
                        "responses": {"200": {"description": "success"}},
                        "x-bk-apigateway-resource": {
                            "isPublic": True,
                            "backend": {"type": "HTTP", "path": "/test/", "method": "get", "timeout": 30},
                        },
                    }
                }
            },
        }
        OpenAPIImportManager._validate_refs(data)

    def test_has_unsafe_refs(self):
        data = {
            "paths": {
                "/test/": {
                    "get": {
                        "responses": {
                            "200": {
                                "schema": {
                                    "$ref": "http://evil.com/schema.json#/definitions/User",
                                }
                            }
                        }
                    }
                }
            }
        }

        assert OpenAPIImportManager._has_unsafe_refs(data) is True

    def test_has_unsafe_refs_all_internal(self):
        data = {
            "paths": {
                "/test/": {
                    "get": {
                        "responses": {
                            "200": {
                                "schema": {
                                    "$ref": "#/definitions/User",
                                }
                            }
                        }
                    }
                }
            }
        }

        assert OpenAPIImportManager._has_unsafe_refs(data) is False
