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

import pytest
from ddf import G
from django.utils import timezone

from apigateway.apis.web.resource.serializers import ResourceInputSLZ
from apigateway.apis.web.resource.views import (
    BackendHostIsEmpty,
    BackendPathCheckApi,
    ResourceRetrieveUpdateDestroyApi,
)
from apigateway.apps.label.models import APILabel, ResourceLabel
from apigateway.apps.openapi.models import OpenAPIResourceSchema
from apigateway.apps.support.models import ResourceDoc
from apigateway.biz.resource import ResourceHandler, ResourcesSaver
from apigateway.core import constants
from apigateway.core.constants import BackendKindEnum, GatewayKindEnum, ResourceKindEnum, StageStatusEnum
from apigateway.core.models import (
    Backend,
    BackendConfig,
    Context,
    Gateway,
    Proxy,
    Release,
    ReleasedResource,
    Resource,
    ResourceVersion,
    Stage,
)
from apigateway.service.contexts import ResourceAuthContext
from apigateway.tests.utils.testing import require_value


class TestResourceListCreateApi:
    @pytest.mark.parametrize(
        ("query", "expected_order"),
        [
            ({}, [3, 2, 0, 1]),
            ({"order_by": ""}, [3, 2, 1, 0]),
            ({"order_by": "-updated_time"}, [3, 2, 0, 1]),
            ({"order_by": "updated_time"}, [1, 3, 2, 0]),
            ({"order_by": "-id"}, [3, 2, 1, 0]),
        ],
    )
    def test_list_paginates_tied_resources(self, request_view, fake_gateway, fake_backend, query, expected_order):
        resource_ids = []
        for i in range(4):
            resource = G(Resource, gateway=fake_gateway, name=f"echo_{i}", method="GET", path=f"/echo/{i}/")
            ResourceAuthContext().save(resource.id, ResourceHandler.get_default_auth_config())
            G(Proxy, resource=resource, backend=fake_backend)
            resource_ids.append(resource.id)

        # 三条同一时间更新的资源跨页，另一条用于验证主排序优先于 ID。
        now = timezone.now()
        Resource.objects.filter(gateway=fake_gateway).update(updated_time=now)
        Resource.objects.filter(id=resource_ids[1]).update(updated_time=now - timedelta(days=1))

        expected_ids = [resource_ids[i] for i in expected_order]
        for offset in (0, 2):
            response = request_view(
                method="GET",
                view_name="resource.list_create",
                path_params={"gateway_id": fake_gateway.id},
                data={**query, "limit": 2, "offset": offset},
            )
            assert response.status_code == 200
            assert [item["id"] for item in response.json()["data"]["results"]] == expected_ids[offset : offset + 2]

    def test_response_only_schema(self, request_view, fake_gateway, fake_backend):
        data = {
            "name": "echo",
            "description": "echo",
            "method": "GET",
            "path": "/echo/",
            "match_subpath": False,
            "enable_websocket": False,
            "is_public": True,
            "label_ids": [],
            "backend": {"id": fake_backend.id, "config": {"method": "GET", "path": "/echo/", "timeout": 30}},
            "auth_config": {
                "auth_verified_required": False,
                "app_verified_required": True,
                "resource_perm_required": True,
            },
            "openapi_schema": {"responses": {"200": {"description": "OK"}}},
        }
        created = request_view(
            method="POST", view_name="resource.list_create", path_params={"gateway_id": fake_gateway.id}, data=data
        )
        assert created.status_code == 201, created.json()
        resource = Resource.objects.get(gateway=fake_gateway, name="echo")
        path_params = {"gateway_id": fake_gateway.id, "id": resource.id}
        view_name = "resource.retrieve_update_destroy"
        detail = request_view(method="GET", view_name=view_name, path_params=path_params)
        assert detail.json()["data"]["schema"] == data["openapi_schema"]

        responses = {"204": {"description": "No Content"}}
        data["openapi_schema"] = {"parameters": [], "request_body": {}, "responses": responses}
        updated = request_view(method="PUT", view_name=view_name, path_params=path_params, data=data)
        assert updated.status_code == 204, updated.data
        detail = request_view(method="GET", view_name=view_name, path_params=path_params)
        assert detail.json()["data"]["schema"] == {"responses": responses}

    def test_create_list_and_retrieve_ai_resource(self, request_view, fake_gateway):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        backend = G(Backend, gateway=fake_gateway, kind=BackendKindEnum.AI.value, name="openai-primary")
        data = {
            "name": "chat_completions",
            "description": "chat",
            "kind": ResourceKindEnum.AI.value,
            "is_public": True,
            "method": "POST",
            "path": "/chat/completions",
            "match_subpath": False,
            "enable_websocket": False,
            "label_ids": [],
            "backend": {"id": backend.id, "config": {}},
            "auth_config": {
                "auth_verified_required": False,
                "app_verified_required": True,
                "resource_perm_required": True,
            },
        }

        created = request_view(
            method="POST",
            view_name="resource.list_create",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data=data,
        )

        assert created.status_code == 201, created.json()
        resource = Resource.objects.get(gateway=fake_gateway, name="chat_completions")
        assert resource.kind == ResourceKindEnum.AI.value
        proxy = Proxy.objects.get(resource=resource)
        assert proxy.backend == backend
        assert proxy.config == {}

        listed = request_view(
            method="GET",
            view_name="resource.list_create",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={"kind": ResourceKindEnum.AI.value},
        )
        assert [item["id"] for item in listed.json()["data"]["results"]] == [resource.id]
        assert listed.json()["data"]["results"][0]["kind"] == ResourceKindEnum.AI.value
        assert listed.json()["data"]["results"][0]["backend"] == {
            "id": backend.id,
            "name": backend.name,
            "kind": BackendKindEnum.AI.value,
        }

        retrieved = request_view(
            method="GET",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id, "id": resource.id},
            gateway=fake_gateway,
        )
        assert retrieved.json()["data"]["kind"] == ResourceKindEnum.AI.value
        assert retrieved.json()["data"]["backend"] == {"id": backend.id, "config": {}}

    def test_create_ai_resource_rejects_normal_gateway(self, request_view, fake_gateway):
        backend = G(Backend, gateway=fake_gateway, kind=BackendKindEnum.AI.value, name="openai-primary")
        response = request_view(
            method="POST",
            view_name="resource.list_create",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={
                "name": "chat_completions",
                "kind": ResourceKindEnum.AI.value,
                "method": "POST",
                "path": "/chat/completions",
                "match_subpath": False,
                "enable_websocket": False,
                "label_ids": [],
                "backend": {"id": backend.id, "config": {}},
                "auth_config": {},
            },
        )

        assert response.status_code == 400

    @pytest.mark.parametrize(
        "resource_kind, backend_kind, method",
        [
            (ResourceKindEnum.AI.value, BackendKindEnum.AI.value, "GET"),
            (ResourceKindEnum.AI.value, BackendKindEnum.STANDARD.value, "POST"),
            (ResourceKindEnum.STANDARD.value, BackendKindEnum.AI.value, "POST"),
        ],
    )
    def test_create_resource_rejects_invalid_kind_contract(
        self, request_view, fake_gateway, resource_kind, backend_kind, method
    ):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        backend = G(Backend, gateway=fake_gateway, kind=backend_kind)
        backend_config = (
            {}
            if resource_kind == ResourceKindEnum.AI.value
            else {"method": "POST", "path": "/chat/completions", "match_subpath": False, "timeout": 30}
        )

        response = request_view(
            method="POST",
            view_name="resource.list_create",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={
                "name": "chat_completions",
                "kind": resource_kind,
                "method": method,
                "path": "/chat/completions",
                "match_subpath": False,
                "enable_websocket": False,
                "label_ids": [],
                "backend": {"id": backend.id, "config": backend_config},
                "auth_config": {},
            },
        )

        assert response.status_code == 400

    @pytest.mark.parametrize(
        "data, expected",
        [
            (
                {},
                2,
            ),
            (
                {"path": "/echo/"},
                1,
            ),
            (
                {"method": "GET"},
                2,
            ),
            (
                {"keyword": "echo"},
                1,
            ),
        ],
    )
    def test_list(self, request_view, fake_gateway, fake_backend, data, expected):
        resource_1 = G(
            Resource,
            gateway=fake_gateway,
            path="/echo/",
            method="GET",
            name="echo",
            oauth2_public_client_enabled=True,
        )
        resource_2 = G(
            Resource,
            gateway=fake_gateway,
            path="/test/",
            method="GET",
            name="test",
            oauth2_personal_client_enabled=True,
        )
        auth_config = ResourceHandler.get_default_auth_config()
        ResourceAuthContext().save(resource_1.id, dict(auth_config, auth_verified_required=True))
        ResourceAuthContext().save(resource_2.id, dict(auth_config, auth_verified_required=False))
        G(Proxy, resource=resource_1, backend=fake_backend)
        G(Proxy, resource=resource_2, backend=fake_backend)

        resp = request_view(
            method="GET",
            view_name="resource.list_create",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )
        result = resp.json()
        assert resp.status_code == 200
        assert len(result["data"]["results"]) == expected
        resources = {resource["id"]: resource for resource in result["data"]["results"]}
        for resource in resources.values():
            assert {"auth_type", "oauth2_app_delegated_enabled"}.isdisjoint(resource["auth_config"])
        if resource_1.id in resources:
            assert resources[resource_1.id]["auth_config"]["oauth2_public_client_enabled"] is True
            assert resources[resource_1.id]["auth_config"]["oauth2_personal_client_enabled"] is False
            assert resources[resource_1.id]["auth_config"]["auth_verified_required"] is True
        if resource_2.id in resources:
            assert resources[resource_2.id]["auth_config"]["oauth2_public_client_enabled"] is False
            assert resources[resource_2.id]["auth_config"]["oauth2_personal_client_enabled"] is True
            assert resources[resource_2.id]["auth_config"]["auth_verified_required"] is False

    @pytest.mark.parametrize(
        "query, expected_names, expected_count",
        [
            ({"auth_type": "none"}, ["none"], 1),
            ({"auth_type": "app"}, ["app"], 1),
            ({"auth_type": "personal"}, ["all_user_methods", "personal"], 2),
            ({"auth_type": "public"}, ["all_user_methods", "public"], 2),
            ({"auth_type": "oauth"}, ["all_user_methods", "oauth"], 2),
            ({"auth_type": "personal,public"}, ["all_user_methods", "personal", "public"], 3),
            ({"auth_type": "personal,public", "limit": 1, "offset": 1}, ["personal"], 3),
            ({"auth_type": "app,oauth", "keyword": "oauth"}, ["oauth"], 1),
            (
                {"auth_type": ""},
                ["all_user_methods", "app", "legacy", "none", "oauth", "personal", "public", "user"],
                8,
            ),
        ],
    )
    def test_list_filter_by_auth_type(
        self, request_view, fake_gateway, fake_backend, query, expected_names, expected_count
    ):
        auth_context = ResourceAuthContext()
        for name, user, app, personal, public in [
            ("none", False, False, False, False),
            ("app", False, True, True, True),
            ("user", True, False, False, False),
            ("personal", True, False, True, False),
            ("public", True, False, False, True),
            ("oauth", True, True, False, False),
            ("all_user_methods", True, True, True, True),
            ("legacy", None, None, False, False),
        ]:
            resource = G(
                Resource,
                gateway=fake_gateway,
                name=name,
                path=f"/{name}/",
                oauth2_personal_client_enabled=personal,
                oauth2_public_client_enabled=public,
            )
            G(Proxy, resource=resource, backend=fake_backend)
            if user is not None:
                auth_context.save(
                    resource.id,
                    dict(
                        ResourceHandler.get_default_auth_config(),
                        auth_verified_required=user,
                        app_verified_required=app,
                    ),
                )

        response = request_view(
            method="GET",
            view_name="resource.list_create",
            path_params={"gateway_id": fake_gateway.id},
            data={"order_by": "name", **query},
        )

        assert response.status_code == 200, response.json()
        result = response.json()["data"]
        assert result["count"] == expected_count
        assert [resource["name"] for resource in result["results"]] == expected_names

    def test_list_rejects_invalid_auth_type(self, request_view, fake_gateway):
        response = request_view(
            method="GET",
            view_name="resource.list_create",
            path_params={"gateway_id": fake_gateway.id},
            data={"auth_type": "app,invalid"},
        )

        assert response.status_code == 400

    @pytest.mark.parametrize(
        "data",
        [
            {
                "name": "post_echo",
                "description": "desc",
                "is_public": True,
                "method": "POST",
                "path": "/echo/",
                "match_subpath": False,
                "label_ids": [],
                "backend": {
                    "config": {
                        "method": "GET",
                        "path": "/echo/",
                        "match_subpath": False,
                        "timeout": 30,
                    }
                },
                "auth_config": {
                    "auth_verified_required": True,
                    "app_verified_required": True,
                    "resource_perm_required": True,
                    "oauth2_public_client_enabled": True,
                    "oauth2_personal_client_enabled": False,
                },
            },
        ],
    )
    def test_create(self, request_view, fake_gateway, data):
        backend = G(Backend, gateway=fake_gateway)
        data["backend"]["id"] = backend.id

        resp = request_view(
            method="POST",
            view_name="resource.list_create",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )

        assert resp.status_code == 201

        resource = Resource.objects.get(gateway=fake_gateway, method=data["method"], path=data["path"])
        assert resource.is_public == data["is_public"]
        assert resource.match_subpath == data["match_subpath"]
        assert resource.oauth2_public_client_enabled is True
        assert resource.oauth2_personal_client_enabled is False

        proxy = Proxy.objects.get(resource=resource)
        assert proxy.backend_id == require_value(backend).id

        context = Context.objects.get(
            scope_type=constants.ContextScopeTypeEnum.RESOURCE.value,
            type=constants.ContextTypeEnum.RESOURCE_AUTH.value,
            scope_id=resource.id,
        )
        assert context.config == {
            "skip_auth_verification": False,
            "auth_verified_required": True,
            "app_verified_required": True,
            "resource_perm_required": True,
        }


