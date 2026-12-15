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

from apigateway.apps.label.models import APILabel, ResourceLabel
from apigateway.apps.openapi.models import OpenAPIResourceSchema
from apigateway.biz.resource import ResourceAuthConfig, ResourceData, ResourcesSaver
from apigateway.biz.resource.savers import ResourceProxyDuplicateError
from apigateway.core.constants import BackendKindEnum, ContextScopeTypeEnum, ContextTypeEnum, ResourceKindEnum
from apigateway.core.models import Backend, Context, Proxy, Resource


class TestResourceSavers:
    def test_save_ai_resource_proxy_with_empty_config(self, fake_gateway):
        backend = G(Backend, gateway=fake_gateway, kind=BackendKindEnum.AI.value)
        resource_data = ResourceData(
            name="chat",
            kind=ResourceKindEnum.AI.value,
            method="POST",
            path="/chat",
            auth_config=ResourceAuthConfig(),
            backend=backend,
            backend_config=None,
        )

        resource = ResourcesSaver(fake_gateway, [resource_data], "admin").save()[0]

        assert resource.kind == ResourceKindEnum.AI.value
        proxy = Proxy.objects.get(resource=resource)
        assert proxy.backend == backend
        assert proxy.config == {}

    def test_save_rejects_resource_kind_change(self, fake_resource, fake_resource_data):
        resource_data = fake_resource_data.model_copy(
            update={
                "resource": fake_resource,
                "kind": ResourceKindEnum.AI.value,
                "method": "POST",
                "match_subpath": False,
                "enable_websocket": False,
                "backend_config": None,
            },
            deep=True,
        )

        with pytest.raises(ValueError, match="kind"):
            ResourcesSaver(fake_resource.gateway, [resource_data], "admin").save()

    def test_save(self, fake_resource, fake_resource_data):
        fake_gateway = fake_resource.gateway

        resource_data_list = [
            fake_resource_data.copy(update={"resource": fake_resource}, deep=True),
            fake_resource_data.copy(update={"name": "foo", "method": "POST", "path": "/foo"}, deep=True),
        ]
        saver = ResourcesSaver(fake_gateway, resource_data_list, "admin")
        result = saver.save()
        assert len(result) == 2
        assert Resource.objects.filter(gateway=fake_gateway).count() == 2
        assert Proxy.objects.filter(resource__gateway=fake_gateway).count() == 2
        assert (
            Context.objects.filter(
                scope_type=ContextScopeTypeEnum.RESOURCE.value,
                type=ContextTypeEnum.RESOURCE_AUTH.value,
            ).count()
            == 2
        )

    def test_save_records_openapi_schema_updater(self, fake_resource, fake_resource_data):
        schema = OpenAPIResourceSchema.objects.create(
            resource=fake_resource, schema={"deprecated": False}, created_by="creator", updated_by="creator"
        )
        resource_data = fake_resource_data.model_copy(
            update={"resource": fake_resource, "openapi_schema": {"deprecated": True}}
        )

        ResourcesSaver(fake_resource.gateway, [resource_data], "editor").save()

        schema.refresh_from_db()
        assert schema.schema == {"deprecated": True}
        assert schema.created_by == "creator"
        assert schema.updated_by == "editor"

    def test_save_oauth2_client_switches_on_resource_only(self, fake_resource, fake_resource_data):
        resource_data = fake_resource_data.model_copy(
            update={
                "resource": fake_resource,
                "auth_config": ResourceAuthConfig(
                    oauth2_public_client_enabled=True,
                    oauth2_personal_client_enabled=True,
                ),
            },
            deep=True,
        )

        ResourcesSaver(fake_resource.gateway, [resource_data], "admin").save()

        fake_resource.refresh_from_db()
        assert fake_resource.oauth2_public_client_enabled is True
        assert fake_resource.oauth2_personal_client_enabled is True
        context = Context.objects.get(
            scope_id=fake_resource.id,
            scope_type=ContextScopeTypeEnum.RESOURCE.value,
            type=ContextTypeEnum.RESOURCE_AUTH.value,
        )
        assert "oauth2_public_client_enabled" not in context.config
        assert "oauth2_personal_client_enabled" not in context.config

    def test_save_rejects_multiple_legacy_proxy_types(self, fake_resource, fake_resource_data):
        # The database allows one row per (resource, type), including historical mock proxies.
        # Reproduce persisted legacy data without the current save() enum validation.
        Proxy.objects.bulk_create([Proxy(resource=fake_resource, type="mock", _config="{}")])
        data = fake_resource_data.model_copy(update={"resource": fake_resource}, deep=True)
        before = Resource.objects.get(id=fake_resource.id).name
        with pytest.raises(ResourceProxyDuplicateError, match=str(fake_resource.id)):
            ResourcesSaver(fake_resource.gateway, [data], "admin").save()
        assert Resource.objects.get(id=fake_resource.id).name == before
        assert Proxy.objects.filter(resource=fake_resource).count() == 2

    def test_save_resources(self, fake_resource, fake_resource_data):
        fake_gateway = fake_resource.gateway

        resource_data_list = [
            fake_resource_data.copy(update={"resource": fake_resource}, deep=True),
            fake_resource_data.copy(update={"name": "foo", "method": "POST", "path": "/foo"}, deep=True),
        ]
        saver = ResourcesSaver(fake_gateway, resource_data_list, "admin")
        result = saver._save_resources()
        assert result is True

    def test_complete_with_resource(self, fake_gateway, fake_resource_data):
        resource_1 = G(Resource, gateway=fake_gateway, name="foo1", method="GET", path="/foo1")
        resource_2 = G(Resource, gateway=fake_gateway, name="foo2", method="POST", path="/foo2")

        resource_data_list = [
            fake_resource_data.copy(update={"resource": resource_1}, deep=True),
            fake_resource_data.copy(update={"name": "foo2", "method": "POST", "path": "/foo2"}, deep=True),
        ]
        saver = ResourcesSaver(fake_gateway, resource_data_list, "admin")
        saver._complete_with_resource()

        assert resource_data_list[0].resource == resource_1
        assert resource_data_list[1].resource == resource_2

    def test_save_proxies(self, fake_gateway, fake_resource_data):
        backend_1 = G(Backend, gateway=fake_gateway)
        backend_2 = G(Backend, gateway=fake_gateway)

        resource_1 = G(Resource, gateway=fake_gateway, name="foo1", method="GET")
        resource_2 = G(Resource, gateway=fake_gateway, name="foo2", method="POST")

        resource_data_list = [
            fake_resource_data.copy(update={"resource": resource_1, "backend": backend_1}, deep=True),
        ]
        saver = ResourcesSaver(fake_gateway, resource_data_list, "admin")
        saver._save_proxies(resource_ids=[resource_1.id])
        assert Proxy.objects.filter(resource__gateway=fake_gateway).count() == 1
        assert Proxy.objects.get(resource=resource_1).backend_id == backend_1.id

        # 测试 proxy backend 是否被更新
        resource_data_list[0].backend = backend_2
        saver._save_proxies(resource_ids=[resource_1.id])
        assert Proxy.objects.get(resource=resource_1).backend_id == backend_2.id

        resource_data_list = [
            fake_resource_data.copy(update={"resource": resource_1}, deep=True),
            fake_resource_data.copy(update={"resource": resource_2}, deep=True),
        ]
        saver = ResourcesSaver(fake_gateway, resource_data_list, "admin")
        saver._save_proxies(resource_ids=[resource_1.id, resource_2.id])
        assert Proxy.objects.filter(resource__gateway=fake_gateway).count() == 2

    def test_save_auth_configs(self, fake_gateway, fake_resource_data):
        resource = G(Resource, gateway=fake_gateway, name="foo")

        resource_data = fake_resource_data.copy(update={"resource": resource}, deep=True)

        saver = ResourcesSaver(fake_gateway, [resource_data], "admin")
        saver._save_auth_configs(resource_ids=[resource.id])
        ctx = Context.objects.get(scope_id=resource.id, scope_type="resource")
        assert ctx.config == {
            "skip_auth_verification": False,
            "auth_verified_required": True,
            "app_verified_required": True,
            "resource_perm_required": True,
        }

        ctx.config = {
            "skip_auth_verification": True,
            "auth_verified_required": False,
            "app_verified_required": True,
            "resource_perm_required": True,
        }
        ctx.save()

        resource_data.auth_config.app_verified_required = False
        saver = ResourcesSaver(fake_gateway, [resource_data], "admin")
        saver._save_auth_configs(resource_ids=[resource.id])
        ctx = Context.objects.get(scope_id=resource.id, scope_type="resource")
        assert ctx.config == {
            "skip_auth_verification": True,
            "auth_verified_required": True,
            "app_verified_required": False,
            "resource_perm_required": True,
        }

    def test_save_resource_labels(self, fake_resource, fake_resource_data):
        fake_gateway = fake_resource.gateway

        label_1 = G(APILabel, gateway=fake_gateway)
        label_2 = G(APILabel, gateway=fake_gateway)

        G(ResourceLabel, api_label=label_1, resource=fake_resource)

        resource_data_list = [
            fake_resource_data.copy(update={"resource": fake_resource, "label_ids": [label_2.id, 0]}, deep=True),
        ]

        saver = ResourcesSaver(fake_gateway, resource_data_list, "admin")
        saver._save_resource_labels(resource_ids=[fake_resource.id])
        assert ResourceLabel.objects.filter(resource__gateway=fake_gateway).count() == 1
        assert ResourceLabel.objects.filter(api_label=label_1).count() == 0
