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

import json
from datetime import timedelta
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from ddf import G
from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.urls import reverse
from django.utils.translation import override
from rest_framework.test import APIClient

from apigateway.apps.audit.constants import OpObjectTypeEnum, OpTypeEnum
from apigateway.apps.audit.models import AuditEventLog
from apigateway.apps.data_plane.models import DataPlane
from apigateway.apps.label.models import APILabel, ResourceLabel
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermission, MCPServerCategory, MCPServerExtend
from apigateway.apps.mcp_server.tasks import sync_mcp_server_after_release
from apigateway.apps.openapi.models import OpenAPIFileResourceSchemaVersion
from apigateway.apps.permission.constants import (
    OAUTH2_PERSONAL_CLIENT_APP_CODE,
    OAUTH2_PUBLIC_CLIENT_APP_CODE,
    GrantTypeEnum,
)
from apigateway.apps.permission.models import AppGatewayPermission, AppResourcePermission
from apigateway.biz.gateway import GatewayHandler
from apigateway.core.constants import (
    BackendKindEnum,
    GatewayKindEnum,
    GatewayStatusEnum,
    GatewayTypeEnum,
    PublishEventEnum,
    PublishEventNameTypeEnum,
    PublishEventStatusEnum,
    PublishSourceEnum,
    ResourceKindEnum,
    StageStatusEnum,
)
from apigateway.core.models import (
    Backend,
    BackendConfig,
    Gateway,
    GatewayRelatedApp,
    Proxy,
    PublishEvent,
    Release,
    ReleasedResource,
    ReleaseHistory,
    Resource,
    ResourceVersion,
    Stage,
)
from apigateway.service.gateway_jwt import GatewayJWTHandler
from apigateway.service.resource_version import make_resource_schema_version
from apigateway.tests.utils.testing import load_required_json, require_value
from apigateway.utils.time import now_datetime
from apigateway.utils.yaml import yaml_loads


@pytest.fixture()
def disable_app_permission(mocker):
    mocker.patch(
        "apigateway.apis.v2.permissions.OpenAPIV2GatewayRelatedAppPermission.has_permission",
        return_value=True,
    )


@pytest.mark.parametrize("size", [10 * 1024 * 1024 - 1, 10 * 1024 * 1024, 10 * 1024 * 1024 + 1])
@pytest.mark.parametrize("filename", ["docs.zip", "docs.tgz"])
@pytest.mark.parametrize(
    "language, expected_message",
    [("zh-hans", "文件大小不能超过 10MB。"), ("en", "File size cannot exceed 10MB.")],
)
def test_archive_upload_size_limit(
    request_view, fake_gateway, disable_app_permission, mocker, size, filename, language, expected_message
):
    parser = mocker.patch("apigateway.apis.v2.sync.views.ArchiveParser.parse", return_value=[])
    importer = mocker.patch("apigateway.apis.v2.sync.views.DocImporter.import_docs")

    with override(language):
        response = request_view(
            method="POST",
            view_name="openapi.v2.sync.resource_doc.import",
            path_params={"gateway_name": fake_gateway.name},
            gateway=fake_gateway,
            format="multipart",
            data={"file": SimpleUploadedFile(filename, b"x" * size)},
        )

    if size > 10 * 1024 * 1024:
        assert response.status_code == 400
        error = response.json()["error"]
        assert error["code"] == "INVALID_ARGUMENT"
        assert "file" in error["message"]
        assert expected_message in error["message"]
        parser.assert_not_called()
        importer.assert_not_called()
    else:
        assert response.status_code == 201
        parser.assert_called_once()
        importer.assert_called_once_with(docs=[])


@pytest.mark.xfail(
    strict=True,
    raises=IntegrityError,
    reason="Duplicate language/resource entries still cause a uniqueness error on first import (see #3680).",
)
def test_duplicate_archive_docs_do_not_cause_a_server_error(
    request_view, fake_gateway, disable_app_permission, caplog
):
    G(Resource, gateway=fake_gateway, name="orders")
    archive = BytesIO()
    with ZipFile(archive, "w") as bundle:
        bundle.writestr("en/orders.md", "First")
        bundle.writestr("en/sub/orders.md", "Second")

    response = request_view(
        method="POST",
        view_name="openapi.v2.sync.resource_doc.import",
        path_params={"gateway_name": fake_gateway.name},
        gateway=fake_gateway,
        format="multipart",
        data={"file": SimpleUploadedFile("docs.zip", archive.getvalue())},
    )
    # Only the known constraint violation is expected. Other server errors must fail.
    if response.status_code == 500:
        for record in caplog.records:
            if (
                record.exc_info
                and isinstance(error := record.exc_info[1], IntegrityError)
                and "UNIQUE constraint failed: support_resource_doc." in str(error)
            ):
                raise error
    assert response.status_code < 500, response.data


def _model_backend(name="openai-primary"):
    return {
        "name": name,
        "config": {
            "timeout": 300,
            "instances": [
                {
                    "name": "primary",
                    "provider": "openai",
                    "auth": {"header": {"Authorization": "Bearer secret"}},
                }
            ],
        },
    }