class TestResourceRetrieveUpdateDestroyApi:
    @staticmethod
    def _prepare_update_target(resource: Resource) -> None:
        resource.name = "echo"
        resource.method = "GET"
        resource.path = "/echo/"
        resource.match_subpath = False
        resource.enable_websocket = False
        resource.save(
            update_fields=[
                "name",
                "method",
                "path",
                "match_subpath",
                "enable_websocket",
            ]
        )

        proxy = Proxy.objects.get(resource=resource)
        proxy.config = {
            "method": "GET",
            "path": "/echo/",
            "match_subpath": False,
            "timeout": 30,
        }
        proxy.save(update_fields=["_config"])

    @staticmethod
    def _make_update_data(resource: Resource, auth_config: dict) -> dict:
        proxy = Proxy.objects.get(resource=resource)
        return {
            "kind": resource.kind,
            "name": resource.name,
            "description": resource.description,
            "description_en": resource.description_en,
            "method": resource.method,
            "path": resource.path,
            "match_subpath": resource.match_subpath,
            "enable_websocket": resource.enable_websocket,
            "is_public": resource.is_public,
            "allow_apply_permission": resource.allow_apply_permission,
            "label_ids": list(ResourceLabel.objects.filter(resource=resource).values_list("api_label_id", flat=True)),
            "backend": {
                "id": proxy.backend_id,
                "config": proxy.config,
            },
            "auth_config": auth_config,
        }

    def test_update_recovers_a_proxy_without_a_backend(self, request_view, fake_resource):
        self._prepare_update_target(fake_resource)
        data = self._make_update_data(fake_resource, ResourceAuthContext().get_config_for_resource(fake_resource))
        Proxy.objects.filter(resource=fake_resource).update(backend=None)

        response = request_view(
            method="PUT",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_resource.gateway_id, "id": fake_resource.id},
            data=data,
        )

        assert response.status_code == 204, response.data
        assert Proxy.objects.get(resource=fake_resource).backend_id == data["backend"]["id"]

    def test_create_and_update_ai_resource_without_standard_transport_fields(self, request_view, fake_gateway):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        backend = G(Backend, gateway=fake_gateway, kind=BackendKindEnum.AI.value, name="openai-primary")
        data = {
            "name": "chat_completions",
            "description": "chat",
            "kind": ResourceKindEnum.AI.value,
            "is_public": True,
            "method": "POST",
            "path": "/chat/completions",
            "label_ids": [],
            "backend": {"id": backend.id, "config": {}},
            "auth_config": {},
        }

        created = request_view(
            method="POST",
            view_name="resource.list_create",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data=data,
        )
        resource = Resource.objects.get(gateway=fake_gateway, name="chat_completions")

        assert created.status_code == 201, created.json()
        assert resource.match_subpath is False
        assert resource.enable_websocket is False

        updated = request_view(
            method="PUT",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id, "id": resource.id},
            gateway=fake_gateway,
            data={**data, "is_public": False},
        )

        assert updated.status_code == 204, updated.json()
        resource.refresh_from_db()
        assert resource.is_public is False
        assert resource.match_subpath is False
        assert resource.enable_websocket is False

    def test_update_rejects_resource_kind_change(self, fake_resource, request_view):
        fake_gateway = fake_resource.gateway
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        backend = G(Backend, gateway=fake_gateway, kind=BackendKindEnum.AI.value, name="openai-primary")

        response = request_view(
            method="PUT",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id, "id": fake_resource.id},
            gateway=fake_gateway,
            data={
                "name": fake_resource.name,
                "kind": ResourceKindEnum.AI.value,
                "method": "POST",
                "path": fake_resource.path,
                "match_subpath": False,
                "enable_websocket": False,
                "label_ids": [],
                "backend": {"id": backend.id, "config": {}},
                "auth_config": {},
            },
        )

        assert response.status_code == 400

    def test_update_rejects_backend_kind_mismatch(self, fake_resource, request_view):
        fake_gateway = fake_resource.gateway
        original_backend_id = Proxy.objects.get(resource=fake_resource).backend_id
        backend = G(Backend, gateway=fake_gateway, kind=BackendKindEnum.AI.value, name="openai-primary")

        response = request_view(
            method="PUT",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id, "id": fake_resource.id},
            gateway=fake_gateway,
            data={
                "name": fake_resource.name,
                "kind": ResourceKindEnum.STANDARD.value,
                "method": fake_resource.method,
                "path": fake_resource.path,
                "match_subpath": False,
                "enable_websocket": False,
                "label_ids": [],
                "backend": {
                    "id": backend.id,
                    "config": {"method": "POST", "path": "/", "match_subpath": False, "timeout": 30},
                },
                "auth_config": {},
            },
        )

        assert response.status_code == 400
        assert Proxy.objects.get(resource=fake_resource).backend_id == original_backend_id

    def test_retrieve(self, fake_resource, request_view):
        fake_gateway = fake_resource.gateway
        fake_resource.oauth2_public_client_enabled = True
        fake_resource.oauth2_personal_client_enabled = True
        fake_resource.save(
            update_fields=[
                "oauth2_public_client_enabled",
                "oauth2_personal_client_enabled",
            ]
        )

        resp = request_view(
            method="GET",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id, "id": fake_resource.id},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["id"] == fake_resource.id
        assert result["data"]["auth_config"]["oauth2_public_client_enabled"] is True
        assert result["data"]["auth_config"]["oauth2_personal_client_enabled"] is True
        assert result["data"]["auth_config"]["auth_verified_required"] is True
        assert {"auth_type", "oauth2_app_delegated_enabled"}.isdisjoint(result["data"]["auth_config"])

    def test_retrieve_with_released_stages(self, fake_resource, request_view):
        fake_gateway = fake_resource.gateway
        resource_version = G(ResourceVersion, gateway=fake_gateway)
        G(
            ReleasedResource,
            gateway=fake_gateway,
            resource_version_id=resource_version.id,
            resource_id=fake_resource.id,
            resource_name=fake_resource.name,
            resource_method=fake_resource.method,
            resource_path=fake_resource.path,
            data={},
        )
        prod_stage = G(Stage, gateway=fake_gateway, name="prod", status=StageStatusEnum.ACTIVE.value)
        G(Release, gateway=fake_gateway, stage=prod_stage, resource_version=resource_version)
        offline_stage = G(Stage, gateway=fake_gateway, name="offline", status=StageStatusEnum.INACTIVE.value)
        G(Release, gateway=fake_gateway, stage=offline_stage, resource_version=resource_version)

        other_gateway = G(Gateway)
        other_stage = G(Stage, gateway=other_gateway, name="other", status=StageStatusEnum.ACTIVE.value)
        G(Release, gateway=other_gateway, stage=other_stage, resource_version=resource_version)

        resp = request_view(
            method="GET",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id, "id": fake_resource.id},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"]["released_stages"] == ["prod"]

    def test_update(self, request_view, fake_resource):
        fake_gateway = fake_resource.gateway
        backend = Backend.objects.filter(gateway=fake_gateway).first()

        data = {
            "name": "post_echo",
            "description": "desc",
            "is_public": True,
            "method": "POST",
            "path": "/echo/",
            "label_ids": [],
            "backend": {
                "id": require_value(backend).id,
                "config": {
                    "method": "GET",
                    "path": "/echo/",
                    "timeout": 30,
                },
            },
            "auth_config": {
                "auth_verified_required": True,
                "app_verified_required": True,
                "resource_perm_required": True,
                "oauth2_public_client_enabled": False,
                "oauth2_personal_client_enabled": True,
            },
        }

        resp = request_view(
            method="PUT",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id, "id": fake_resource.id},
            data=data,
        )

        assert resp.status_code == 204

        proxy = Proxy.objects.get(resource=fake_resource)
        assert proxy.backend_id == require_value(backend).id

        auth_config = ResourceAuthContext().get_config(fake_resource.id)
        assert auth_config == {
            "skip_auth_verification": False,
            "auth_verified_required": True,
            "app_verified_required": True,
            "resource_perm_required": True,
        }
        fake_resource.refresh_from_db()
        assert fake_resource.oauth2_public_client_enabled is False
        assert fake_resource.oauth2_personal_client_enabled is True

    @pytest.mark.parametrize(
        ("description_changed", "requested_websocket", "expected_websocket"),
        [
            pytest.param(False, None, True, id="auth-only"),
            pytest.param(True, None, True, id="auth-and-description"),
            pytest.param(False, False, False, id="explicitly-disabled"),
        ],
    )
    def test_update_auth_config_with_optional_websocket(
        self, request_view, fake_resource, description_changed, requested_websocket, expected_websocket
    ):
        self._prepare_update_target(fake_resource)
        fake_resource.enable_websocket = True
        fake_resource.save(update_fields=["enable_websocket"])
        data = self._make_update_data(fake_resource, {"resource_perm_required": False})
        if requested_websocket is None:
            data.pop("enable_websocket")
        else:
            data["enable_websocket"] = requested_websocket
        if description_changed:
            data["description"] = "Updated description"

        response = request_view(
            method="PUT",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_resource.gateway_id, "id": fake_resource.id},
            data=data,
            format="json",
        )

        assert response.status_code == 204, response.json()
        fake_resource.refresh_from_db()
        assert fake_resource.enable_websocket is expected_websocket
        assert fake_resource.description == data["description"]
        assert ResourceAuthContext().get_config(fake_resource.id)["resource_perm_required"] is False

    def test_update_preserves_omitted_oauth2_client_switches_without_marking_changed(
        self,
        request_view,
        fake_resource,
    ):
        self._prepare_update_target(fake_resource)
        fake_resource.oauth2_public_client_enabled = True
        fake_resource.oauth2_personal_client_enabled = True
        fake_resource.save(
            update_fields=[
                "oauth2_public_client_enabled",
                "oauth2_personal_client_enabled",
            ]
        )
        initial_updated_time = fake_resource.updated_time

        response = request_view(
            method="PUT",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_resource.gateway_id, "id": fake_resource.id},
            data=self._make_update_data(
                fake_resource,
                {
                    "auth_verified_required": True,
                    "app_verified_required": True,
                    "resource_perm_required": True,
                },
            ),
        )

        assert response.status_code == 204, response.json()
        fake_resource.refresh_from_db()
        assert fake_resource.oauth2_public_client_enabled is True
        assert fake_resource.oauth2_personal_client_enabled is True
        assert fake_resource.updated_time == initial_updated_time

    def test_update_validates_omitted_oauth2_switches_against_existing_values(
        self,
        request_view,
        fake_resource,
    ):
        self._prepare_update_target(fake_resource)
        fake_resource.oauth2_public_client_enabled = True
        fake_resource.save(update_fields=["oauth2_public_client_enabled"])

        response = request_view(
            method="PUT",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_resource.gateway_id, "id": fake_resource.id},
            data=self._make_update_data(
                fake_resource,
                {
                    "auth_verified_required": False,
                    "app_verified_required": True,
                    "resource_perm_required": True,
                },
            ),
        )

        assert response.status_code == 400
        fake_resource.refresh_from_db()
        assert fake_resource.oauth2_public_client_enabled is True

    def test_update_preserves_omitted_auth_and_public_settings(self, request_view, fake_resource):
        self._prepare_update_target(fake_resource)
        ResourceAuthContext().save(
            fake_resource.id,
            {
                "skip_auth_verification": False,
                "auth_verified_required": True,
                "app_verified_required": False,
                "resource_perm_required": False,
            },
        )
        Resource.objects.filter(id=fake_resource.id).update(is_public=False, allow_apply_permission=False)
        fake_resource.refresh_from_db()
        data = self._make_update_data(fake_resource, {})
        data["description"] = "changed"
        data.pop("is_public")
        data.pop("allow_apply_permission")

        response = request_view(
            method="PUT",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_resource.gateway_id, "id": fake_resource.id},
            data=data,
        )

        assert response.status_code == 204, response.json()
        auth_config = ResourceAuthContext().get_config(fake_resource.id)
        assert auth_config["auth_verified_required"] is True
        assert auth_config["app_verified_required"] is False
        assert auth_config["resource_perm_required"] is False
        fake_resource.refresh_from_db()
        assert fake_resource.description == "changed"
        assert fake_resource.is_public is False
        assert fake_resource.allow_apply_permission is False

    def test_update_normalizes_auth_hierarchy_and_ignores_derived_fields(self, request_view, fake_resource):
        self._prepare_update_target(fake_resource)
        data = self._make_update_data(
            fake_resource,
            {
                "auth_type": "none",
                "oauth2_app_delegated_enabled": True,
                "auth_verified_required": True,
                "app_verified_required": False,
                "resource_perm_required": True,
            },
        )
        data["is_public"] = True
        data["allow_apply_permission"] = True

        response = request_view(
            method="PUT",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_resource.gateway_id, "id": fake_resource.id},
            data=data,
        )

        assert response.status_code == 204, response.json()
        assert ResourceAuthContext().get_config(fake_resource.id) == {
            "skip_auth_verification": False,
            "auth_verified_required": True,
            "app_verified_required": False,
            "resource_perm_required": False,
        }
        fake_resource.refresh_from_db()
        assert fake_resource.is_public is True
        assert fake_resource.allow_apply_permission is False

    def test_update_normalizes_unchanged_legacy_auth_settings(self, request_view, fake_resource):
        self._prepare_update_target(fake_resource)
        auth_config = {
            "skip_auth_verification": False,
            "auth_verified_required": True,
            "app_verified_required": False,
            "resource_perm_required": True,
        }
        ResourceAuthContext().save(fake_resource.id, auth_config)
        fake_resource.is_public = True
        fake_resource.allow_apply_permission = True
        fake_resource.save(update_fields=["is_public", "allow_apply_permission"])

        response = request_view(
            method="PUT",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_resource.gateway_id, "id": fake_resource.id},
            data=self._make_update_data(fake_resource, auth_config),
        )

        assert response.status_code == 204, response.json()
        assert ResourceAuthContext().get_config(fake_resource.id)["resource_perm_required"] is False
        fake_resource.refresh_from_db()
        assert fake_resource.allow_apply_permission is False

    def test_destroy(self, request_view, fake_resource):
        fake_gateway = fake_resource.gateway

        resp = request_view(
            method="DELETE",
            view_name="resource.retrieve_update_destroy",
            path_params={"gateway_id": fake_gateway.id, "id": fake_resource.id},
        )
        assert resp.status_code == 204
        assert not Resource.objects.filter(id=fake_resource.id).exists()
        assert not Proxy.objects.filter(resource=fake_resource)
        assert not Context.objects.filter(type="resource", scope_id=fake_resource.id)

    @pytest.mark.parametrize(
        "data",
        [
            {
                "name": "test",
                "description": "desc",
                "path": "/e/",
                "method": "GET",
                "match_subpath": False,
                "enable_websocket": False,
                "auth_config": {
                    "skip_auth_verification": False,
                    "auth_verified_required": True,
                    "app_verified_required": True,
                    "resource_perm_required": True,
                },
                "is_public": True,
                "allow_apply_permission": True,
                "label_ids": [],
                "backend": {
                    "name": "default",
                    "config": {"method": "GET", "path": "/e/", "match_subpath": False, "timeout": 0},
                },
            },
        ],
    )
    def test_check_if_changed(self, request_view, fake_gateway, data):
        backend = G(Backend, gateway=fake_gateway, name="default")
        label_a = G(APILabel, gateway=fake_gateway, name="aaa")
        label_b = G(APILabel, gateway=fake_gateway, name="bbb")
        label_c = G(APILabel, gateway=fake_gateway, name="ccc")

        data["backend"]["id"] = backend.id
        data["label_ids"] = [label_a.id, label_b.id]

        slz = ResourceInputSLZ(
            data=data,
            context={
                "gateway": fake_gateway,
                "stages": Stage.objects.filter(gateway=fake_gateway),
            },
        )
        slz.is_valid(raise_exception=True)

        saver = ResourcesSaver.from_resources(
            gateway=fake_gateway,
            resources=[slz.validated_data],
            username="root",
        )

        resources = saver.save()
        instance = resources[0]

        view = ResourceRetrieveUpdateDestroyApi()

        slz.validated_data["name"] = "test2"
        assert view._check_if_changed(slz.validated_data, instance)

        slz.validated_data["name"] = "test"
        slz.validated_data["auth_config"]["resource_perm_required"] = False
        assert view._check_if_changed(slz.validated_data, instance)

        slz.validated_data["name"] = "test"
        slz.validated_data["auth_config"]["resource_perm_required"] = True
        slz.validated_data["backend_config"]["path"] = "/ee/"
        assert view._check_if_changed(slz.validated_data, instance)

        slz.validated_data["name"] = "test"
        slz.validated_data["auth_config"]["resource_perm_required"] = True
        slz.validated_data["backend_config"]["path"] = "/e/"
        slz.validated_data["label_ids"] = [label_c.id, label_b.id, label_a.id]
        assert view._check_if_changed(slz.validated_data, instance)


class TestResourceBatchUpdateDestroyApi:
    @pytest.mark.parametrize("label_update_flag", [False, "false", None])
    @pytest.mark.parametrize("label_kind", ["foreign", "mixed", "missing"])
    def test_update_without_labels_ignores_invalid_label_ids(
        self, mocker, request_view, fake_resource, fake_resource1, label_kind, label_update_flag
    ):
        gateway = fake_resource.gateway
        local_label = G(APILabel, gateway=gateway)
        foreign_label = G(APILabel)
        invalid_label_id = foreign_label.id
        if label_kind == "missing":
            foreign_label.delete()
        resource_ids = [fake_resource.id, fake_resource1.id]
        for resource in [fake_resource, fake_resource1]:
            G(ResourceLabel, resource=resource, api_label=local_label)
        labels_before = list(ResourceLabel.objects.order_by("id").values())
        update_labels = mocker.patch("apigateway.apis.web.resource.views.ResourceHandler.batch_update_resource_labels")
        record_audit = mocker.patch("apigateway.apis.web.resource.views.Auditor.record_resource_op_success")
        data = {
            "ids": resource_ids,
            "is_public": not fake_resource.is_public,
            "allow_apply_permission": False,
            "label_ids": [local_label.id, invalid_label_id] if label_kind == "mixed" else [invalid_label_id],
        }
        if label_update_flag is not None:
            data["is_update_labels"] = label_update_flag

        response = request_view(
            method="PUT",
            view_name="resource.batch_update_destroy",
            path_params={"gateway_id": gateway.id},
            data=data,
        )

        assert response.status_code == 204
        for resource in [fake_resource, fake_resource1]:
            resource.refresh_from_db()
            assert resource.is_public == data["is_public"]
            assert resource.allow_apply_permission is False
        assert list(ResourceLabel.objects.order_by("id").values()) == labels_before
        update_labels.assert_not_called()
        record_audit.assert_called_once()

    @pytest.mark.parametrize("label_kind", ["foreign", "local_first", "foreign_first", "missing"])
    def test_update_rejects_invalid_labels_without_writes(
        self, mocker, request_view, fake_resource, fake_resource1, label_kind
    ):
        gateway = fake_resource.gateway
        old_label = G(APILabel, gateway=gateway)
        local_label = G(APILabel, gateway=gateway)
        foreign_label = G(APILabel)
        invalid_label_id = foreign_label.id
        if label_kind == "missing":
            foreign_label.delete()
        resource_ids = [fake_resource.id, fake_resource1.id]
        for resource in [fake_resource, fake_resource1]:
            G(ResourceLabel, resource=resource, api_label=old_label)
        resources_before = list(Resource.objects.filter(id__in=resource_ids).order_by("id").values())
        labels_before = list(ResourceLabel.objects.order_by("id").values())
        record_audit = mocker.patch("apigateway.apis.web.resource.views.Auditor.record_resource_op_success")
        label_ids = {
            "foreign": [invalid_label_id],
            "local_first": [local_label.id, invalid_label_id],
            "foreign_first": [invalid_label_id, local_label.id],
            "missing": [invalid_label_id],
        }[label_kind]

        response = request_view(
            method="PUT",
            view_name="resource.batch_update_destroy",
            path_params={"gateway_id": gateway.id},
            data={
                "ids": resource_ids,
                "is_public": not fake_resource.is_public,
                "allow_apply_permission": not fake_resource.allow_apply_permission,
                "is_update_labels": True,
                "label_ids": label_ids,
            },
        )

        assert response.status_code == 400
        assert list(Resource.objects.filter(id__in=resource_ids).order_by("id").values()) == resources_before
        assert list(ResourceLabel.objects.order_by("id").values()) == labels_before
        record_audit.assert_not_called()

    def test_update(self, request_view, fake_resource):
        data = {
            "ids": [fake_resource.id],
            "is_public": True,
            "allow_apply_permission": True,
        }

        resp = request_view(
            method="PUT",
            view_name="resource.batch_update_destroy",
            path_params={"gateway_id": fake_resource.gateway.id},
            data=data,
        )

        assert resp.status_code == 204

        resource = Resource.objects.get(id=fake_resource.id)
        assert resource.is_public == data["is_public"]
        assert resource.allow_apply_permission == data["allow_apply_permission"]

    def test_update_writes_allow_apply_permission_only_for_resources_checking_permission(
        self, mocker, request_view, fake_resource, fake_resource1
    ):
        ResourceHandler.save_auth_config(fake_resource1.id, {"resource_perm_required": False})
        mock_record = mocker.patch("apigateway.apis.web.resource.views.Auditor.record_resource_op_success")

        resp = request_view(
            method="PUT",
            view_name="resource.batch_update_destroy",
            path_params={"gateway_id": fake_resource.gateway.id},
            data={
                "ids": [fake_resource.id, fake_resource1.id],
                "is_public": True,
                "allow_apply_permission": True,
            },
        )

        assert resp.status_code == 204
        assert Resource.objects.get(id=fake_resource.id).allow_apply_permission is True
        assert Resource.objects.get(id=fake_resource1.id).allow_apply_permission is False
        assert Resource.objects.get(id=fake_resource1.id).is_public is True
        data_after = mock_record.call_args.kwargs["data_after"]
        assert data_after["allow_apply_permission"] is True
        assert data_after["allow_apply_permission_result"] == {
            "true": [fake_resource.id],
            "false": [fake_resource1.id],
        }

    def test_update_disables_allow_apply_permission_when_not_public(self, request_view, fake_resource):
        resp = request_view(
            method="PUT",
            view_name="resource.batch_update_destroy",
            path_params={"gateway_id": fake_resource.gateway.id},
            data={"ids": [fake_resource.id], "is_public": False, "allow_apply_permission": True},
        )

        assert resp.status_code == 204
        resource = Resource.objects.get(id=fake_resource.id)
        assert resource.is_public is False
        assert resource.allow_apply_permission is False

    def test_update_bumps_updated_time(self, request_view, fake_resource):
        stale_updated_time = timezone.now() - timedelta(minutes=5)
        Resource.objects.filter(id=fake_resource.id).update(updated_time=stale_updated_time)
        fake_resource.refresh_from_db()

        resp = request_view(
            method="PUT",
            view_name="resource.batch_update_destroy",
            path_params={"gateway_id": fake_resource.gateway.id},
            data={
                "ids": [fake_resource.id],
                "is_public": True,
                "allow_apply_permission": True,
            },
        )

        assert resp.status_code == 204
        fake_resource.refresh_from_db()
        assert fake_resource.updated_time > stale_updated_time

    def test_update_label_add(self, request_view, fake_resource, fake_resource1, fake_gateway):
        label_1 = G(APILabel, gateway=fake_gateway, name="test")
        label_2 = G(APILabel, gateway=fake_gateway, name="test1")
        data = {
            "ids": [fake_resource.id, fake_resource1.id],
            "is_public": True,
            "allow_apply_permission": True,
            "is_update_labels": True,
            "label_ids": [label_1.id, label_2.id],
        }

        resp = request_view(
            method="PUT",
            view_name="resource.batch_update_destroy",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )
        assert resp.status_code == 204

        resp = request_view(
            method="GET",
            view_name="resource.list_create",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )
        result = resp.json()
        assert resp.status_code == 200
        assert result["data"]["results"][0]["labels"] == [
            {"id": label_1.id, "name": label_1.name},
            {"id": label_2.id, "name": label_2.name},
        ]
        assert result["data"]["results"][1]["labels"] == [
            {"id": label_1.id, "name": label_1.name},
            {"id": label_2.id, "name": label_2.name},
        ]

    def test_update_label_delete(self, request_view, fake_resource, fake_resource1, fake_gateway):
        label_1 = G(APILabel, gateway=fake_gateway, name="test")
        label_2 = G(APILabel, gateway=fake_gateway, name="test1")
        # 将标签绑定上资源
        G(ResourceLabel, resource=fake_resource, api_label=label_1)
        G(ResourceLabel, resource=fake_resource, api_label=label_2)
        G(ResourceLabel, resource=fake_resource1, api_label=label_1)
        G(ResourceLabel, resource=fake_resource1, api_label=label_2)
        data = {
            "ids": [fake_resource.id, fake_resource1.id],
            "is_public": True,
            "allow_apply_permission": True,
            "is_update_labels": True,
            "label_ids": [],
        }

        resp = request_view(
            method="PUT",
            view_name="resource.batch_update_destroy",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )
        assert resp.status_code == 204

        resp = request_view(
            method="GET",
            view_name="resource.list_create",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )
        result = resp.json()
        assert resp.status_code == 200
        assert result["data"]["results"][0]["labels"] == []
        assert result["data"]["results"][1]["labels"] == []

    def test_update_label_update(self, request_view, fake_resource, fake_resource1, fake_gateway):
        label_a = G(APILabel, gateway=fake_gateway, name="A")
        label_b = G(APILabel, gateway=fake_gateway, name="B")
        label_c = G(APILabel, gateway=fake_gateway, name="C")
        # 将标签绑定上资源
        G(ResourceLabel, resource=fake_resource, api_label=label_a)
        G(ResourceLabel, resource=fake_resource, api_label=label_b)
        G(ResourceLabel, resource=fake_resource1, api_label=label_a)
        G(ResourceLabel, resource=fake_resource1, api_label=label_b)
        data = {
            "ids": [fake_resource.id, fake_resource1.id],
            "is_public": True,
            "allow_apply_permission": True,
            "is_update_labels": True,
            "label_ids": [label_b.id, label_c.id],
        }

        resp = request_view(
            method="PUT",
            view_name="resource.batch_update_destroy",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )
        assert resp.status_code == 204

        resp = request_view(
            method="GET",
            view_name="resource.list_create",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )
        result = resp.json()
        assert resp.status_code == 200
        assert result["data"]["results"][0]["labels"] == [
            {"id": label_b.id, "name": label_b.name},
            {"id": label_c.id, "name": label_c.name},
        ]
        assert result["data"]["results"][1]["labels"] == [
            {"id": label_b.id, "name": label_b.name},
            {"id": label_c.id, "name": label_c.name},
        ]

    def test_destroy(self, request_view, fake_resource):
        data = {
            "ids": [fake_resource.id],
        }

        resp = request_view(
            method="DELETE",
            view_name="resource.batch_update_destroy",
            path_params={"gateway_id": fake_resource.gateway.id},
            data=data,
        )

        assert resp.status_code == 204
        assert not Resource.objects.filter(id__in=data["ids"]).exists()