class TestSyncApi:
    def test_stage_sync_accepts_self_app_without_user_session(self, fake_gateway, settings):
        settings.BK_APP_CODE = "dashboard-app"
        settings.BK_APP_SECRET = "self-secret"
        G(GatewayRelatedApp, gateway=fake_gateway, bk_app_code=settings.BK_APP_CODE)

        client = APIClient(enforce_csrf_checks=True)
        response = client.post(
            reverse("openapi.v2.sync.gateway.stages.sync", kwargs={"gateway_name": fake_gateway.name}),
            data={
                "name": "bootstrap",
                "backends": [
                    {
                        "name": "default",
                        "config": {
                            "timeout": 30,
                            "loadbalance": "roundrobin",
                            "hosts": [{"host": "http://example.com"}],
                        },
                    }
                ],
            },
            format="json",
            HTTP_X_BKAPI_AUTHORIZATION=json.dumps(
                {"bk_app_code": settings.BK_APP_CODE, "bk_app_secret": settings.BK_APP_SECRET}
            ),
        )

        assert response.status_code == 200, response.json()
        assert isinstance(response.wsgi_request.user, AnonymousUser)
        assert Stage.objects.filter(gateway=fake_gateway, name="bootstrap").exists()

    @pytest.mark.parametrize("exact_first", [False, True], ids=["rename-first", "exact-first"])
    @pytest.mark.parametrize("delete", [False, True])
    @pytest.mark.parametrize("language", ["zh-hans", "en"])
    def test_resource_sync_rejects_path_parameter_rename_when_exact_path_is_claimed(
        self, request_view, fake_resource, fake_default_backend, disable_app_permission, exact_first, delete, language
    ):
        resource = fake_resource
        resource.name = "get_order"
        resource.method = "GET"
        resource.path = "/orders/{old_id}/"
        resource.save(update_fields=["name", "method", "path"])
        original_proxy = Proxy.objects.get(resource=resource).config

        entries = [("new_id", "get_order"), ("old_id", "other-order")]
        if exact_first:
            entries.reverse()
        content = {
            "openapi": "3.0.0",
            "info": {"title": "Orders", "version": "1.0.0"},
            "paths": {
                "/orders/{" + parameter + "}/": {
                    "get": {
                        "operationId": name,
                        "parameters": [
                            {"name": parameter, "in": "path", "required": True, "schema": {"type": "string"}},
                        ],
                        "responses": {"200": {"description": "OK"}},
                    },
                }
                for parameter, name in entries
            },
        }
        with override(language):
            response = request_view(
                method="POST",
                gateway=resource.gateway,
                view_name="openapi.v2.sync.gateway.resources.sync",
                path_params={"gateway_name": resource.gateway.name},
                data={"content": json.dumps(content), "delete": delete},
            )

        assert response.status_code == 400, response.json()
        error = response.json()["error"]["message"]
        assert "$.paths./orders/{new_id}/.get.operationId" in error
        assert "operationId=other-order" in error
        assert "GET /orders/{old_id}/" in error
        assert (
            "already matches the same existing resource" if language == "en" else "已匹配到同一个已有资源"
        ) in error
        saved = Resource.objects.get(gateway=resource.gateway)
        assert (saved.id, saved.name, saved.method, saved.path) == (
            resource.id,
            "get_order",
            "GET",
            "/orders/{old_id}/",
        )
        assert Proxy.objects.get(resource=saved).config == original_proxy

    @pytest.mark.parametrize("tags", [["a_bc"], ["a-bc", "a_bc"]])
    def test_resource_sync_preserves_unused_label_with_different_separator(
        self, request_view, fake_gateway, disable_app_permission, tags
    ):
        G(Backend, gateway=fake_gateway, name="default")
        old_label = G(APILabel, gateway=fake_gateway, name="a-bc")
        old_resource = G(Resource, gateway=fake_gateway)
        G(ResourceLabel, resource=old_resource, api_label=old_label)
        old_resource.delete()
        assert APILabel.objects.filter(id=old_label.id).exists()
        assert not ResourceLabel.objects.filter(api_label=old_label).exists()

        openapi = {
            "swagger": "2.0",
            "basePath": "/",
            "info": {"version": "0.2", "title": "API Gateway Swagger"},
            "paths": {
                "/users": {
                    "get": {
                        "operationId": "get_users",
                        "tags": tags,
                        "x-bk-apigateway-resource": {
                            "backend": {"name": "default", "type": "HTTP", "method": "get", "path": "/users"}
                        },
                    }
                }
            },
        }

        response = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.resources.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"content": json.dumps(openapi), "delete": True},
        )

        assert response.status_code == 200, response.json()
        resource = Resource.objects.get(gateway=fake_gateway, name="get_users")
        assert response.json()["data"]["added"] == [{"id": resource.id}]
        assert set(APILabel.objects.filter(gateway=fake_gateway).values_list("name", flat=True)) == {"a-bc", "a_bc"}
        assert APILabel.objects.get(gateway=fake_gateway, name="a-bc").id == old_label.id
        assert set(ResourceLabel.objects.filter(resource=resource).values_list("api_label__name", flat=True)) == set(
            tags
        )

    def test_resource_sync_updates_and_resets_oauth2_client_settings(
        self, request_view, fake_gateway, disable_app_permission
    ):
        backend = G(Backend, gateway=fake_gateway, name="default")
        resource_extension = {
            "backend": {
                "name": backend.name,
                "type": "HTTP",
                "method": "get",
                "path": "/backend/users",
                "timeout": 30,
            },
            "authConfig": {
                "userVerifiedRequired": True,
                "oauth2PublicClientEnabled": True,
                "oauth2PersonalClientEnabled": False,
            },
        }
        openapi = {
            "swagger": "2.0",
            "basePath": "/",
            "info": {"version": "0.1", "title": "API Gateway Swagger"},
            "paths": {
                "/users": {
                    "get": {
                        "operationId": "get_users",
                        "x-bk-apigateway-resource": resource_extension,
                    }
                }
            },
        }

        response = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.resources.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"content": json.dumps(openapi), "delete": False},
        )

        assert response.status_code == 200, response.json()
        resource = Resource.objects.get(gateway=fake_gateway, name="get_users")
        assert resource.oauth2_public_client_enabled is True
        assert resource.oauth2_personal_client_enabled is False

        resource_extension["authConfig"] = {
            "userVerifiedRequired": True,
            "oauth2PublicClientEnabled": False,
            "oauth2PersonalClientEnabled": True,
        }
        response = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.resources.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"content": json.dumps(openapi), "delete": False},
        )

        assert response.status_code == 200, response.json()
        resource.refresh_from_db()
        assert resource.oauth2_public_client_enabled is False
        assert resource.oauth2_personal_client_enabled is True

        resource_extension.pop("authConfig")
        response = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.resources.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"content": json.dumps(openapi), "delete": False},
        )

        assert response.status_code == 200, response.json()
        resource.refresh_from_db()
        assert resource.oauth2_public_client_enabled is False
        assert resource.oauth2_personal_client_enabled is False

    def test_resource_sync_ai_resource(self, request_view, fake_gateway, disable_app_permission):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        backend = G(Backend, gateway=fake_gateway, name="openai-primary", kind=BackendKindEnum.AI.value)
        content = json.dumps(
            {
                "swagger": "2.0",
                "basePath": "/",
                "info": {"version": "0.1", "title": "AI Gateway"},
                "schemes": ["http"],
                "paths": {
                    "/chat": {
                        "post": {
                            "operationId": "chat",
                            "x-bk-apigateway-resource": {
                                "kind": "ai",
                                "backend": {"name": backend.name},
                            },
                        }
                    }
                },
            }
        )

        response = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.resources.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"content": content, "delete": False},
        )

        assert response.status_code == 200, response.json()
        resource = Resource.objects.get(gateway=fake_gateway, name="chat")
        assert resource.kind == ResourceKindEnum.AI.value
        assert Proxy.objects.get(resource=resource).config == {}

    def test_resource_sync_standard_and_ai_resources(self, request_view, fake_gateway, disable_app_permission):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        standard_backend = G(Backend, gateway=fake_gateway, name="default", kind=BackendKindEnum.STANDARD.value)
        ai_backend = G(Backend, gateway=fake_gateway, name="openai-primary", kind=BackendKindEnum.AI.value)
        content = json.dumps(
            {
                "swagger": "2.0",
                "basePath": "/",
                "info": {"version": "0.1", "title": "AI Gateway"},
                "schemes": ["http"],
                "paths": {
                    "/users": {
                        "get": {
                            "operationId": "get_users",
                            "x-bk-apigateway-resource": {
                                "kind": "standard",
                                "backend": {
                                    "name": standard_backend.name,
                                    "method": "get",
                                    "path": "/backend/users",
                                    "timeout": 30,
                                },
                            },
                        }
                    },
                    "/chat": {
                        "post": {
                            "operationId": "chat",
                            "x-bk-apigateway-resource": {
                                "kind": "ai",
                                "backend": {"name": ai_backend.name},
                            },
                        }
                    },
                },
            }
        )

        response = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.resources.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"content": content, "delete": False},
        )

        assert response.status_code == 200, response.json()
        standard_resource = Resource.objects.get(gateway=fake_gateway, name="get_users")
        ai_resource = Resource.objects.get(gateway=fake_gateway, name="chat")
        assert standard_resource.kind == ResourceKindEnum.STANDARD.value
        assert Proxy.objects.get(resource=standard_resource).backend == standard_backend
        assert ai_resource.kind == ResourceKindEnum.AI.value
        assert Proxy.objects.get(resource=ai_resource).backend == ai_backend
        assert Proxy.objects.get(resource=ai_resource).config == {}

    @pytest.mark.parametrize(
        "resource_extension",
        [
            {
                "kind": "ai",
                "backend": {"name": "default"},
            },
            {
                "kind": "standard",
                "backend": {"name": "openai-primary", "method": "get", "path": "/backend/users"},
            },
        ],
    )
    def test_resource_sync_rejects_invalid_ai_resource_backend_contract(
        self,
        request_view,
        fake_gateway,
        disable_app_permission,
        resource_extension,
    ):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        G(Backend, gateway=fake_gateway, name="default", kind=BackendKindEnum.STANDARD.value)
        G(Backend, gateway=fake_gateway, name="openai-primary", kind=BackendKindEnum.AI.value)
        content = json.dumps(
            {
                "swagger": "2.0",
                "basePath": "/",
                "info": {"version": "0.1", "title": "AI Gateway"},
                "schemes": ["http"],
                "paths": {
                    "/chat": {
                        "post": {
                            "operationId": "chat",
                            "x-bk-apigateway-resource": resource_extension,
                        }
                    }
                },
            }
        )

        response = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.resources.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"content": content, "delete": False},
        )

        assert response.status_code == 400
        assert not Resource.objects.filter(gateway=fake_gateway, name="chat").exists()

    @pytest.mark.parametrize("with_backup", [False, True])
    def test_stage_sync_ai_gateway_with_ai_backends_only(
        self, request_view, fake_gateway, disable_app_permission, with_backup
    ):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()

        model_backend = _model_backend()
        if with_backup:
            model_backend["config"]["instances"].append(
                {
                    "name": "backup",
                    "priority": 0,
                    "provider": "openai",
                    "auth": {"header": {"Authorization": "Bearer backup-secret"}},
                }
            )
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"name": "prod", "description": "desc", "vars": {}, "ai_backends": [model_backend]},
        )

        assert resp.status_code == 200, resp.json()
        backend = Backend.objects.get(gateway=fake_gateway, name="openai-primary")
        assert backend.kind == BackendKindEnum.AI.value
        backend_config = BackendConfig.objects.get(backend=backend, stage__name="prod")
        primary = next(item for item in backend_config.config["instances"] if item["name"] == "primary")
        assert primary["auth"]["header"]["Authorization"] == "Bearer secret"
        assert primary["weight"] == (1 if with_backup else 0)
        assert "options" not in backend_config.config["instances"][0]

        if with_backup:
            assert backend_config.config["fallback_strategy"] == ["http_429", "http_5xx"]
            model_backend["config"]["instances"].pop()
            updated = request_view(
                method="POST",
                gateway=fake_gateway,
                view_name="openapi.v2.sync.gateway.stages.sync",
                path_params={"gateway_name": fake_gateway.name},
                data={"name": "prod", "description": "desc", "vars": {}, "ai_backends": [model_backend]},
            )
            assert updated.status_code == 200, updated.json()
            backend_config.refresh_from_db()
            assert len(backend_config.config["instances"]) == 1

    def test_stage_sync_normal_gateway_rejects_ai_backends(self, request_view, fake_gateway, disable_app_permission):
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={
                "name": "prod",
                "description": "desc",
                "vars": {},
                "backends": [
                    {
                        "name": "default",
                        "config": {
                            "timeout": 30,
                            "loadbalance": "roundrobin",
                            "hosts": [{"host": "http://example.com"}],
                        },
                    }
                ],
                "ai_backends": [_model_backend()],
            },
        )

        assert resp.status_code == 400
        assert not Stage.objects.filter(gateway=fake_gateway, name="prod").exists()

    def test_stage_sync_ai_gateway_omitted_ai_backends_remain_unchanged(
        self, request_view, fake_gateway, disable_app_permission
    ):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        initial = {
            "name": "prod",
            "description": "desc",
            "vars": {},
            "ai_backends": [_model_backend()],
        }
        first = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data=initial,
        )
        assert first.status_code == 200, first.json()
        model_config = BackendConfig.objects.get(backend__name="openai-primary", stage__name="prod")
        stored_config = model_config.config

        second = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={
                "name": "prod",
                "description": "updated",
                "vars": {},
                "backends": [
                    {
                        "name": "service1",
                        "config": {
                            "timeout": 30,
                            "loadbalance": "roundrobin",
                            "hosts": [{"host": "http://example.com"}],
                        },
                    }
                ],
            },
        )

        assert second.status_code == 200, second.json()
        model_config.refresh_from_db()
        assert model_config.config == stored_config

    def test_stage_sync_ai_backend_treats_masked_value_as_plaintext_and_masks_audit(
        self, request_view, fake_gateway, fake_admin_user, disable_app_permission
    ):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        initial = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={
                "name": "prod",
                "description": "desc",
                "vars": {},
                "ai_backends": [_model_backend()],
            },
            user=fake_admin_user,
        )
        assert initial.status_code == 200, initial.json()
        model_backend = _model_backend()
        model_backend["config"]["instances"][0]["auth"]["header"]["Authorization"] = "xx****yy"
        model_backend["config"]["instances"][0]["options"] = {"model": "gpt-4o-mini"}

        updated = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={
                "name": "prod",
                "description": "desc",
                "vars": {},
                "ai_backends": [model_backend],
            },
            user=fake_admin_user,
        )

        assert updated.status_code == 200, updated.json()
        backend_config = BackendConfig.objects.get(backend__name="openai-primary", stage__name="prod")
        assert backend_config.config["instances"][0]["auth"]["header"]["Authorization"] == "xx****yy"
        audit_log = AuditEventLog.objects.get(
            op_object_type=OpObjectTypeEnum.STAGE_BACKEND.value,
            comment="OpenAPI 同步更新环境后端配置",
        )
        assert "Be****et" in require_value(audit_log.data_before)
        assert "xx****yy" in require_value(audit_log.data_after)
        assert "Bearer secret" not in require_value(audit_log.data_before)
        assert "Bearer secret" not in require_value(audit_log.data_after)

    def test_stage_sync_ai_backend_records_secret_change_with_same_mask(
        self, request_view, fake_gateway, fake_admin_user, disable_app_permission
    ):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        initial = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"name": "prod", "description": "desc", "vars": {}, "ai_backends": [_model_backend()]},
            user=fake_admin_user,
        )
        assert initial.status_code == 200, initial.json()
        model_backend = _model_backend()
        model_backend["config"]["instances"][0]["auth"]["header"]["Authorization"] = "Bearer closet"

        updated = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"name": "prod", "description": "desc", "vars": {}, "ai_backends": [model_backend]},
            user=fake_admin_user,
        )

        assert updated.status_code == 200, updated.json()
        audit_log = AuditEventLog.objects.get(
            op_object_type=OpObjectTypeEnum.STAGE_BACKEND.value,
            comment="OpenAPI 同步更新环境后端配置",
        )
        assert "Be****et" in require_value(audit_log.data_before)
        assert "Be****et" in require_value(audit_log.data_after)
        assert "Bearer secret" not in require_value(audit_log.data_before)
        assert "Bearer closet" not in require_value(audit_log.data_after)

    def test_stage_sync_ai_gateway_rejects_empty_ai_backends(self, request_view, fake_gateway, disable_app_permission):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()

        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"name": "prod", "description": "desc", "vars": {}, "ai_backends": []},
        )

        assert resp.status_code == 400
        assert not Stage.objects.filter(gateway=fake_gateway, name="prod").exists()

    def test_stage_sync_rolls_back_standard_backend_when_model_backend_name_conflicts(
        self, request_view, fake_gateway, disable_app_permission
    ):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        name = "shared-name"

        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={
                "name": "prod",
                "description": "desc",
                "vars": {},
                "backends": [
                    {
                        "name": name,
                        "config": {
                            "timeout": 30,
                            "loadbalance": "roundrobin",
                            "hosts": [{"host": "http://example.com"}],
                        },
                    }
                ],
                "ai_backends": [_model_backend(name)],
            },
        )

        assert resp.status_code == 400
        assert not Stage.objects.filter(gateway=fake_gateway, name="prod").exists()
        assert not Backend.objects.filter(gateway=fake_gateway, name=name).exists()

    def test_gateway_sync_creates_ai_gateway(
        self, mocker, request_view, unique_gateway_name, disable_app_permission, default_data_plane
    ):
        gateway_name = f"bkai-{unique_gateway_name}"
        response = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.sync",
            path_params={"gateway_name": gateway_name},
            data={"kind": "ai"},
            app=mocker.MagicMock(app_code="foo"),
        )

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["kind"] == "ai"
        assert Gateway.objects.get(name=gateway_name).kind == GatewayKindEnum.AI.value

    @pytest.mark.parametrize(
        ("data", "expected"),
        [
            ({}, True),
            ({"oauth2_app_enabled": True}, True),
            ({"oauth2_app_enabled": False}, False),
        ],
    )
    def test_gateway_sync_creates_gateway_with_oauth2_app_enabled(
        self, mocker, request_view, unique_gateway_name, disable_app_permission, default_data_plane, data, expected
    ):
        response = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.sync",
            path_params={"gateway_name": unique_gateway_name},
            data=data,
            app=mocker.MagicMock(app_code="foo"),
        )

        assert response.status_code == 200, response.json()
        assert Gateway.objects.get(name=unique_gateway_name).oauth2_app_enabled is expected

    @pytest.mark.parametrize(
        ("data", "expected"),
        [
            # 未传时保留管理员在页面上关闭的开关
            ({"description": "updated"}, False),
            ({"oauth2_app_enabled": True}, True),
            ({"oauth2_app_enabled": False}, False),
        ],
    )
    def test_gateway_sync_updates_oauth2_app_enabled_only_when_provided(
        self,
        mocker,
        request_view,
        fake_gateway,
        unique_gateway_name,
        disable_app_permission,
        default_data_plane,
        data,
        expected,
    ):
        fake_gateway.name = unique_gateway_name
        fake_gateway.oauth2_app_enabled = False
        fake_gateway.save(update_fields=["name", "oauth2_app_enabled"])
        GatewayHandler.save_auth_config(fake_gateway.id, user_auth_type="default")

        response = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.sync",
            path_params={"gateway_name": fake_gateway.name},
            data=data,
            gateway=fake_gateway,
            app=mocker.MagicMock(app_code="foo"),
        )

        assert response.status_code == 200, response.json()
        fake_gateway.refresh_from_db()
        assert fake_gateway.oauth2_app_enabled is expected

    @pytest.mark.parametrize(
        ("data", "expected_is_official", "expected_api_type"),
        [
            ({"api_type": 1}, True, 1),
            ({"is_official": True}, True, 1),
            ({"is_official": False}, False, 10),
            ({"api_type": 10, "is_official": True}, True, 1),
            ({"api_type": 1, "is_official": False}, False, 10),
        ],
    )
    def test_gateway_syncs_is_official_and_auth_api_type(
        self,
        mocker,
        request_view,
        unique_gateway_name,
        disable_app_permission,
        default_data_plane,
        data,
        expected_is_official,
        expected_api_type,
    ):
        gateway_name = f"bk-{unique_gateway_name}" if expected_is_official else unique_gateway_name
        response = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.sync",
            path_params={"gateway_name": gateway_name},
            data=data,
            app=mocker.MagicMock(app_code="foo"),
        )

        assert response.status_code == 200, response.json()
        gateway = Gateway.objects.get(name=gateway_name)
        assert gateway.is_official is expected_is_official
        assert response.json()["data"]["is_official"] is expected_is_official
        assert GatewayHandler.get_gateway_auth_config(gateway.id)["api_type"] == expected_api_type

    def test_gateway_sync_preserves_super_official_type_without_new_field(
        self,
        mocker,
        request_view,
        fake_gateway,
        disable_app_permission,
        default_data_plane,
    ):
        fake_gateway.name = "bk-test"
        fake_gateway.is_official = True
        fake_gateway.save(update_fields=["name", "is_official"])
        GatewayHandler.save_auth_config(
            fake_gateway.id, user_auth_type="default", api_type=GatewayTypeEnum.SUPER_OFFICIAL_API
        )

        response = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"description": "updated"},
            gateway=fake_gateway,
            app=mocker.MagicMock(app_code="foo"),
        )

        assert response.status_code == 200, response.json()
        fake_gateway.refresh_from_db()
        assert fake_gateway.is_official is True
        assert response.json()["data"]["is_official"] is True
        assert GatewayHandler.get_gateway_auth_config(fake_gateway.id)["api_type"] == 0

    @pytest.mark.parametrize("is_official", [True, False])
    def test_gateway_sync_preserves_super_official_type_with_new_field(
        self,
        mocker,
        request_view,
        fake_gateway,
        disable_app_permission,
        default_data_plane,
        is_official,
    ):
        fake_gateway.name = "bk-test"
        fake_gateway.is_official = True
        fake_gateway.save(update_fields=["name", "is_official"])
        GatewayHandler.save_auth_config(
            fake_gateway.id, user_auth_type="default", api_type=GatewayTypeEnum.SUPER_OFFICIAL_API
        )

        response = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"is_official": is_official, "description": "updated"},
            gateway=fake_gateway,
            app=mocker.MagicMock(app_code="foo"),
        )

        assert response.status_code == 200, response.json()
        assert response.json()["data"]["is_official"] is True
        fake_gateway.refresh_from_db()
        assert fake_gateway.is_official is True
        assert fake_gateway.description == "updated"
        assert GatewayHandler.get_gateway_auth_config(fake_gateway.id)["api_type"] == 0

    def test_gateway_sync_ai_gateway_rejects_older_default_data_plane(
        self, mocker, request_view, unique_gateway_name, disable_app_permission, default_data_plane
    ):
        gateway_name = f"bkai-{unique_gateway_name}"
        DataPlane.objects.filter(id=default_data_plane.id).update(apisix_version="3.13")

        response = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.sync",
            path_params={"gateway_name": gateway_name},
            data={"kind": "ai"},
            app=mocker.MagicMock(app_code="foo"),
        )

        assert response.status_code == 400
        assert "APISIX 3.16 or later" in response.json()["error"]["message"]
        assert not Gateway.objects.filter(name=gateway_name).exists()

    def test_gateway_sync_creates_bkaidev_prefixed_ai_gateway(
        self, mocker, request_view, disable_app_permission, default_data_plane
    ):
        response = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.sync",
            path_params={"gateway_name": "bkaidev-demo"},
            data={"kind": "ai"},
            app=mocker.MagicMock(app_code="foo"),
        )

        assert response.status_code == 200
        assert Gateway.objects.get(name="bkaidev-demo").kind == GatewayKindEnum.AI.value

    def test_gateway_sync_ignores_kind_when_updating(
        self, mocker, request_view, fake_gateway, disable_app_permission, default_data_plane
    ):
        fake_gateway.name = "update-ai-kind"
        fake_gateway.save()
        GatewayHandler.save_auth_config(fake_gateway.id, user_auth_type="default")
        response = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={"kind": "ai"},
            gateway=fake_gateway,
            app=mocker.MagicMock(app_code="foo"),
        )

        assert response.status_code == 200, response.json()
        fake_gateway.refresh_from_db()
        assert fake_gateway.kind == GatewayKindEnum.NORMAL.value

    def test_gateway_public_key_retrieve_from_dashboard_backend(
        self, settings, request_view, fake_gateway, disable_app_permission
    ):
        settings.JWT_ISSUER = "foo"
        jwt = GatewayJWTHandler.create_jwt(fake_gateway)

        resp = request_view(
            method="GET",
            view_name="openapi.v2.sync.gateway.public_key.retrieve",
            path_params={"gateway_name": fake_gateway.name},
            gateway=fake_gateway,
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == {
            "issuer": "foo",
            "public_key": jwt.public_key,
        }

    def test_gateway_related_apps_add_records_related_app_codes_before_and_after(
        self, mocker, request_view, fake_admin_user, fake_gateway, disable_app_permission
    ):
        G(GatewayRelatedApp, gateway=fake_gateway, bk_app_code="app1")
        mocker.patch(
            "apigateway.apis.v2.sync.views.get_app_tenant_info", return_value=("single", fake_gateway.tenant_id)
        )
        record_gateway_op_success = mocker.patch("apigateway.apis.v2.sync.views.Auditor.record_gateway_op_success")

        resp = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.add_related_apps",
            path_params={"gateway_name": fake_gateway.name},
            data={"related_app_codes": ["app1", "app2"]},
            gateway=fake_gateway,
            user=fake_admin_user,
        )

        assert resp.status_code == 201
        record_gateway_op_success.assert_called_once()
        assert record_gateway_op_success.call_args.kwargs["data_before"] == {"related_app_codes": ["app1"]}
        assert sorted(record_gateway_op_success.call_args.kwargs["data_after"]["related_app_codes"]) == [
            "app1",
            "app2",
        ]

    @pytest.mark.parametrize(
        "gray_stage, expected_count",
        [
            ("start", 2),
            ("done", 1),
            ("not_start", 1),
        ],
    )
    def test_gateway_sync_with_empty_data_planes_use_sync_rule_for_te_bp_gateway(
        self,
        mocker,
        request_view,
        fake_gateway,
        disable_app_permission,
        default_data_plane,
        gray_stage,
        expected_count,
    ):
        settings.EDITION = "te"
        settings.BK_PLUGINS_DATA_PLANE_NAME = "bp"
        settings.BK_PLUGINS_DATA_PLANE_GRAY_STAGE = gray_stage
        bp_data_plane = G(DataPlane, name="bp")
        mock_saver_cls = mocker.patch("apigateway.biz.gateway.gateway.GatewaySaver")
        mock_saver_cls.return_value.save.return_value = fake_gateway

        gateway_name = "bp-sync-gateway"
        resp = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.sync",
            path_params={"gateway_name": gateway_name},
            data={
                "description": "desc",
                "is_public": True,
                "allow_delete_sensitive_params": False,
            },
            app=mocker.MagicMock(app_code="foo"),
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result.get("error") is None
        data_plane_ids = mock_saver_cls.call_args.kwargs["data_plane_ids"]
        assert len(data_plane_ids) == expected_count
        if gray_stage == "done":
            assert set(data_plane_ids) == {bp_data_plane.id}
        elif gray_stage == "start":
            assert set(data_plane_ids) == {default_data_plane.id, bp_data_plane.id}
        else:
            assert set(data_plane_ids) == {default_data_plane.id}

    def test_stage_sync_does_not_create_empty_config_for_omitted_backend(
        self, request_view, fake_gateway, disable_app_permission
    ):
        fake_gateway.name = "test-stage-sync"
        fake_gateway.save()
        omitted_backend = G(Backend, gateway=fake_gateway, name="service2")

        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={
                "name": "prod",
                "description": "desc",
                "vars": {},
                "backends": [
                    {
                        "name": "service1",
                        "config": {
                            "timeout": 60,
                            "loadbalance": "roundrobin",
                            "hosts": [{"host": "http://www.a.com"}],
                        },
                    }
                ],
            },
        )

        assert resp.status_code == 200
        stage = Stage.objects.get(gateway=fake_gateway, name="prod")
        assert resp.json()["data"] == {"id": stage.id, "name": stage.name}
        assert not BackendConfig.objects.filter(backend=omitted_backend, stage__name="prod").exists()

    def test_stage_sync_with_empty_backends_returns_error(self, request_view, fake_gateway, disable_app_permission):
        fake_gateway.name = "test-stage-sync-empty-backends"
        fake_gateway.save()

        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={
                "name": "prod",
                "description": "desc",
                "vars": {},
                "backends": [],
            },
        )

        assert resp.status_code == 400
        assert "backends" in str(resp.json()["error"])

    def test_stage_sync_records_stage_backend_audit(
        self, request_view, fake_admin_user, fake_gateway, fake_stage, fake_backend, disable_app_permission
    ):
        fake_gateway.name = "test-stage-sync-stage-backend-audit"
        fake_gateway.save()
        fake_stage.name = "prod"
        fake_stage.save()
        fake_backend.name = "default"
        fake_backend.save()
        backend_config = BackendConfig.objects.get(gateway=fake_gateway, stage=fake_stage, backend=fake_backend)
        data_before = backend_config.config

        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.sync",
            path_params={"gateway_name": fake_gateway.name},
            data={
                "name": fake_stage.name,
                "description": "desc",
                "vars": {},
                "backends": [
                    {
                        "name": fake_backend.name,
                        "config": {
                            "timeout": 60,
                            "loadbalance": "roundrobin",
                            "hosts": [{"host": "http://new.example.com"}],
                        },
                    }
                ],
            },
            user=fake_admin_user,
        )

        assert resp.status_code == 200
        audit_log = AuditEventLog.objects.get(
            op_object_type=OpObjectTypeEnum.STAGE_BACKEND.value,
            comment="OpenAPI 同步更新环境后端配置",
        )
        assert audit_log.username == "admin"
        assert audit_log.op_type == OpTypeEnum.MODIFY.value
        assert audit_log.op_object == "prod:default"
        assert audit_log.op_object_id == str(backend_config.id)
        assert load_required_json(audit_log.data_before) == data_before
        assert load_required_json(audit_log.data_after) == {
            "type": "node",
            "timeout": 60,
            "loadbalance": "roundrobin",
            "hosts": [{"scheme": "http", "host": "new.example.com", "weight": 100}],
        }

    def test_resource_version_create_returns_created_info(
        self, mocker, request_view, fake_gateway, fake_admin_user, disable_app_permission
    ):
        resource_version = mocker.Mock(id=123, version="1.1.0")
        create_resource_version_with_artifacts = mocker.patch(
            "apigateway.apis.v2.sync.views.ResourceVersionArtifactHandler.create_resource_version_with_artifacts",
            return_value=resource_version,
        )

        resp = request_view(
            method="POST",
            view_name="openapi.v2.sync.resource_versions.list_create",
            gateway=fake_gateway,
            path_params={"gateway_name": fake_gateway.name},
            data={"version": "1.1.0", "comment": "release comment"},
            user=fake_admin_user,
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == {"id": 123, "version": "1.1.0"}
        create_resource_version_with_artifacts.assert_called_once()

    def test_sdk_generate_returns_result_array(
        self, mocker, request_view, fake_gateway, fake_admin_user, disable_app_permission
    ):
        resource_version = G(ResourceVersion, gateway=fake_gateway, version="1.0.0", _data="[]")
        results = [{"name": "python-sdk", "version": "1.0.0", "url": "https://example.com/python-sdk.tgz"}]
        mocker.patch(
            "apigateway.apis.v2.sync.views.generate_sdks_for_resource_version",
            return_value=results,
        )

        resp = request_view(
            method="POST",
            view_name="openapi.v2.sync.sdk.generate",
            gateway=fake_gateway,
            path_params={"gateway_name": fake_gateway.name},
            data={"resource_version": resource_version.version, "languages": ["python"], "version": "1.0.0"},
            user=fake_admin_user,
        )

        assert resp.status_code == 201
        assert resp.json()["data"] == results

    def test_resource_version_lookup_by_ids_and_versions(
        self, request_view, fake_gateway, fake_admin_user, disable_app_permission
    ):
        matched = G(ResourceVersion, gateway=fake_gateway, version="1.0.0", _data="[]")
        unmatched_version = G(ResourceVersion, gateway=fake_gateway, version="2.0.0", _data="[]")
        another_gateway = G(Gateway)
        another_gateway_version = G(ResourceVersion, gateway=another_gateway, version="1.0.0", _data="[]")

        resp = request_view(
            method="GET",
            view_name="openapi.v2.sync.resource_versions.lookup",
            gateway=fake_gateway,
            path_params={"gateway_name": fake_gateway.name},
            data={
                "ids": f"{matched.id},{unmatched_version.id},{another_gateway_version.id}",
                "versions": "1.0.0,3.0.0",
            },
            user=fake_admin_user,
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == [{"id": matched.id, "version": matched.version, "comment": matched.comment}]

    def test_resource_version_lookup_rejects_missing_ids_and_versions(
        self, request_view, fake_gateway, fake_admin_user, disable_app_permission
    ):
        resp = request_view(
            method="GET",
            view_name="openapi.v2.sync.resource_versions.lookup",
            gateway=fake_gateway,
            path_params={"gateway_name": fake_gateway.name},
            user=fake_admin_user,
        )

        assert resp.status_code == 400

    def test_resource_version_list_keeps_version_filter(
        self, request_view, fake_gateway, fake_admin_user, disable_app_permission
    ):
        matched = G(ResourceVersion, gateway=fake_gateway, version="1.0.0", comment="matched", _data="[]")
        G(ResourceVersion, gateway=fake_gateway, version="2.0.0", comment="unmatched", _data="[]")

        resp = request_view(
            method="GET",
            view_name="openapi.v2.sync.resource_versions.list_create",
            gateway=fake_gateway,
            path_params={"gateway_name": fake_gateway.name},
            data={"version": matched.version},
            user=fake_admin_user,
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == {
            "count": 1,
            "results": [{"version": matched.version, "comment": matched.comment}],
        }

    def test_resource_version_list_returns_stable_paginated_response(
        self, request_view, fake_gateway, fake_admin_user, disable_app_permission
    ):
        first = G(ResourceVersion, gateway=fake_gateway, version="1.0.0", comment="first", _data="[]")
        second = G(ResourceVersion, gateway=fake_gateway, version="2.0.0", comment="second", _data="[]")

        resp = request_view(
            method="GET",
            view_name="openapi.v2.sync.resource_versions.list_create",
            gateway=fake_gateway,
            path_params={"gateway_name": fake_gateway.name},
            data={"limit": 1, "offset": 1},
            user=fake_admin_user,
        )

        assert resp.status_code == 200
        assert resp.json()["data"] == {
            "count": 2,
            "results": [{"version": second.version, "comment": second.comment}],
        }
        assert first.id < second.id

    def test_resource_version_create_with_ai_resource(
        self, request_view, fake_gateway, fake_backend, fake_resource, fake_admin_user, disable_app_permission
    ):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        fake_backend.kind = BackendKindEnum.AI.value
        fake_backend.save()
        fake_resource.kind = ResourceKindEnum.AI.value
        fake_resource.method = "POST"
        fake_resource.match_subpath = False
        fake_resource.enable_websocket = False
        fake_resource.save()
        proxy = Proxy.objects.get(resource=fake_resource)
        Proxy.objects.filter(id=proxy.id).update(_config="{}")

        resp = request_view(
            method="POST",
            view_name="openapi.v2.sync.resource_versions.list_create",
            gateway=fake_gateway,
            path_params={"gateway_name": fake_gateway.name},
            data={"version": "1.2.0", "comment": "AI resource version"},
            user=fake_admin_user,
        )

        assert resp.status_code == 200
        resource_version = ResourceVersion.objects.get(gateway=fake_gateway, version="1.2.0")
        resource = resource_version.data[0]
        assert resource["kind"] == ResourceKindEnum.AI.value
        assert resource["proxy"]["backend_id"] == fake_backend.id
        assert json.loads(resource["proxy"]["config"]) == {}
        artifact = OpenAPIFileResourceSchemaVersion.objects.get(resource_version=resource_version)
        operation = yaml_loads(artifact.schema)["paths"][fake_resource.path]["post"]
        assert operation["x-bk-apigateway-resource"]["kind"] == ResourceKindEnum.AI.value

    def test_resource_version_release_preserves_stage_id_order(
        self, faker, mocker, request_view, fake_admin_user, fake_gateway, disable_app_permission
    ):
        resource_version = G(ResourceVersion, gateway=fake_gateway)
        stage_1 = G(Stage, gateway=fake_gateway)
        stage_2 = G(Stage, gateway=fake_gateway)
        release_to_stages = mocker.patch("apigateway.apis.v2.sync.views.ReleaseHandler.release_to_stages")
        release_to_stages.return_value = (True, "")
        mocker.patch(
            "apigateway.apis.v2.sync.serializers.ReleaseInputSLZ.validate",
            return_value={
                "gateway": fake_gateway,
                "stage_ids": [stage_2.id, stage_1.id],
                "resource_version_id": resource_version.id,
                "comment": "",
            },
        )
        mocker.patch(
            "apigateway.apis.v2.sync.views.ResourceVersion.objects.get_object_fields",
            return_value={
                "id": faker.pyint(),
                "name": faker.pystr(),
                "title": faker.pystr(),
                "version": faker.pystr(),
            },
        )

        resp = request_view(
            method="POST",
            view_name="openapi.v2.sync.resource_version.release",
            gateway=fake_gateway,
            path_params={"gateway_name": fake_gateway.name},
            data={"stage_name": ["prod"], "resource_version_name": "test"},
            user=fake_admin_user,
        )

        assert resp.status_code == 200
        release_to_stages.assert_called_once()
        assert release_to_stages.call_args.kwargs["stage_ids"] == [stage_2.id, stage_1.id]

    def test_gateway_sync_with_nonexistent_data_planes_returns_error(
        self, mocker, request_view, unique_gateway_name, disable_app_permission, default_data_plane
    ):
        resp = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.sync",
            path_params={"gateway_name": unique_gateway_name},
            data={
                "description": "desc",
                "is_public": True,
                "data_planes": ["not-exists", "default"],
            },
            app=mocker.MagicMock(app_code="foo"),
        )
        result = resp.json()

        assert resp.status_code == 400
        assert "not-exists" in str(result["error"])

    def test_mcp_server_sync_without_release(
        self, request_view, fake_gateway, fake_stage, fake_resource, disable_app_permission
    ):
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        data = {
            "mcp_servers": [
                {
                    "labels": ["tag1", "tag2"],
                    "name": "server1",
                    "resource_names": [fake_resource.name],
                    "is_public": True,
                    "description": "description",
                    "target_app_codes": ["app1", "app2"],
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 404

    @pytest.mark.parametrize(
        ("publish_state", "expected_status"),
        [
            ("publishing", 200),
            ("awaiting_activation", 200),
            ("unknown_stage_updated_time", 200),
            ("awaiting_version_switch", 200),
            ("publish_failed", 400),
            ("stage_disabled", 400),
            ("stage_changed_since_publish", 400),
            ("stale_publish", 400),
            ("stale_version_switch", 400),
        ],
    )
    def test_mcp_server_sync_during_stage_activation(
        self,
        request_view,
        mocker,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
        publish_state,
        expected_status,
    ):
        fake_gateway.name = "test"
        fake_gateway.save()
        fake_stage.name = "test"
        fake_stage.status = StageStatusEnum.INACTIVE.value
        fake_stage.save()
        resource_version = fake_release_v2.resource_version
        make_resource_schema_version(resource_version)
        if publish_state in {"awaiting_version_switch", "stale_version_switch"}:
            fake_stage.status = StageStatusEnum.ACTIVE.value
            fake_stage.save()
            previous = ResourceVersion.objects.create(
                gateway=fake_gateway,
                version="0.1.0",
                schema_version=resource_version.schema_version,
                data=resource_version.data,
            )
            make_resource_schema_version(previous)
            Release.objects.filter(pk=fake_release_v2.pk).update(resource_version=previous)
        history = ReleaseHistory.objects.create(
            gateway=fake_gateway,
            stage=fake_stage,
            resource_version=resource_version,
            source=(
                PublishSourceEnum.STAGE_DISABLE.value
                if publish_state == "stage_disabled"
                else PublishSourceEnum.VERSION_PUBLISH.value
            ),
        )
        assert history.created_time is not None
        if publish_state == "unknown_stage_updated_time":
            Stage.objects.filter(pk=fake_stage.pk).update(updated_time=None)
        elif publish_state == "stage_changed_since_publish":
            Stage.objects.filter(pk=fake_stage.pk).update(updated_time=history.created_time + timedelta(seconds=1))
        elif publish_state in {"stale_publish", "stale_version_switch"}:
            ReleaseHistory.objects.filter(pk=history.pk).update(created_time=history.created_time - timedelta(hours=1))
            Stage.objects.filter(pk=fake_stage.pk).update(updated_time=fake_stage.updated_time - timedelta(hours=2))
        PublishEvent.objects.create(
            gateway=fake_gateway,
            stage=fake_stage,
            publish=history,
            name=PublishEventEnum.LOAD_CONFIGURATION.value,
            step=PublishEventNameTypeEnum.get_event_step(PublishEventEnum.LOAD_CONFIGURATION.value),
            status={
                "publishing": PublishEventStatusEnum.DOING.value,
                "publish_failed": PublishEventStatusEnum.FAILURE.value,
            }.get(publish_state, PublishEventStatusEnum.SUCCESS.value),
        )
        defer = mocker.patch("apigateway.apis.v2.sync.views.sync_mcp_server_after_release.delay")
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data={
                "mcp_servers": [
                    {
                        "name": "server1",
                        "resource_names": [fake_resource.name],
                        "tool_names": [fake_resource.name],
                        "status": 1,
                        "description": "MCP server",
                        "is_public": True,
                    }
                ]
            },
        )

        assert resp.status_code == expected_status, resp.json()
        assert not MCPServer.objects.filter(gateway=fake_gateway, stage=fake_stage).exists()
        if expected_status == 200:
            assert resp.json()["data"] == [
                {"name": f"{fake_gateway.name}-{fake_stage.name}-server1", "action": "pending", "id": 0}
            ]
            defer.assert_called_once()
            assert defer.call_args.kwargs["release_history_id"] == history.id
        else:
            assert resp.json()["error"]["code"] == "FAILED_PRECONDITION"
            defer.assert_not_called()

    @pytest.mark.parametrize(
        ("source", "event"),
        [
            (PublishSourceEnum.STAGE_DISABLE, None),
            (PublishSourceEnum.STAGE_DISABLE, PublishEventEnum.DISTRIBUTE_CONFIGURATION),
            (PublishSourceEnum.GATEWAY_DISABLE, None),
            (PublishSourceEnum.GATEWAY_DISABLE, PublishEventEnum.DISTRIBUTE_CONFIGURATION),
            # The final report can be visible before the control plane marks the stage inactive.
            (PublishSourceEnum.GATEWAY_DISABLE, PublishEventEnum.LOAD_CONFIGURATION),
        ],
    )
    def test_mcp_server_sync_rejects_disable_history(
        self,
        request_view,
        mocker,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
        source,
        event,
    ):
        fake_gateway.name = "test"
        if source == PublishSourceEnum.GATEWAY_DISABLE:
            fake_gateway.status = GatewayStatusEnum.INACTIVE.value
        fake_gateway.save()
        fake_stage.name = "test"
        if source == PublishSourceEnum.STAGE_DISABLE or event == PublishEventEnum.DISTRIBUTE_CONFIGURATION:
            fake_stage.status = StageStatusEnum.INACTIVE.value
        fake_stage.save()
        make_resource_schema_version(fake_release_v2.resource_version)
        history = ReleaseHistory.objects.create(
            gateway=fake_gateway,
            stage=fake_stage,
            resource_version=fake_release_v2.resource_version,
            source=source.value,
        )
        if event:
            name = event.value
            PublishEvent.objects.create(
                gateway=fake_gateway,
                stage=fake_stage,
                publish=history,
                name=name,
                step=PublishEventNameTypeEnum.get_event_step(name),
                status=PublishEventStatusEnum.SUCCESS.value,
            )

        defer = mocker.patch("apigateway.apis.v2.sync.views.sync_mcp_server_after_release.delay")
        resp = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            gateway=fake_gateway,
            data={
                "mcp_servers": [
                    {
                        "name": "server1",
                        "resource_names": [fake_resource.name],
                        "description": "MCP server",
                        "status": 1,
                    }
                ],
            },
        )

        assert resp.status_code == 400, resp.json()
        assert resp.json()["error"]["code"] == "FAILED_PRECONDITION"
        defer.assert_not_called()
        assert not MCPServer.objects.filter(gateway=fake_gateway, stage=fake_stage).exists()

    @pytest.mark.parametrize("outcome", ["ready", "timeout", "superseded", "same_version", "disabled"])
    def test_mcp_server_sync_runs_only_for_the_requested_release(
        self,
        request_view,
        mocker,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
        outcome,
    ):
        fake_gateway.name = "test"
        fake_gateway.save()
        fake_stage.name = "test"
        fake_stage.status = StageStatusEnum.INACTIVE.value
        fake_stage.save()
        candidate = fake_release_v2.resource_version
        make_resource_schema_version(candidate)
        previous = ResourceVersion.objects.create(
            gateway=fake_gateway, version="0.1.0", schema_version=candidate.schema_version, data=candidate.data
        )
        Release.objects.filter(pk=fake_release_v2.pk).update(resource_version=previous)

        def report_success(
            version,
            source=PublishSourceEnum.VERSION_PUBLISH,
            event=PublishEventEnum.LOAD_CONFIGURATION,
        ):
            history = ReleaseHistory.objects.create(
                gateway=fake_gateway,
                stage=fake_stage,
                resource_version=version,
                source=source.value,
            )
            PublishEvent.objects.create(
                gateway=fake_gateway,
                stage=fake_stage,
                publish=history,
                name=event.value,
                step=PublishEventNameTypeEnum.get_event_step(event.value),
                status=PublishEventStatusEnum.SUCCESS.value,
            )
            return history

        history = report_success(candidate)
        defer = mocker.patch("apigateway.apis.v2.sync.views.sync_mcp_server_after_release.delay")
        resp = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            gateway=fake_gateway,
            data={
                "mcp_servers": [
                    {
                        "name": "server1",
                        "resource_names": [fake_resource.name],
                        "status": 1,
                        "description": "MCP server",
                    }
                ]
            },
        )

        assert resp.status_code == 200, resp.json()
        assert resp.json()["data"] == [{"name": "test-test-server1", "action": "pending", "id": 0}]
        defer.assert_called_once()
        assert defer.call_args.kwargs["release_history_id"] == history.id
        servers = MCPServer.objects.filter(gateway=fake_gateway, stage=fake_stage)
        assert not servers.exists()

        def commit_projection():
            Release.objects.filter(pk=fake_release_v2.pk).update(resource_version=candidate)
            Stage.objects.filter(pk=fake_stage.pk).update(status=StageStatusEnum.ACTIVE.value)

        if outcome in {"same_version", "superseded"}:
            commit_projection()
            report_success(previous if outcome == "superseded" else candidate)
        elif outcome == "disabled":
            report_success(previous, PublishSourceEnum.STAGE_DISABLE, PublishEventEnum.DISTRIBUTE_CONFIGURATION)

        elapsed = 0.0

        def advance_time(seconds):
            nonlocal elapsed
            elapsed += seconds
            if outcome == "ready" and elapsed >= 1:
                assert not servers.exists()
                commit_projection()

        mocker.patch(
            "apigateway.service.release.wait.time",
            SimpleNamespace(monotonic=lambda: elapsed, sleep=advance_time),
        )
        task = sync_mcp_server_after_release.apply(kwargs=defer.call_args.kwargs, throw=False)

        assert task.state == ("FAILURE" if outcome == "timeout" else "SUCCESS")
        if outcome == "timeout":
            assert "release did not become ready" in str(task.result)
        if outcome in {"ready", "same_version"}:
            assert servers.get().resource_names == [fake_resource.name]
        else:
            assert not servers.exists()

    def test_mcp_server_sync_with_normal_release(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        data = {
            "mcp_servers": [
                {
                    "labels": ["tag1", "tag2"],
                    "name": "server1",
                    "resource_names": [fake_resource.name],
                    "tool_names": [fake_resource.name],
                    "is_public": True,
                    "description": "description",
                    "status": 1,
                    "target_app_codes": ["app1", "app2"],
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200
        result = resp.json()
        assert result["data"][0]["name"] == f"{fake_gateway.name}-{fake_stage.name}-server1"
        assert result["data"][0]["action"] == "created"
        assert MCPServerAppPermission.objects.filter(mcp_server_id=result["data"][0]["id"]).count() == 2
        audit_log = AuditEventLog.objects.get(
            op_object_type=OpObjectTypeEnum.MCP_SERVER.value,
            op_object_id=result["data"][0]["id"],
        )
        assert audit_log.username == settings.GATEWAY_DEFAULT_CREATOR
        assert audit_log.op_type == OpTypeEnum.CREATE.value
        assert audit_log.comment == "同步 MCPServer"
        assert load_required_json(audit_log.data_before) == {}
        assert load_required_json(audit_log.data_after)["name"] == result["data"][0]["name"]
        permission_audit_logs = AuditEventLog.objects.filter(
            op_object_type=OpObjectTypeEnum.MCP_SERVER_PERMISSION.value,
            comment="同步 MCPServer",
        )
        assert permission_audit_logs.count() == 2
        assert set(permission_audit_logs.values_list("op_object", flat=True)) == {"app1", "app2"}
        assert set(permission_audit_logs.values_list("op_type", flat=True)) == {OpTypeEnum.CREATE.value}

    def test_mcp_server_sync_rejects_ai_resource_from_release_snapshot(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        resources = fake_release_v2.resource_version.data
        resources[0]["kind"] = ResourceKindEnum.AI.value
        fake_release_v2.resource_version.data = resources
        fake_release_v2.resource_version.save()
        make_resource_schema_version(fake_release_v2.resource_version)

        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data={
                "mcp_servers": [
                    {
                        "name": "ai-resource-server",
                        "resource_names": [fake_resource.name],
                        "is_public": True,
                        "description": "AI resource must not become an MCP tool",
                    }
                ]
            },
        )

        assert resp.status_code == 400
        assert not MCPServer.objects.filter(gateway=fake_gateway, stage=fake_stage).exists()

    def test_mcp_server_sync_with_update(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        make_resource_schema_version(fake_release_v2.resource_version)

        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server.name = f"{fake_gateway.name}-{fake_stage.name}-server1"
        mcp_server.status = 0
        mcp_server.save()
        # 已有的权限不会动
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app1")
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app2")

        data = {
            "mcp_servers": [
                {
                    "labels": ["tag1", "tag2"],
                    "name": "server1",
                    "resource_names": [fake_resource.name],
                    "is_public": True,
                    "description": "description",
                    "status": 1,
                    "target_app_codes": ["app1", "app3"],
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )

        assert resp.status_code == 200
        result = resp.json()
        assert result["data"][0]["name"] == f"{fake_gateway.name}-{fake_stage.name}-server1"
        assert result["data"][0]["action"] == "updated"
        assert MCPServerAppPermission.objects.filter(mcp_server_id=result["data"][0]["id"]).count() == 3
        assert MCPServer.objects.get(id=result["data"][0]["id"]).status == 1
        audit_log = AuditEventLog.objects.get(
            op_object_type=OpObjectTypeEnum.MCP_SERVER.value,
            op_object_id=result["data"][0]["id"],
        )
        assert audit_log.username == settings.GATEWAY_DEFAULT_CREATOR
        assert audit_log.op_type == OpTypeEnum.MODIFY.value
        assert audit_log.comment == "同步 MCPServer"
        assert load_required_json(audit_log.data_before)["status"] == 0
        assert load_required_json(audit_log.data_after)["status"] == 1
        permission_audit_logs = AuditEventLog.objects.filter(
            op_object_type=OpObjectTypeEnum.MCP_SERVER_PERMISSION.value,
            comment="同步 MCPServer",
        )
        assert permission_audit_logs.count() == 2
        app_code_to_op_type = {log.op_object: log.op_type for log in permission_audit_logs}
        assert app_code_to_op_type["app1"] == OpTypeEnum.MODIFY.value
        assert app_code_to_op_type["app3"] == OpTypeEnum.CREATE.value

    def test_mcp_server_sync_with_no_schema_resource(
        self, request_view, fake_gateway, fake_stage, fake_resource, fake_release_v2, disable_app_permission
    ):
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server.name = f"{fake_gateway.name}-{fake_stage.name}-server1"
        mcp_server.status = 0
        mcp_server.save()
        # 已有的权限不会动
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app1")
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code="app2")

        data = {
            "mcp_servers": [
                {
                    "labels": ["tag1", "tag2"],
                    "name": "server1",
                    "resource_names": [fake_resource.name],
                    "is_public": True,
                    "description": "description",
                    "status": 1,
                    "target_app_codes": ["app1", "app3"],
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 400


class TestSyncApiOAuth2:
    """测试 MCPServer 同步接口的 OAuth2 功能"""

    def test_mcp_server_sync_create_with_oauth2_personal_client_enabled(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        data = {
            "mcp_servers": [
                {
                    "labels": ["tag1"],
                    "name": "oauth2-personal-server",
                    "resource_names": [fake_resource.name],
                    "tool_names": [fake_resource.name],
                    "is_public": True,
                    "description": "oauth2 personal test server",
                    "status": 1,
                    "oauth2_personal_client_enabled": True,
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200
        mcp_server_id = resp.json()["data"][0]["id"]
        mcp_server = MCPServer.objects.get(id=mcp_server_id)
        assert mcp_server.oauth2_personal_client_enabled is True
        assert MCPServerAppPermission.objects.filter(
            mcp_server_id=mcp_server_id,
            bk_app_code=OAUTH2_PERSONAL_CLIENT_APP_CODE,
        ).exists()

    def test_mcp_server_sync_create_with_oauth2_public_client_enabled(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试创建 MCPServer 时开启 OAuth2 公开客户端模式，自动对 bk_app_code=public 的应用进行授权"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        data = {
            "mcp_servers": [
                {
                    "labels": ["tag1"],
                    "name": "oauth2-server",
                    "resource_names": [fake_resource.name],
                    "tool_names": [fake_resource.name],
                    "is_public": True,
                    "description": "oauth2 test server",
                    "status": 1,
                    "target_app_codes": ["app1"],
                    "oauth2_public_client_enabled": True,
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200
        result = resp.json()
        mcp_server_id = result["data"][0]["id"]
        assert result["data"][0]["action"] == "created"

        # 验证 oauth2_public_client_enabled 被正确设置
        mcp_server = MCPServer.objects.get(id=mcp_server_id)
        assert mcp_server.oauth2_public_client_enabled is True

        # 验证 bk_app_code=public 已被授权
        assert MCPServerAppPermission.objects.filter(
            mcp_server_id=mcp_server_id,
            bk_app_code=OAUTH2_PUBLIC_CLIENT_APP_CODE,
        ).exists()

        # 验证 target_app_codes 的权限也存在
        assert MCPServerAppPermission.objects.filter(
            mcp_server_id=mcp_server_id,
            bk_app_code="app1",
        ).exists()

    def test_mcp_server_sync_create_without_oauth2(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试创建 MCPServer 时不开启 OAuth2 公开客户端模式，不会对 bk_app_code=public 的应用进行授权"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        data = {
            "mcp_servers": [
                {
                    "labels": ["tag1"],
                    "name": "no-oauth2-server",
                    "resource_names": [fake_resource.name],
                    "tool_names": [fake_resource.name],
                    "is_public": True,
                    "description": "no oauth2 test server",
                    "status": 1,
                    "target_app_codes": ["app1"],
                    "oauth2_public_client_enabled": False,
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200
        result = resp.json()
        mcp_server_id = result["data"][0]["id"]

        # 验证 bk_app_code=public 没有被授权
        assert not MCPServerAppPermission.objects.filter(
            mcp_server_id=mcp_server_id,
            bk_app_code=OAUTH2_PUBLIC_CLIENT_APP_CODE,
        ).exists()

    def test_mcp_server_sync_update_enable_oauth2(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试更新 MCPServer 时开启 OAuth2 公开客户端模式，自动对 bk_app_code=public 的应用进行授权"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        # 先创建一个不开启 OAuth2 公开客户端模式的 MCPServer
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, oauth2_public_client_enabled=False)
        mcp_server.name = f"{fake_gateway.name}-{fake_stage.name}-update-oauth2"
        mcp_server.status = 0
        mcp_server.save()

        # 确认 public 权限不存在
        assert not MCPServerAppPermission.objects.filter(
            mcp_server=mcp_server,
            bk_app_code=OAUTH2_PUBLIC_CLIENT_APP_CODE,
        ).exists()

        data = {
            "mcp_servers": [
                {
                    "labels": ["tag1"],
                    "name": "update-oauth2",
                    "resource_names": [fake_resource.name],
                    "is_public": True,
                    "description": "update enable oauth2",
                    "status": 1,
                    "oauth2_public_client_enabled": True,
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200
        result = resp.json()
        assert result["data"][0]["action"] == "updated"

        mcp_server_id = result["data"][0]["id"]
        # 验证 oauth2_public_client_enabled 已更新
        mcp_server.refresh_from_db()
        assert mcp_server.oauth2_public_client_enabled is True

        # 验证 bk_app_code=public 已被授权
        assert MCPServerAppPermission.objects.filter(
            mcp_server_id=mcp_server_id,
            bk_app_code=OAUTH2_PUBLIC_CLIENT_APP_CODE,
        ).exists()

    def test_mcp_server_sync_update_disable_oauth2(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试更新 MCPServer 时关闭 OAuth2，撤销 bk_app_code=public 的权限"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        # 先创建一个开启 OAuth2 公开客户端模式的 MCPServer，并手动添加 public 权限
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage, oauth2_public_client_enabled=True)
        mcp_server.name = f"{fake_gateway.name}-{fake_stage.name}-disable-oauth2"
        mcp_server.status = 1
        mcp_server.save()
        G(MCPServerAppPermission, mcp_server=mcp_server, bk_app_code=OAUTH2_PUBLIC_CLIENT_APP_CODE)

        # 确认 public 权限存在
        assert MCPServerAppPermission.objects.filter(
            mcp_server=mcp_server,
            bk_app_code=OAUTH2_PUBLIC_CLIENT_APP_CODE,
        ).exists()

        data = {
            "mcp_servers": [
                {
                    "labels": ["tag1"],
                    "name": "disable-oauth2",
                    "resource_names": [fake_resource.name],
                    "is_public": True,
                    "description": "update disable oauth2",
                    "status": 1,
                    "oauth2_public_client_enabled": False,
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200
        result = resp.json()
        assert result["data"][0]["action"] == "updated"

        # 验证 oauth2_public_client_enabled 已更新
        mcp_server.refresh_from_db()
        assert mcp_server.oauth2_public_client_enabled is False

        # 验证 bk_app_code=public 的权限已被撤销
        assert not MCPServerAppPermission.objects.filter(
            mcp_server=mcp_server,
            bk_app_code=OAUTH2_PUBLIC_CLIENT_APP_CODE,
        ).exists()


class TestSyncApiCategory:
    """测试 MCPServer 同步接口的 category_names 功能"""

    def test_mcp_server_sync_create_with_categories(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试官方网关创建 MCPServer 时同步特殊分类"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_gateway.is_official = True
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        # 创建分类
        category1, _ = MCPServerCategory.objects.get_or_create(
            name="Official",
            defaults={
                "display_name": "官方资源",
                "description": "蓝鲸官方提供的SRE工具链",
            },
        )
        category2, _ = MCPServerCategory.objects.get_or_create(
            name="Featured",
            defaults={
                "display_name": "精选推荐",
                "description": "专家精选的SRE效能工具",
            },
        )

        data = {
            "mcp_servers": [
                {
                    "name": "category-server",
                    "resource_names": [fake_resource.name],
                    "tool_names": [fake_resource.name],
                    "is_public": True,
                    "description": "category test server",
                    "status": 1,
                    "category_names": ["Official", "Featured"],
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200
        result = resp.json()
        mcp_server_id = result["data"][0]["id"]
        assert result["data"][0]["action"] == "created"

        # 验证分类已关联
        mcp_server = MCPServer.objects.get(id=mcp_server_id)
        assert mcp_server.categories.count() == 2
        assert mcp_server.categories.filter(id=category1.id).exists()
        assert mcp_server.categories.filter(id=category2.id).exists()

    def test_mcp_server_sync_create_with_empty_categories(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试创建 MCPServer 时传入空分类列表"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        data = {
            "mcp_servers": [
                {
                    "name": "empty-category-server",
                    "resource_names": [fake_resource.name],
                    "tool_names": [fake_resource.name],
                    "is_public": True,
                    "description": "empty category test server",
                    "status": 1,
                    "category_names": [],
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200
        result = resp.json()
        mcp_server_id = result["data"][0]["id"]

        # 验证没有分类
        mcp_server = MCPServer.objects.get(id=mcp_server_id)
        assert mcp_server.categories.count() == 0

    def test_mcp_server_sync_create_without_category_names(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试创建 MCPServer 时不传 category_names"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        data = {
            "mcp_servers": [
                {
                    "name": "no-category-server",
                    "resource_names": [fake_resource.name],
                    "tool_names": [fake_resource.name],
                    "is_public": True,
                    "description": "no category test server",
                    "status": 1,
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200
        result = resp.json()
        mcp_server_id = result["data"][0]["id"]

        # 验证没有分类
        mcp_server = MCPServer.objects.get(id=mcp_server_id)
        assert mcp_server.categories.count() == 0

    def test_mcp_server_sync_create_with_invalid_category_names(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试创建 MCPServer 时传入不存在的分类名，返回错误"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        # 创建一个存在的分类
        MCPServerCategory.objects.get_or_create(
            name="Official",
            defaults={
                "display_name": "官方资源",
                "description": "蓝鲸官方提供的SRE工具链",
            },
        )

        data = {
            "mcp_servers": [
                {
                    "name": "invalid-category-server",
                    "resource_names": [fake_resource.name],
                    "tool_names": [fake_resource.name],
                    "is_public": True,
                    "description": "invalid category test server",
                    "status": 1,
                    "category_names": ["Official", "NotExists"],
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 400
        result = resp.json()
        assert "分类不存在" in str(result["error"])

    def test_mcp_server_sync_update_categories(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试更新 MCPServer 时同步分类：以声明为准替换，已绑定的特殊分类也被移除"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        # 创建分类
        category1, _ = MCPServerCategory.objects.get_or_create(
            name="Official",
            defaults={
                "display_name": "官方资源",
                "description": "蓝鲸官方提供的SRE工具链",
            },
        )
        category2, _ = MCPServerCategory.objects.get_or_create(
            name="Monitoring",
            defaults={
                "display_name": "监控告警",
                "description": "基础设施与应用性能监控工具",
            },
        )

        # 先创建一个带有分类的 MCPServer
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server.name = f"{fake_gateway.name}-{fake_stage.name}-update-category"
        mcp_server.status = 1
        mcp_server.save()
        mcp_server.categories.add(category1)

        # 确认初始分类
        assert mcp_server.categories.count() == 1
        assert mcp_server.categories.filter(id=category1.id).exists()

        # 更新分类
        data = {
            "mcp_servers": [
                {
                    "name": "update-category",
                    "resource_names": [fake_resource.name],
                    "is_public": True,
                    "description": "update category",
                    "status": 1,
                    "category_names": ["Monitoring"],
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200
        result = resp.json()
        assert result["data"][0]["action"] == "updated"

        # 验证分类已更新
        mcp_server.refresh_from_db()
        assert set(mcp_server.categories.values_list("id", flat=True)) == {category2.id}

    def test_mcp_server_sync_update_without_category_names(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试更新 MCPServer 时不传 category_names，分类不变"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        # 创建分类
        category, _ = MCPServerCategory.objects.get_or_create(
            name="Official",
            defaults={
                "display_name": "官方资源",
                "description": "蓝鲸官方提供的SRE工具链",
            },
        )

        # 先创建一个带有分类的 MCPServer
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server.name = f"{fake_gateway.name}-{fake_stage.name}-keep-category"
        mcp_server.status = 1
        mcp_server.save()
        mcp_server.categories.add(category)

        # 确认初始分类
        assert mcp_server.categories.count() == 1

        # 更新但不传 category_names
        data = {
            "mcp_servers": [
                {
                    "name": "keep-category",
                    "resource_names": [fake_resource.name],
                    "is_public": True,
                    "description": "keep category",
                    "status": 1,
                    # 不传 category_names
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200

        # 验证分类未变化
        mcp_server.refresh_from_db()
        assert mcp_server.categories.count() == 1
        assert mcp_server.categories.filter(id=category.id).exists()

    def test_mcp_server_sync_update_with_invalid_category_names(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试更新 MCPServer 时传入不存在的分类名，返回错误"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        # 先创建一个 MCPServer
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server.name = f"{fake_gateway.name}-{fake_stage.name}-invalid-update-category"
        mcp_server.status = 1
        mcp_server.save()

        # 更新时传入不存在的分类
        data = {
            "mcp_servers": [
                {
                    "name": "invalid-update-category",
                    "resource_names": [fake_resource.name],
                    "is_public": True,
                    "description": "invalid update category",
                    "status": 1,
                    "category_names": ["InvalidCategory"],
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 400
        result = resp.json()
        assert "分类不存在" in str(result["error"])

    def test_mcp_server_sync_ignores_special_categories_on_normal_gateway(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """非官方网关传入的 Official/Featured 不生效"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_gateway.is_official = False
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        for name in ["Official", "Featured", "Monitoring"]:
            MCPServerCategory.objects.get_or_create(name=name, defaults={"display_name": name})

        data = {
            "mcp_servers": [
                {
                    "name": "special-category-server",
                    "resource_names": [fake_resource.name],
                    "is_public": True,
                    "description": "special category",
                    "status": 1,
                    "category_names": ["Official", "Featured", "Monitoring"],
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200
        mcp_server = MCPServer.objects.get(id=resp.json()["data"][0]["id"])
        assert list(mcp_server.categories.values_list("name", flat=True)) == ["Monitoring"]

    def test_mcp_server_sync_with_inactive_category_names(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """传入已停用的分类，返回错误"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        MCPServerCategory.objects.update_or_create(
            name="Monitoring", defaults={"display_name": "监控告警", "is_active": False}
        )

        data = {
            "mcp_servers": [
                {
                    "name": "inactive-category-server",
                    "resource_names": [fake_resource.name],
                    "is_public": True,
                    "description": "inactive category",
                    "status": 1,
                    "category_names": ["Monitoring"],
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 400
        assert "已停用" in str(resp.json()["error"])
        assert not MCPServer.objects.filter(name__endswith="inactive-category-server").exists()


class TestSyncApiToolNames:
    """测试 MCPServer 同步接口的 tool_names 重命名功能"""

    def test_mcp_server_sync_create_with_tool_names(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试创建 MCPServer 时使用 tool_names 对资源进行重命名"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        data = {
            "mcp_servers": [
                {
                    "name": "rename-server",
                    "resource_names": [fake_resource.name],
                    "tool_names": ["renamed_tool"],
                    "is_public": True,
                    "description": "rename test server",
                    "status": 1,
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200
        result = resp.json()
        mcp_server_id = result["data"][0]["id"]

        # 验证 tool_names 已正确设置
        mcp_server = MCPServer.objects.get(id=mcp_server_id)
        assert mcp_server.tool_names == ["renamed_tool"]
        assert mcp_server.resource_names == [fake_resource.name]

    def test_mcp_server_sync_create_with_tool_names_length_mismatch(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试创建 MCPServer 时 tool_names 长度与 resource_names 不一致，返回错误"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        data = {
            "mcp_servers": [
                {
                    "name": "mismatch-server",
                    "resource_names": [fake_resource.name],
                    "tool_names": ["tool1", "tool2"],  # 长度不一致
                    "is_public": True,
                    "description": "mismatch test server",
                    "status": 1,
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 400

    def test_mcp_server_sync_create_with_duplicate_tool_names(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试创建 MCPServer 时 tool_names 有重复，返回错误"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        # 创建另一个资源
        another_resource = G(Resource, gateway=fake_gateway, name="another_resource")

        data = {
            "mcp_servers": [
                {
                    "name": "duplicate-tool-server",
                    "resource_names": [fake_resource.name, another_resource.name],
                    "tool_names": ["same_tool", "same_tool"],  # 重复
                    "is_public": True,
                    "description": "duplicate tool test server",
                    "status": 1,
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 400

    def test_mcp_server_sync_update_with_tool_names(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_resource_schema_with_body,
        fake_release_v2,
        disable_app_permission,
    ):
        """测试更新 MCPServer 时使用 tool_names 对资源进行重命名"""
        make_resource_schema_version(fake_release_v2.resource_version)
        fake_gateway.name = "test"
        fake_stage.name = "test"
        fake_gateway.save()
        fake_stage.save()

        # 先创建一个 MCPServer
        mcp_server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
        mcp_server.name = f"{fake_gateway.name}-{fake_stage.name}-update-rename"
        mcp_server.status = 1
        mcp_server.save()

        # 更新 tool_names
        data = {
            "mcp_servers": [
                {
                    "name": "update-rename",
                    "resource_names": [fake_resource.name],
                    "tool_names": ["updated_tool"],
                    "is_public": True,
                    "description": "updated",
                    "status": 1,
                }
            ]
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            data=data,
        )
        assert resp.status_code == 200

        # 验证 tool_names 已更新
        mcp_server.refresh_from_db()
        assert mcp_server.tool_names == ["updated_tool"]


class TestGatewayAppPermissionGrantApi:
    """测试 v2_sync_grant_permission 接口的 grant_dimension 规范化"""

    @pytest.mark.parametrize(
        "grant_dimension, expected_status",
        [
            ("gateway", 201),
            ("api", 201),
        ],
    )
    def test_grant_gateway_permission(
        self, request_view, fake_gateway, disable_app_permission, grant_dimension, expected_status
    ):
        data = {
            "target_app_code": "test-app",
            "expire_days": 360,
            "grant_dimension": grant_dimension,
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.permissions.grant",
            path_params={"gateway_name": fake_gateway.name},
            data=data,
            content_type="application/json",
        )
        assert resp.status_code == expected_status
        assert AppGatewayPermission.objects.filter(
            gateway=fake_gateway,
            bk_app_code="test-app",
        ).exists()

    def test_grant_resource_permission(self, request_view, fake_gateway, fake_resource, disable_app_permission):
        data = {
            "target_app_code": "test-app",
            "expire_days": 180,
            "grant_dimension": "resource",
            "resource_names": [fake_resource.name],
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.permissions.grant",
            path_params={"gateway_name": fake_gateway.name},
            data=data,
            content_type="application/json",
        )
        assert resp.status_code == 201
        assert AppResourcePermission.objects.filter(
            gateway=fake_gateway,
            bk_app_code="test-app",
            resource_id=fake_resource.id,
        ).exists()

    def test_grant_invalid_dimension(self, request_view, fake_gateway, disable_app_permission):
        data = {
            "target_app_code": "test-app",
            "grant_dimension": "invalid",
        }
        resp = request_view(
            method="POST",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.permissions.grant",
            path_params={"gateway_name": fake_gateway.name},
            data=data,
            content_type="application/json",
        )
        assert resp.status_code == 400


class TestGatewayAppPermissionRevokeApi:
    """测试 v2_sync_revoke_permission 接口"""

    def test_revoke_gateway_permission(self, request_view, fake_gateway, fake_resource, disable_app_permission):
        gateway_permissions = {
            bk_app_code: G(AppGatewayPermission, gateway=fake_gateway, bk_app_code=bk_app_code)
            for bk_app_code in ["app1", "app2", "app3"]
        }
        another_gateway = G(Gateway)
        G(AppGatewayPermission, gateway=another_gateway, bk_app_code="app1")
        sync_permission = G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code="app1",
            resource_id=fake_resource.id,
            grant_type=GrantTypeEnum.SYNC.value,
        )
        another_resource = G(Resource, gateway=fake_gateway, name="another_resource")
        G(
            AppResourcePermission,
            gateway=fake_gateway,
            bk_app_code="app1",
            resource_id=another_resource.id,
            grant_type=GrantTypeEnum.INITIALIZE.value,
        )

        resp = request_view(
            method="DELETE",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.permissions.revoke",
            path_params={"gateway_name": fake_gateway.name},
            data={"target_app_codes": ["app1", "app2"], "grant_dimension": "gateway"},
            content_type="application/json",
        )

        assert resp.status_code == 200
        assert resp.json() == {"data": None}
        assert list(
            AppGatewayPermission.objects.filter(gateway=fake_gateway).values_list("bk_app_code", flat=True)
        ) == ["app3"]
        # 仅回收当前网关的按网关授权及由其同步产生的资源权限，不影响其它网关及其它按资源授权
        assert AppGatewayPermission.objects.filter(gateway=another_gateway, bk_app_code="app1").exists()
        assert list(
            AppResourcePermission.objects.filter(gateway=fake_gateway, bk_app_code="app1").values_list(
                "resource_id", flat=True
            )
        ) == [another_resource.id]

        audit_logs = AuditEventLog.objects.filter(
            op_object_group=str(fake_gateway.id),
            op_object_type=OpObjectTypeEnum.PERMISSION.value,
            op_type=OpTypeEnum.DELETE.value,
        )
        assert sorted((log.op_object_id, log.comment) for log in audit_logs) == sorted(
            [
                (str(gateway_permissions["app1"].id), "OpenAPI 回收权限，授权维度：网关"),
                (str(gateway_permissions["app2"].id), "OpenAPI 回收权限，授权维度：网关"),
                (str(sync_permission.id), "OpenAPI 回收权限，授权维度：资源"),
            ]
        )
        assert {log.username for log in audit_logs} == {settings.GATEWAY_DEFAULT_CREATOR}

    def test_revoke_resource_permission(self, request_view, fake_gateway, fake_resource, disable_app_permission):
        another_resource = G(Resource, gateway=fake_gateway, name="another_resource")
        resource_permissions = {
            bk_app_code: G(
                AppResourcePermission, gateway=fake_gateway, bk_app_code=bk_app_code, resource_id=fake_resource.id
            )
            for bk_app_code in ["app1", "app2", "app3"]
        }
        G(AppResourcePermission, gateway=fake_gateway, bk_app_code="app1", resource_id=another_resource.id)
        G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="app1")
        another_gateway = G(Gateway)
        same_name_resource = G(Resource, gateway=another_gateway, name=fake_resource.name)
        G(AppResourcePermission, gateway=another_gateway, bk_app_code="app1", resource_id=same_name_resource.id)

        resp = request_view(
            method="DELETE",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.permissions.revoke",
            path_params={"gateway_name": fake_gateway.name},
            data={
                "target_app_codes": ["app1", "app2"],
                "grant_dimension": "resource",
                # 不存在的资源名称会被忽略
                "resource_names": [fake_resource.name, "not_exist_resource"],
            },
            content_type="application/json",
        )

        assert resp.status_code == 200
        assert resp.json() == {"data": None}
        assert list(
            AppResourcePermission.objects.filter(gateway=fake_gateway, resource_id=fake_resource.id).values_list(
                "bk_app_code", flat=True
            )
        ) == ["app3"]
        # 仅回收指定资源的权限，不影响其它资源、按网关授权及其它网关
        assert AppResourcePermission.objects.filter(
            gateway=fake_gateway, bk_app_code="app1", resource_id=another_resource.id
        ).exists()
        assert AppGatewayPermission.objects.filter(gateway=fake_gateway, bk_app_code="app1").exists()
        assert AppResourcePermission.objects.filter(gateway=another_gateway, bk_app_code="app1").exists()

        audit_logs = AuditEventLog.objects.filter(
            op_object_group=str(fake_gateway.id),
            op_object_type=OpObjectTypeEnum.PERMISSION.value,
            op_type=OpTypeEnum.DELETE.value,
        )
        assert sorted((log.op_object_id, log.comment) for log in audit_logs) == sorted(
            [
                (str(resource_permissions["app1"].id), "OpenAPI 回收权限，授权维度：资源"),
                (str(resource_permissions["app2"].id), "OpenAPI 回收权限，授权维度：资源"),
            ]
        )

    def test_revoke_released_resource_permission(self, request_view, fake_gateway, disable_app_permission):
        # 资源已从编辑区删除，但仍在已发布版本中生效
        resource_version = G(ResourceVersion, gateway=fake_gateway, _data="[]")
        G(Release, gateway=fake_gateway, stage=G(Stage, gateway=fake_gateway), resource_version=resource_version)
        G(
            ReleasedResource,
            gateway=fake_gateway,
            resource_version_id=resource_version.id,
            resource_id=10001,
            resource_name="deleted_resource",
            data={},
        )
        G(AppResourcePermission, gateway=fake_gateway, bk_app_code="app1", resource_id=10001)

        resp = request_view(
            method="DELETE",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.permissions.revoke",
            path_params={"gateway_name": fake_gateway.name},
            data={"target_app_codes": ["app1"], "grant_dimension": "resource", "resource_names": ["deleted_resource"]},
            content_type="application/json",
        )

        assert resp.status_code == 200
        assert not AppResourcePermission.objects.filter(gateway=fake_gateway, bk_app_code="app1").exists()

    def test_revoke_resource_permission_with_not_exist_resource_names(
        self, request_view, fake_gateway, fake_resource, disable_app_permission
    ):
        G(AppResourcePermission, gateway=fake_gateway, bk_app_code="app1", resource_id=fake_resource.id)

        resp = request_view(
            method="DELETE",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.permissions.revoke",
            path_params={"gateway_name": fake_gateway.name},
            data={"target_app_codes": ["app1"], "grant_dimension": "resource", "resource_names": ["not_exist"]},
            content_type="application/json",
        )

        # 资源名称均不存在时不回收任何权限，避免误删该应用的全部资源权限
        assert resp.status_code == 200
        assert AppResourcePermission.objects.filter(gateway=fake_gateway, bk_app_code="app1").exists()

    @pytest.mark.parametrize(
        "data",
        [
            {"target_app_codes": [], "grant_dimension": "gateway"},
            {"target_app_codes": ["app1"], "grant_dimension": "api"},
            {"target_app_codes": ["app1"], "grant_dimension": "resource"},
            {"target_app_codes": ["app1"], "grant_dimension": "resource", "resource_names": []},
            {"target_app_codes": ["app1"]},
            # OAuth2 内置应用的权限由系统管理，不允许回收
            {"target_app_codes": ["app1", OAUTH2_PUBLIC_CLIENT_APP_CODE], "grant_dimension": "gateway"},
            {"target_app_codes": ["app1", OAUTH2_PERSONAL_CLIENT_APP_CODE], "grant_dimension": "gateway"},
            # 超过 100 个
            {"target_app_codes": [f"app{i}" for i in range(101)], "grant_dimension": "gateway"},
            {
                "target_app_codes": ["app1"],
                "grant_dimension": "resource",
                "resource_names": [f"resource{i}" for i in range(101)],
            },
        ],
    )
    def test_revoke_invalid_params(self, request_view, fake_gateway, fake_resource, disable_app_permission, data):
        G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="app1")
        G(AppResourcePermission, gateway=fake_gateway, bk_app_code="app1", resource_id=fake_resource.id)

        resp = request_view(
            method="DELETE",
            gateway=fake_gateway,
            view_name="openapi.v2.sync.gateway.permissions.revoke",
            path_params={"gateway_name": fake_gateway.name},
            data=data,
            content_type="application/json",
        )

        assert resp.status_code == 400
        assert AppGatewayPermission.objects.filter(gateway=fake_gateway, bk_app_code="app1").exists()
        assert AppResourcePermission.objects.filter(gateway=fake_gateway, bk_app_code="app1").exists()


@pytest.mark.parametrize("operation", ["grant", "revoke"])
@pytest.mark.parametrize("identity", ["missing", "unrelated", "other-gateway"])
def test_permission_mutations_reject_unrelated_app(request_view, fake_gateway, operation, identity):
    G(AppGatewayPermission, gateway=fake_gateway, bk_app_code="target")
    if identity == "other-gateway":
        G(GatewayRelatedApp, gateway=G(Gateway), bk_app_code="caller")
    before_gateway = list(AppGatewayPermission.objects.values())
    before_resource = list(AppResourcePermission.objects.values())
    response = request_view(
        method="POST",
        view_name=f"openapi.v2.sync.gateway.permissions.{operation}",
        path_params={"gateway_name": fake_gateway.name},
        gateway=fake_gateway,
        app=None if identity == "missing" else SimpleNamespace(app_code="caller"),
        data={
            "target_app_code": "target",
            "target_app_codes": ["target"],
            "expire_days": 10,
            "grant_dimension": "gateway",
        },
        format="json",
    )
    assert response.status_code == 403
    assert list(AppGatewayPermission.objects.values()) == before_gateway
    assert list(AppResourcePermission.objects.values()) == before_resource


def test_grant_permission_with_real_related_app(request_view, fake_gateway):
    G(GatewayRelatedApp, gateway=fake_gateway, bk_app_code="caller")
    response = request_view(
        method="POST",
        view_name="openapi.v2.sync.gateway.permissions.grant",
        path_params={"gateway_name": fake_gateway.name},
        gateway=fake_gateway,
        app=SimpleNamespace(app_code="caller"),
        format="json",
        data={"target_app_code": "target", "expire_days": 10, "grant_dimension": "gateway"},
    )
    assert response.status_code == 201
    assert AppGatewayPermission.objects.get(gateway=fake_gateway, bk_app_code="target").expires is not None


@pytest.fixture
def mcp_caller(fake_gateway):
    G(GatewayRelatedApp, gateway=fake_gateway, bk_app_code="caller")
    return SimpleNamespace(app_code="caller")


def _read_mcp(request_view, app, gateway_name, server_id=None, **query):
    params = {"gateway_name": gateway_name}
    action = "list"
    if server_id is not None:
        params["mcp_server_id"] = server_id
        action = "retrieve"
    # 网关 JWT 中间件在应用态请求中设置用户名为空的 User，无应用身份时保持匿名。
    user = SimpleNamespace(username="", is_active=True, is_authenticated=True) if app else AnonymousUser()
    return request_view(
        method="GET",
        view_name=f"openapi.v2.sync.gateway.mcp_servers.{action}",
        path_params=params,
        app=app,
        user=user,
        data=query,
    )


@pytest.mark.parametrize("server_id", [None, 1])
def test_mcp_read_requires_related_app(request_view, fake_gateway, mcp_caller, server_id):
    other = G(Gateway, name="unrelated", tenant_id="other")
    assert _read_mcp(request_view, None, fake_gateway.name, server_id).status_code == 401
    assert _read_mcp(request_view, mcp_caller, other.name, server_id).status_code == 403
    assert _read_mcp(request_view, mcp_caller, "missing", server_id).status_code == 404


def test_mcp_read_scoped_to_gateway(request_view, fake_gateway, fake_stage, mcp_caller):
    other = G(Gateway, name="other")
    G(GatewayRelatedApp, gateway=other, bk_app_code=mcp_caller.app_code)
    foreign = G(MCPServer, gateway=other, stage=G(Stage, gateway=other))
    assert _read_mcp(request_view, mcp_caller, fake_gateway.name, foreign.id).status_code == 404
    assert _read_mcp(request_view, mcp_caller, fake_gateway.name).json()["data"] == {"count": 0, "results": []}

    active = G(MCPServer, gateway=fake_gateway, stage=fake_stage, name="active", status=1, is_public=True)
    offline = G(Stage, gateway=fake_gateway, name="offline", status=0)
    stopped = G(
        MCPServer,
        gateway=fake_gateway,
        stage=offline,
        name="stopped",
        title="",
        description=None,
        status=0,
        is_public=False,
        _labels="ops;dev",
        _resource_names="list;get@read",
    )
    G(MCPServerAppPermission, mcp_server=stopped, grant_type="apply", bk_app_code="applicant")
    MCPServer.objects.filter(gateway=fake_gateway).update(updated_time=now_datetime())
    page = _read_mcp(request_view, mcp_caller, fake_gateway.name).json()["data"]
    assert page["count"] == 2
    assert [item["id"] for item in page["results"]] == [stopped.id, active.id]
    assert _read_mcp(request_view, mcp_caller, fake_gateway.name, limit=1, offset=1).json()["data"] == {
        "count": 2,
        "results": [page["results"][1]],
    }
    item = page["results"][0]
    assert set(item) == {"id", "name", "title", "stage", "status", "updated_time"}
    assert item["name"] == stopped.name
    assert item["stage"] == {"id": offline.id, "name": "offline"}
    assert item["title"] == ""
    assert item["status"] == 0

    detail = _read_mcp(request_view, mcp_caller, fake_gateway.name, stopped.id).json()["data"]
    assert {key: detail[key] for key in item} == item
    assert detail["description"] is None
    assert detail["is_public"] is False
    assert detail["labels"] == ["ops", "dev"]
    assert detail["resource_names"] == ["list", "get"]
    assert detail["tool_names"] == ["list", "read"]
    assert detail["tools_count"] == 2
    assert detail["url"]
    assert "target_app_codes" not in detail
    assert detail["prompts"] == []
    assert detail["user_custom_doc"] == ""


def test_mcp_list_filters(request_view, fake_gateway, fake_stage, mcp_caller):
    G(MCPServer, gateway=fake_gateway, stage=fake_stage, name="active", status=1, _labels="dev")
    G(
        MCPServer,
        gateway=fake_gateway,
        stage=G(Stage, gateway=fake_gateway, name="prod"),
        name="demo-prod-hosts",
        title="主机查询",
        description="Search inventory",
        _labels="ops;dev",
        status=0,
    )
    for query in [
        {"status": 0},
        {"stage_name": "prod"},
        {"keyword": "HOSTS"},
        {"keyword": "主机"},
        {"keyword": "inventory"},
        {"keyword": "ops"},
    ]:
        page = _read_mcp(request_view, mcp_caller, fake_gateway.name, **query).json()["data"]
        assert [item["name"] for item in page["results"]] == ["demo-prod-hosts"]
    page = _read_mcp(request_view, mcp_caller, fake_gateway.name, status=1, stage_name="prod").json()["data"]
    assert page == {"count": 0, "results": []}


@pytest.mark.parametrize("query", [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"status": 2}])
def test_mcp_list_invalid_query(request_view, fake_gateway, mcp_caller, query):
    assert _read_mcp(request_view, mcp_caller, fake_gateway.name, **query).status_code == 400


def test_mcp_retrieve_categories_and_extensions(request_view, fake_gateway, fake_stage, mcp_caller):
    server = G(MCPServer, gateway=fake_gateway, stage=fake_stage)
    server.categories.add(
        G(MCPServerCategory, name="Last", sort_order=2),
        G(MCPServerCategory, name="Hidden", is_active=False),
        G(MCPServerCategory, name="First", sort_order=1),
    )
    prompts = [{"id": 1, "name": "example", "is_public": True, "content": "Example prompt"}]
    G(MCPServerExtend, mcp_server=server, type="prompts", content=json.dumps(prompts))
    G(MCPServerExtend, mcp_server=server, type="user_custom_doc", content="## Example")
    G(MCPServerAppPermission, mcp_server=server, bk_app_code="granted-app", grant_type="grant")

    data = _read_mcp(request_view, mcp_caller, fake_gateway.name, server.id).json()["data"]
    assert data["category_names"] == ["First", "Last"]
    assert "target_app_codes" not in data
    assert data["prompts"] == prompts
    assert data["user_custom_doc"] == "## Example"


def test_mcp_sync_configuration_round_trip(
    request_view, fake_gateway, fake_stage, fake_resource, fake_resource_schema_with_body, fake_release_v2, mcp_caller
):
    make_resource_schema_version(fake_release_v2.resource_version)
    fake_gateway.name = "my-gateway"
    fake_gateway.save()
    fake_stage.name = "prod"
    fake_stage.save()
    G(MCPServerCategory, name="Example")
    config = {
        "name": "my-server",
        "title": "",
        "description": "Test server",
        "is_public": False,
        "status": 0,
        "labels": ["foo", "bar"],
        "category_names": ["Example"],
        "resource_names": [fake_resource.name],
        "tool_names": ["alias"],
        "protocol_type": "streamable_http",
        "oauth2_public_client_enabled": True,
        "oauth2_personal_client_enabled": True,
        "raw_response_enabled": True,
    }

    def sync(entry):
        response = request_view(
            method="POST",
            view_name="openapi.v2.sync.gateway.stages.mcp_servers.sync",
            path_params={"gateway_name": fake_gateway.name, "stage_name": fake_stage.name},
            app=mcp_caller,
            data={"mcp_servers": [entry]},
            format="json",
        )
        assert response.status_code == 200, response.json()
        return response.json()["data"][0]

    created = sync(config)
    detail = _read_mcp(request_view, mcp_caller, fake_gateway.name, created["id"]).json()["data"]
    assert detail["name"] == "my-gateway-prod-my-server"
    exported = {key: detail[key] for key in config}
    exported["name"] = detail["name"].removeprefix(f"{fake_gateway.name}-{detail['stage']['name']}-")
    assert exported == config
    assert sync(exported) == {**created, "action": "updated"}