class TestResourceLabelUpdateApi:
    def test_update(self, request_view, fake_resource):
        fake_gateway = fake_resource.gateway
        initial_updated_time = fake_resource.updated_time
        label_1 = G(APILabel, gateway=fake_gateway)
        label_2 = G(APILabel, gateway=fake_gateway)

        assert initial_updated_time is not None and initial_updated_time <= timezone.now()
        resp = request_view(
            method="PUT",
            view_name="resource.label.update",
            path_params={"gateway_id": fake_gateway.id, "resource_id": fake_resource.id},
            data={
                "label_ids": [label_1.id],
            },
        )
        assert resp.status_code == 204
        assert ResourceLabel.objects.filter(resource=fake_resource).count() == 1
        fake_resource.refresh_from_db()
        assert fake_resource.updated_time > initial_updated_time

        initial_updated_time = fake_resource.updated_time
        resp = request_view(
            method="PUT",
            view_name="resource.label.update",
            path_params={"gateway_id": fake_gateway.id, "resource_id": fake_resource.id},
            data={
                "label_ids": [label_1.id, label_2.id],
            },
        )
        assert resp.status_code == 204
        assert ResourceLabel.objects.filter(resource=fake_resource).count() == 2
        fake_resource.refresh_from_db()
        assert fake_resource.updated_time > initial_updated_time

        initial_updated_time = fake_resource.updated_time
        resp = request_view(
            method="PUT",
            view_name="resource.label.update",
            path_params={"gateway_id": fake_gateway.id, "resource_id": fake_resource.id},
            data={
                "label_ids": [label_2.id],
            },
        )
        assert resp.status_code == 204
        assert ResourceLabel.objects.filter(resource=fake_resource).count() == 1
        fake_resource.refresh_from_db()
        assert fake_resource.updated_time > initial_updated_time


class TestResourceImportCheckApi:
    @pytest.mark.parametrize(
        "data, expected",
        [
            (
                {
                    "content": json.dumps(
                        {
                            "swagger": "2.0",
                            "basePath": "/",
                            "info": {
                                "version": "0.1",
                                "title": "API Gateway Swagger",
                            },
                            "schemes": ["http"],
                            "paths": {
                                "/http/get/mapping/{userId}": {
                                    "get": {
                                        "operationId": "http_get_mapping_user_id",
                                        "description": "test",
                                        "parameters": [
                                            {
                                                "name": "userId",
                                                "in": "path",
                                                "description": "ID of User",
                                                "required": True,
                                                "type": "integer",
                                                "format": "int64",
                                            }
                                        ],
                                        "tags": ["pet"],
                                        "schemes": ["http"],
                                        "x-bk-apigateway-resource": {
                                            "isPublic": True,
                                            "allowApplyPermission": True,
                                            "matchSubpath": True,
                                            "backend": {
                                                "name": "default",
                                                "type": "HTTP",
                                                "method": "get",
                                                "path": "/hello/",
                                                "matchSubpath": True,
                                                "timeout": 30,
                                            },
                                        },
                                    },
                                }
                            },
                        }
                    ),
                },
                [
                    {
                        "id": None,
                        "kind": "standard",
                        "name": "http_get_mapping_user_id",
                        "description": "test",
                        "description_en": None,
                        "method": "GET",
                        "path": "/http/get/mapping/{userId}",
                        "path_display": "/http/get/mapping/{userId}/*",
                        "match_subpath": True,
                        "is_public": True,
                        "allow_apply_permission": True,
                        "doc": [],
                        "enable_websocket": False,
                        "auth_config": {
                            "auth_verified_required": True,
                            "app_verified_required": True,
                            "resource_perm_required": True,
                            "oauth2_public_client_enabled": False,
                            "oauth2_personal_client_enabled": False,
                        },
                        "backend": {
                            "name": "default",
                            "config": {"method": "GET", "path": "/hello/", "match_subpath": True, "timeout": 30},
                        },
                        "labels": ["pet"],
                        "openapi_schema": {
                            "version": "OpenAPIV2.0",
                            "parameters": [
                                {
                                    "name": "userId",
                                    "in": "path",
                                    "required": True,
                                    "description": "ID of User",
                                    "schema": {"type": "integer", "format": "int64"},
                                }
                            ],
                        },
                        "plugin_configs": None,
                    }
                ],
            ),
            (
                {
                    "doc_language": "zh",
                    "content": json.dumps(
                        {
                            "swagger": "2.0",
                            "basePath": "/",
                            "info": {
                                "version": "0.1",
                                "title": "API Gateway Swagger",
                            },
                            "schemes": ["http"],
                            "paths": {
                                "/http/get/mapping/{userId}": {
                                    "get": {
                                        "operationId": "http_get_mapping_user_id",
                                        "description": "test",
                                        "tags": ["pet"],
                                        "schemes": ["http"],
                                        "x-bk-apigateway-resource": {
                                            "isPublic": True,
                                            "allowApplyPermission": True,
                                            "matchSubpath": False,
                                            "backend": {
                                                "name": "default",
                                                "type": "HTTP",
                                                "method": "get",
                                                "path": "/hello/",
                                                "matchSubpath": False,
                                                "timeout": 30,
                                            },
                                        },
                                    },
                                }
                            },
                        }
                    ),
                },
                [
                    {
                        "id": None,
                        "kind": "standard",
                        "name": "http_get_mapping_user_id",
                        "description": "test",
                        "description_en": None,
                        "method": "GET",
                        "path": "/http/get/mapping/{userId}",
                        "path_display": "/http/get/mapping/{userId}",
                        "match_subpath": False,
                        "is_public": True,
                        "allow_apply_permission": True,
                        "doc": [],
                        "enable_websocket": False,
                        "auth_config": {
                            "auth_verified_required": True,
                            "app_verified_required": True,
                            "resource_perm_required": True,
                            "oauth2_public_client_enabled": False,
                            "oauth2_personal_client_enabled": False,
                        },
                        "backend": {
                            "name": "default",
                            "config": {"method": "GET", "path": "/hello/", "match_subpath": False, "timeout": 30},
                        },
                        "labels": ["pet"],
                        "openapi_schema": {
                            "version": "OpenAPIV2.0",
                            "parameters": [
                                {
                                    "name": "userId",
                                    "in": "path",
                                    "required": True,
                                    "description": "",
                                    "schema": {"type": "string"},
                                }
                            ],
                        },
                        "plugin_configs": None,
                    }
                ],
            ),
            (
                {
                    "doc_language": "zh",
                    "content": json.dumps(
                        {
                            "swagger": "2.0",
                            "basePath": "/",
                            "info": {
                                "version": "0.1",
                                "title": "API Gateway Swagger",
                            },
                            "schemes": ["http"],
                            "paths": {
                                "/http/get/mapping/list": {
                                    "get": {
                                        "operationId": "http_get_mapping_list",
                                        "description": "test",
                                        "tags": ["pet"],
                                        "schemes": ["http"],
                                        "x-bk-apigateway-resource": {
                                            "isPublic": True,
                                            "allowApplyPermission": True,
                                            "matchSubpath": False,
                                            "noneSchema": True,
                                            "backend": {
                                                "name": "default",
                                                "type": "HTTP",
                                                "method": "get",
                                                "path": "/hello/",
                                                "matchSubpath": False,
                                                "timeout": 30,
                                            },
                                        },
                                    },
                                }
                            },
                        }
                    ),
                },
                [
                    {
                        "id": None,
                        "kind": "standard",
                        "name": "http_get_mapping_list",
                        "description": "test",
                        "description_en": None,
                        "method": "GET",
                        "path": "/http/get/mapping/list",
                        "path_display": "/http/get/mapping/list",
                        "match_subpath": False,
                        "is_public": True,
                        "allow_apply_permission": True,
                        "doc": [],
                        "enable_websocket": False,
                        "auth_config": {
                            "auth_verified_required": True,
                            "app_verified_required": True,
                            "resource_perm_required": True,
                            "oauth2_public_client_enabled": False,
                            "oauth2_personal_client_enabled": False,
                        },
                        "backend": {
                            "name": "default",
                            "config": {"method": "GET", "path": "/hello/", "match_subpath": False, "timeout": 30},
                        },
                        "labels": ["pet"],
                        "openapi_schema": {
                            "version": "OpenAPIV2.0",
                            "none_schema": True,
                        },
                        "plugin_configs": None,
                    }
                ],
            ),
        ],
    )
    def test_post(self, request_view, fake_gateway, data, expected):
        G(Backend, gateway=fake_gateway, name="default")
        resp = request_view(
            method="POST",
            view_name="resource.import.check",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )
        result = resp.json()

        assert resp.status_code == 200
        for item in expected:
            item.update(is_deprecated=False, deprecated_note="")
        assert result["data"] == expected

    def test_post_ai_resource(self, request_view, fake_gateway):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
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
                            "x-bk-apigateway-resource": {
                                "kind": "ai",
                                "backend": {"name": "openai-primary"},
                            },
                        }
                    }
                },
            }
        )

        response = request_view(
            method="POST",
            view_name="resource.import.check",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={"content": content},
        )

        assert response.status_code == 200, response.json()
        item = response.json()["data"][0]
        assert item["kind"] == ResourceKindEnum.AI.value
        assert item["backend"] == {"name": "openai-primary", "config": None}

        backend = item.pop("backend")
        item["backend_name"] = backend["name"]
        item["backend_config"] = None
        import_response = request_view(
            method="POST",
            view_name="resource.import",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={"import_resources": [item]},
        )
        assert import_response.status_code == 204, import_response.json()


class TestResourceImportApi:
    @pytest.mark.parametrize("language", ["zh", "en"])
    @pytest.mark.parametrize("version_key, version", [("swagger", "2.0"), ("openapi", "3.0.1"), ("openapi", "3.1.0")])
    def test_preview_matches_saved_doc_from_checked_resource(
        self, request_view, fake_gateway, fake_default_backend, mocker, language, version_key, version
    ):
        parameter = {"in": "query", "name": "username", "required": True, "description": "User name"}
        response = {"description": "Success"}
        response_schema = {"type": "object", "properties": {"result": {"type": "string"}}}
        if version_key == "swagger":
            parameter["type"] = "string"
            response["schema"] = response_schema
        else:
            parameter["schema"] = {"type": "string"}
            response["content"] = {"application/json": {"schema": response_schema}}
        raw_openapi = {
            version_key: version,
            "info": {"title": "Users", "version": "1.0"},
            "paths": {
                "/users": {
                    "get": {
                        "operationId": "list_users",
                        "description": "List users",
                        "parameters": [parameter],
                        "responses": {"200": response},
                    }
                }
            },
        }
        checked = request_view(
            method="POST",
            view_name="resource.import.check",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={"content": json.dumps(raw_openapi)},
        )
        assert checked.status_code == 200, checked.json()
        resource_data = checked.json()["data"][0]
        backend = resource_data.pop("backend")
        resource_data["backend_name"] = backend["name"]
        resource_data["backend_config"] = backend["config"]
        mocker.patch(
            "apigateway.biz.resource_doc.importer.parsers.OpenAPIImportManager.load_from_content",
            side_effect=AssertionError("checked resource DTOs must not be imported again"),
        )
        mocker.patch(
            "apigateway.biz.resource_doc.importer.parsers.OpenAPIExportManager.export_openapi",
            side_effect=AssertionError("checked resource DTOs must be passed as structured OpenAPI"),
        )

        preview = request_view(
            method="POST",
            view_name="resource.doc.preview",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={"review_resource": resource_data, "doc_language": language},
        )
        assert preview.status_code == 200, preview.json()
        assert not Resource.objects.filter(gateway=fake_gateway, name="list_users").exists()
        imported = request_view(
            method="POST",
            view_name="resource.import",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={"import_resources": [resource_data], "doc_language": language},
        )

        assert imported.status_code == 204, imported.json()
        resource = Resource.objects.get(gateway=fake_gateway, name="list_users")
        assert (resource.method, resource.path) == ("GET", "/users")
        assert OpenAPIResourceSchema.objects.get(resource=resource).schema == resource_data["openapi_schema"]
        saved_doc = ResourceDoc.objects.get(gateway=fake_gateway, resource_id=resource.id, language=language)
        assert saved_doc.content == preview.json()["data"]["doc"]
        for text in ("List users", "username", "result"):
            assert text in require_value(saved_doc.content)

    def test_post_ai_resource(self, request_view, fake_gateway, mocker):
        fake_gateway.kind = GatewayKindEnum.AI.value
        fake_gateway.save()
        backend = G(Backend, gateway=fake_gateway, name="openai-primary", kind=BackendKindEnum.AI.value)
        parse_openapi_doc = mocker.patch(
            "apigateway.apis.web.resource.views.OpenAPIParser.parse",
            side_effect=AssertionError("resource import docs should be generated from resource data"),
        )

        response = request_view(
            method="POST",
            view_name="resource.import",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={
                "import_resources": [
                    {
                        "kind": "ai",
                        "name": "chat",
                        "description": "",
                        "method": "POST",
                        "path": "/chat",
                        "match_subpath": False,
                        "enable_websocket": False,
                        "auth_config": {},
                        "backend_name": backend.name,
                        "backend_config": None,
                    }
                ],
                "doc_language": "zh",
            },
        )

        assert response.status_code == 204, response.json()
        parse_openapi_doc.assert_not_called()
        resource = Resource.objects.get(gateway=fake_gateway, name="chat")
        assert resource.kind == ResourceKindEnum.AI.value
        assert Proxy.objects.get(resource=resource).config == {}
        assert ResourceDoc.objects.filter(gateway=fake_gateway, resource_id=resource.id, language="zh").exists()

    @pytest.mark.parametrize(
        "data, expected",
        [
            (
                {
                    "import_resources": [
                        {
                            "id": None,
                            "name": "import_r_user_2",
                            "description": "test",
                            "description_en": None,
                            "method": "GET",
                            "path": "/import/r/{user}/",
                            "match_subpath": False,
                            "is_public": True,
                            "allow_apply_permission": True,
                            "doc": [],
                            "auth_config": {
                                "auth_verified_required": True,
                                "app_verified_required": True,
                                "resource_perm_required": True,
                            },
                            "backend_name": "default",
                            "backend_config": {
                                "method": "GET",
                                "path": "/hello/",
                                "match_subpath": False,
                                "timeout": 30,
                            },
                            "labels": ["pet"],
                            "openapi_schema": {},
                            "plugin_configs": None,
                        },
                        {
                            "id": None,
                            "name": "import_any_user_2",
                            "description": "test",
                            "description_en": None,
                            "method": "ANY",
                            "path": "/import/any/{user}/2/",
                            "match_subpath": False,
                            "is_public": True,
                            "allow_apply_permission": True,
                            "doc": [],
                            "auth_config": {
                                "auth_verified_required": True,
                                "app_verified_required": True,
                                "resource_perm_required": True,
                            },
                            "backend_name": "default",
                            "backend_config": {
                                "method": "ANY",
                                "path": "/hello/",
                                "match_subpath": False,
                                "timeout": 30,
                            },
                            "labels": [],
                            "openapi_schema": {},
                            "plugin_configs": None,
                        },
                    ]
                },
                2,
            )
        ],
    )
    def test_post(self, request_view, fake_gateway, data, expected):
        G(Backend, gateway=fake_gateway, name="default")

        resp = request_view(
            method="POST",
            view_name="resource.import",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )

        assert resp.status_code == 204
        assert Resource.objects.filter(gateway=fake_gateway).count() == expected


class TestResourceExportApi:
    @pytest.mark.parametrize(
        ("params", "expected_paths"),
        [
            ({}, ["/second/", "/first/"]),
            ({"resource_filter_condition": {}}, ["/first/", "/second/"]),
        ],
    )
    def test_filtered_export_order(self, request_view, fake_gateway, fake_backend, params, expected_paths):
        for name in ("first", "second"):
            resource = G(Resource, gateway=fake_gateway, name=name, method="GET", path=f"/{name}/")
            ResourceAuthContext().save(resource.id, ResourceHandler.get_default_auth_config())
            G(Proxy, resource=resource, backend=fake_backend, _config=json.dumps({"method": "GET", "path": "/"}))

        # 传入筛选条件时序列化器补齐默认排序，省略整个筛选条件时查询按 ID 降序。
        Resource.objects.filter(gateway=fake_gateway, name="second").update(
            updated_time=timezone.now() - timedelta(days=1)
        )
        response = request_view(
            method="POST",
            view_name="resource.export",
            path_params={"gateway_id": fake_gateway.id},
            data={"export_type": "filtered", "file_type": "json", **params},
        )
        assert response.status_code == 200
        content = json.loads(b"".join(response.streaming_content))
        assert list(content["paths"]) == expected_paths

    @pytest.mark.parametrize(
        "data",
        [
            {"export_type": "all", "file_type": "yaml"},
            {"export_type": "filtered", "file_type": "json"},
            {"export_type": "selected", "file_type": "yaml"},
        ],
    )
    def test_post(self, request_view, fake_resource, data):
        fake_gateway = fake_resource.gateway
        label = G(APILabel, gateway=fake_gateway)
        G(ResourceLabel, resource=fake_resource, api_label=label)

        resp = request_view(
            method="POST",
            view_name="resource.export",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )

        assert resp.status_code == 200

    def test_exported_oauth2_client_settings_can_be_imported(self, request_view, fake_resource):
        fake_gateway = fake_resource.gateway
        fake_resource.method = "GET"
        fake_resource.path = "/users"
        fake_resource.oauth2_public_client_enabled = True
        fake_resource.oauth2_personal_client_enabled = True
        fake_resource.save(
            update_fields=[
                "method",
                "path",
                "oauth2_public_client_enabled",
                "oauth2_personal_client_enabled",
            ]
        )
        proxy = Proxy.objects.get(resource=fake_resource)
        proxy.config = {
            "method": "GET",
            "path": "/backend/users",
            "match_subpath": False,
            "timeout": 30,
        }
        proxy.save()

        export_response = request_view(
            method="POST",
            view_name="resource.export",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={"export_type": "all", "file_type": "json"},
        )

        assert export_response.status_code == 200
        content = b"".join(export_response.streaming_content).decode(export_response.charset)
        operation = json.loads(content)["paths"][fake_resource.path][fake_resource.method.lower()]
        assert operation["x-bk-apigateway-resource"]["authConfig"] == {
            "userVerifiedRequired": True,
            "appVerifiedRequired": True,
            "resourcePermissionRequired": True,
            "oauth2PublicClientEnabled": True,
            "oauth2PersonalClientEnabled": True,
        }

        fake_resource.oauth2_public_client_enabled = False
        fake_resource.oauth2_personal_client_enabled = False
        fake_resource.save(
            update_fields=[
                "oauth2_public_client_enabled",
                "oauth2_personal_client_enabled",
            ]
        )

        check_response = request_view(
            method="POST",
            view_name="resource.import.check",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={"content": content},
        )

        assert check_response.status_code == 200, check_response.json()
        imported_resource = check_response.json()["data"][0]
        assert imported_resource["auth_config"]["oauth2_public_client_enabled"] is True
        assert imported_resource["auth_config"]["oauth2_personal_client_enabled"] is True

        backend = imported_resource.pop("backend")
        imported_resource["backend_name"] = backend["name"]
        imported_resource["backend_config"] = backend["config"]
        import_response = request_view(
            method="POST",
            view_name="resource.import",
            path_params={"gateway_id": fake_gateway.id},
            gateway=fake_gateway,
            data={"import_resources": [imported_resource]},
        )

        assert import_response.status_code == 204, import_response.json()
        fake_resource.refresh_from_db()
        assert fake_resource.oauth2_public_client_enabled is True
        assert fake_resource.oauth2_personal_client_enabled is True


class TestBackendPathCheckApi:
    @pytest.mark.parametrize(
        "data, expected",
        [
            (
                # ok, no vars
                {
                    "path": "/echo/",
                    "backend_path": "/echo/",
                },
                200,
            ),
            (
                # ok, have same vars
                {
                    "path": "/echo/{cmd}/",
                    "backend_path": "/echo/{cmd}/",
                },
                200,
            ),
            (
                # ok, have same vars or env vars
                {
                    "path": "/echo/{cmd}/",
                    "backend_path": "/echo/{cmd}/{env.k1}/",
                },
                200,
            ),
            (
                # fail, proxy-path vars not exist in path
                {
                    "path": "/echo/",
                    "backend_path": "/echo/{cmd}/",
                },
                400,
            ),
            (
                # fail, proxy-path vars not exist in path
                {
                    "path": "/echo/{cmd}/",
                    "backend_path": "/echo/{cmd2}/",
                },
                400,
            ),
            (
                # fail, proxy-path env vars not exist in stage vars
                {
                    "path": "/echo/{cmd}/",
                    "backend_path": "/echo/{cmd}/{env.k2}/",
                },
                400,
            ),
        ],
    )
    def test_get(self, request_view, fake_gateway, fake_stage, fake_backend, data, expected):
        fake_stage.vars = {"k1": "v1"}
        fake_stage.save()

        data["backend_id"] = fake_backend.id

        resp = request_view(
            method="GET",
            view_name="resource.backend_path.check",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )

        assert resp.status_code == expected

    def test_get__data(self, request_view, fake_gateway):
        stage = G(Stage, gateway=fake_gateway, name="prod", _vars='{"k1": "v1"}')
        backend = G(Backend, gateway=fake_gateway, name="default")
        G(
            BackendConfig,
            gateway=fake_gateway,
            stage=stage,
            backend=backend,
            _config={
                "type": "node",
                "timeout": 30,
                "loadbalance": "roundrobin",
                "hosts": [{"host": "api.demo.com", "scheme": "http"}],
            },
        )

        data = {
            "backend_id": backend.id,
            "path": "/echo/{cmd}/",
            "backend_path": "/echo/{cmd}/{env.k1}/",
        }

        resp = request_view(
            method="GET",
            view_name="resource.backend_path.check",
            path_params={"gateway_id": fake_gateway.id},
            data=data,
        )
        result = resp.json()

        assert resp.status_code == 200
        assert result["data"] == [
            {
                "stage": {"id": stage.id, "name": stage.name},
                "backend_urls": ["http://api.demo.com/echo/{cmd}/v1/"],
            }
        ]

    def test_get_backend_hosts(self, fake_gateway, fake_request):
        stage = G(Stage, gateway=fake_gateway, _vars='{"k1": "v1"}')
        backend = G(Backend, gateway=fake_gateway, name="default")
        backend_config = G(
            BackendConfig,
            gateway=fake_gateway,
            stage=stage,
            backend=backend,
            _config={
                "type": "node",
                "timeout": 30,
                "loadbalance": "roundrobin",
                "hosts": [{"host": "api.demo.com", "scheme": "http"}],
            },
        )

        view = BackendPathCheckApi()
        fake_request.gateway = fake_gateway
        view.request = fake_request

        result = view._get_backend_hosts(None)
        assert result == {}

        result = view._get_backend_hosts(backend.id)
        assert result == {stage.id: ["http://api.demo.com"]}

        backend_config.config = {
            "type": "node",
            "timeout": 30,
            "loadbalance": "roundrobin",
            "hosts": [{"host": "", "scheme": "http"}],
        }
        backend_config.save()

        with pytest.raises(BackendHostIsEmpty):
            view._get_backend_hosts(backend.id)

    @pytest.mark.parametrize(
        "host, path, vars, expected",
        [
            ("http://api.demo.com", "/color/", {}, "http://api.demo.com/color/"),
            ("http://api.demo.com", "/color/{color}", {}, "http://api.demo.com/color/{color}"),
            ("http://api.demo.com", "/color/{env.color}", {}, "http://api.demo.com/color/{env.color}"),
            ("http://api.demo.com", "/color/{env.color}", {"color": "green"}, "http://api.demo.com/color/green"),
        ],
    )
    def test_get_backend_url(self, host, path, vars, expected):
        view = BackendPathCheckApi()

        result = view._get_backend_url(host, path, vars)
        assert result == expected


class TestResourcesWithVerifiedUserRequiredApi:
    def test_list(self, request_view, fake_gateway):
        resource_1 = G(Resource, gateway=fake_gateway, kind=ResourceKindEnum.AI.value)
        resource_2 = G(Resource, gateway=fake_gateway)

        auth_config = ResourceHandler.get_default_auth_config()
        ResourceAuthContext().save(resource_1.id, dict(auth_config, auth_verified_required=True))
        ResourceAuthContext().save(resource_2.id, dict(auth_config, auth_verified_required=False))

        resp = request_view(
            method="GET",
            view_name="resource.list_with_verified_user_required",
            path_params={"gateway_id": fake_gateway.id},
        )
        result = resp.json()

        assert resp.status_code == 200
        assert len(result["data"]) == 1
        assert result["data"][0]["kind"] == ResourceKindEnum.AI.value
