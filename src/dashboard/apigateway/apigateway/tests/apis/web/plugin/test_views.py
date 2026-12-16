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
from django_dynamic_fixture import G

from apigateway.apis.web.plugin.views import PluginConfigRetrieveUpdateDestroyApi
from apigateway.apps.audit.constants import OpTypeEnum
from apigateway.apps.plugin.constants import PluginTypeCodeEnum, PluginTypeScopeEnum
from apigateway.apps.plugin.models import PluginBinding, PluginConfig, PluginType
from apigateway.core.constants import PublishSourceEnum, ResourceKindEnum
from apigateway.core.models import Gateway
from apigateway.tests.utils.testing import require_value
from apigateway.utils.yaml import yaml_dumps

AI_ONLY_PLUGIN_CODES = (
    "ai-rate-limiting",
    "ai-prompt-guard",
    "ai-prompt-decorator",
)

AI_INCOMPATIBLE_PLUGIN_CODES = (
    "bk-status-rewrite",
    "api-breaker",
    "response-rewrite",
    "proxy-cache",
    "bk-legacy-invalid-params",
)

OAUTH2_SYSTEM_MANAGED_PLUGIN_CODES = (
    "bk-oauth2-protected-resource",
    "bk-oauth2-verify",
    "bk-oauth2-appcode-validate",
    "bk-oauth2-audience-validate",
)


def _create_ai_only_plugin_type(plugin_type_code):
    return G(
        PluginType,
        code=plugin_type_code,
        is_public=True,
        scope=PluginTypeScopeEnum.RESOURCE.value,
    )


def _plugin_yaml(plugin_type_code):
    if plugin_type_code == PluginTypeCodeEnum.AI_RATE_LIMITING.value:
        return yaml_dumps({"limit_strategy": "total_tokens", "rejected_code": 429})
    return yaml_dumps({"enabled": True})


class TestPluginTypeListApi:
    def test_list(self, request_view, fake_gateway, echo_plugin_type):
        response = request_view(
            "GET",
            "plugins.types",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
            },
            data={
                "scope_type": "stage",
                "scope_id": 1,
            },
        )

        assert response.status_code == 200

        result = response.json()
        assert result["data"]["results"][0]["id"] == echo_plugin_type.id

    def test_list_exclude_hidden(self, request_view, fake_gateway, echo_plugin_type):
        echo_plugin_type.is_public = False
        echo_plugin_type.save()

        response = request_view(
            "GET",
            "plugins.types",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
            },
            data={
                "scope_type": "stage",
                "scope_id": 1,
            },
        )

        assert response.status_code == 200

        result = response.json()
        assert not result["data"]["results"]

    @pytest.mark.parametrize("plugin_type_code", [*AI_ONLY_PLUGIN_CODES, "ai-proxy", "ai-proxy-multi"])
    def test_list_filters_managed_plugins_for_stage(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        plugin_type_code,
    ):
        G(
            PluginType,
            code=plugin_type_code,
            is_public=True,
            scope=PluginTypeScopeEnum.STAGE_AND_RESOURCE.value,
        )

        response = request_view(
            "GET",
            "plugins.types",
            gateway=fake_gateway,
            path_params={"gateway_id": fake_gateway.id},
            data={"scope_type": "stage", "scope_id": fake_stage.id},
        )

        assert response.status_code == 200
        codes = {item["code"] for item in response.json()["data"]["results"]}
        assert (plugin_type_code in codes) is (plugin_type_code in AI_ONLY_PLUGIN_CODES)

    @pytest.mark.parametrize("plugin_type_code", AI_ONLY_PLUGIN_CODES)
    @pytest.mark.parametrize("resource_kind", [ResourceKindEnum.STANDARD.value, ResourceKindEnum.AI.value])
    def test_list_ai_only_plugin_by_resource_kind(
        self,
        request_view,
        fake_gateway,
        fake_resource,
        plugin_type_code,
        resource_kind,
    ):
        fake_resource.kind = resource_kind
        fake_resource.save(update_fields=["kind"])
        _create_ai_only_plugin_type(plugin_type_code)

        response = request_view(
            "GET",
            "plugins.types",
            gateway=fake_gateway,
            path_params={"gateway_id": fake_gateway.id},
            data={
                "scope_type": "resource",
                "scope_id": fake_resource.id,
            },
        )

        assert response.status_code == 200
        codes = {item["code"] for item in response.json()["data"]["results"]}
        assert (plugin_type_code in codes) is (resource_kind == ResourceKindEnum.AI.value)

    @pytest.mark.parametrize(
        "plugin_type_code",
        [
            *AI_INCOMPATIBLE_PLUGIN_CODES,
            pytest.param("unknown-plugin", id="unregistered"),
            pytest.param("ai-proxy", id="controller-single"),
            pytest.param("ai-proxy-multi", id="controller-multi"),
        ],
    )
    def test_list_excludes_incompatible_plugin_for_ai_resource(
        self,
        request_view,
        fake_gateway,
        fake_resource,
        plugin_type_code,
    ):
        fake_resource.kind = ResourceKindEnum.AI.value
        fake_resource.save(update_fields=["kind"])
        PluginType.objects.update_or_create(
            code=plugin_type_code,
            defaults={"is_public": True, "scope": PluginTypeScopeEnum.RESOURCE.value},
        )

        response = request_view(
            "GET",
            "plugins.types",
            gateway=fake_gateway,
            path_params={"gateway_id": fake_gateway.id},
            data={
                "scope_type": "resource",
                "scope_id": fake_resource.id,
            },
        )

        assert response.status_code == 200
        codes = {item["code"] for item in response.json()["data"]["results"]}
        assert plugin_type_code not in codes


class TestScopePluginConfigListApi:
    def test_list(
        self, request_view, fake_gateway, fake_stage, echo_plugin, echo_plugin_type, echo_plugin_stage_binding
    ):
        # setup with these 1 binding: echo_plugin_stage_binding
        response = request_view(
            "GET",
            "plugins.config.scope",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": "stage",
                "scope_id": fake_stage.id,
            },
        )

        assert response.status_code == 200

        result = response.json()

        data = result["data"]
        assert len(data) == 1
        assert data[0]["name"] == echo_plugin_type.name


class TestPluginConfigCreateApi:
    @pytest.mark.parametrize(
        "config_tmpl, status_code",
        [
            [yaml_dumps({"set": [{"key": "foo", "value": "bar"}], "remove": []}), 201],  # success
            # 数据大小写不一致的重复
            [yaml_dumps({"set": [{"key": "h", "value": "1"}, {"key": "H", "value": "1"}], "remove": []}), 400],
            # 数据完全一致的重复
            [yaml_dumps({"set": [{"key": "h", "value": "1"}, {"key": "h", "value": "1"}], "remove": []}), 400],
            ["", 400],  # config is None
            ["foo: bar", 400],  # config validate failure by schema
        ],
    )
    def test_create(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_plugin_type_bk_header_rewrite,
        config_tmpl,
        status_code,
    ):
        response = request_view(
            "POST",
            "plugins.config.create",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": "stage",
                "scope_id": fake_stage.id,
                "code": fake_plugin_type_bk_header_rewrite.code,
            },
            data={
                "type_id": fake_plugin_type_bk_header_rewrite.pk,
                "description": "description",
                "name": "name",
                "yaml": config_tmpl,
            },
        )
        assert response.status_code == status_code

    @pytest.mark.parametrize("plugin_type_code", ["unknown-plugin", "ai-proxy", "ai-proxy-multi"])
    def test_create_rejects_unregistered_and_controller_managed_plugin_for_ai_resource(
        self,
        request_view,
        fake_gateway,
        fake_resource,
        plugin_type_code,
    ):
        fake_resource.kind = ResourceKindEnum.AI.value
        fake_resource.save(update_fields=["kind"])
        plugin_type = G(
            PluginType,
            code=plugin_type_code,
            is_public=True,
            scope=PluginTypeScopeEnum.RESOURCE.value,
        )

        response = request_view(
            "POST",
            "plugins.config.create",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": "resource",
                "scope_id": fake_resource.id,
                "code": plugin_type.code,
            },
            data={
                "type_id": plugin_type.pk,
                "description": "description",
                "name": "name",
                "yaml": yaml_dumps({"enabled": True}),
            },
        )

        assert response.status_code == 400
        assert not PluginBinding.objects.filter(
            gateway=fake_gateway,
            scope_type="resource",
            scope_id=fake_resource.id,
        ).exists()

    @pytest.mark.parametrize("plugin_type_code", OAUTH2_SYSTEM_MANAGED_PLUGIN_CODES)
    def test_create_rejects_system_managed_oauth2_plugin_for_resource(
        self,
        request_view,
        fake_gateway,
        fake_resource,
        plugin_type_code,
    ):
        plugin_type = G(
            PluginType,
            code=plugin_type_code,
            is_public=True,
            scope=PluginTypeScopeEnum.RESOURCE.value,
        )

        response = request_view(
            "POST",
            "plugins.config.create",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": "resource",
                "scope_id": fake_resource.id,
                "code": plugin_type.code,
            },
            data={
                "type_id": plugin_type.pk,
                "description": "description",
                "name": "name",
                "yaml": yaml_dumps({}),
            },
        )

        assert response.status_code == 400
        assert not PluginBinding.objects.filter(
            gateway=fake_gateway,
            scope_type="resource",
            scope_id=fake_resource.id,
        ).exists()

    @pytest.mark.parametrize("plugin_type_code", [*AI_ONLY_PLUGIN_CODES, "ai-proxy", "ai-proxy-multi"])
    def test_create_filters_managed_plugins_for_stage(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        plugin_type_code,
    ):
        plugin_type = G(
            PluginType,
            code=plugin_type_code,
            is_public=True,
            scope=PluginTypeScopeEnum.STAGE_AND_RESOURCE.value,
        )

        response = request_view(
            "POST",
            "plugins.config.create",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": "stage",
                "scope_id": fake_stage.id,
                "code": plugin_type.code,
            },
            data={
                "type_id": plugin_type.pk,
                "description": "description",
                "name": "name",
                "yaml": _plugin_yaml(plugin_type_code),
            },
        )

        if plugin_type_code not in AI_ONLY_PLUGIN_CODES:
            assert response.status_code == 400
            assert not PluginBinding.objects.filter(gateway=fake_gateway, scope_type="stage").exists()
            return

        assert response.status_code == 201
        assert PluginBinding.objects.filter(
            gateway=fake_gateway,
            scope_type="stage",
            scope_id=fake_stage.id,
        ).exists()

    @pytest.mark.parametrize("plugin_type_code", AI_ONLY_PLUGIN_CODES)
    @pytest.mark.parametrize(
        ("resource_kind", "status_code"),
        [(ResourceKindEnum.STANDARD.value, 400), (ResourceKindEnum.AI.value, 201)],
    )
    def test_create_ai_only_plugin_by_resource_kind(
        self,
        request_view,
        fake_gateway,
        fake_resource,
        plugin_type_code,
        resource_kind,
        status_code,
    ):
        fake_resource.kind = resource_kind
        fake_resource.save(update_fields=["kind"])
        plugin_type = _create_ai_only_plugin_type(plugin_type_code)

        response = request_view(
            "POST",
            "plugins.config.create",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": "resource",
                "scope_id": fake_resource.id,
                "code": plugin_type.code,
            },
            data={
                "type_id": plugin_type.pk,
                "description": "description",
                "name": "name",
                "yaml": _plugin_yaml(plugin_type_code),
            },
        )

        assert response.status_code == status_code
        assert PluginBinding.objects.filter(
            gateway=fake_gateway,
            scope_type="resource",
            scope_id=fake_resource.id,
        ).exists() is (status_code == 201)


class TestPluginConfigRetrieveUpdateDestroyApi:
    @pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
    @pytest.mark.parametrize("scope_type", ["stage", "resource"])
    @pytest.mark.parametrize(
        "mismatch", ["scope_id", "scope_type", "code", "binding_gateway", "config_gateway", "unbound", "config_id"]
    )
    def test_details_reject_mismatched_binding(
        self,
        request_view,
        mocker,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_plugin_bk_header_rewrite,
        fake_plugin_type_bk_header_rewrite,
        method,
        scope_type,
        mismatch,
    ):
        publish = mocker.patch("apigateway.apis.web.plugin.views.trigger_gateway_publish")
        audit = mocker.patch("apigateway.apis.web.plugin.views.Auditor.record_plugin_op_success")
        scope = fake_stage if scope_type == "stage" else fake_resource
        binding_scope = scope
        binding_scope_type = scope_type
        binding_gateway = fake_gateway
        code = fake_plugin_type_bk_header_rewrite.code
        config_id = fake_plugin_bk_header_rewrite.id

        if mismatch == "scope_id":
            binding_scope = G(type(scope), gateway=fake_gateway)
        elif mismatch == "scope_type":
            binding_scope_type = "resource" if scope_type == "stage" else "stage"
        elif mismatch == "code":
            code = G(PluginType, code="other-plugin").code
        elif mismatch == "binding_gateway":
            binding_gateway = G(Gateway)
        elif mismatch == "config_gateway":
            fake_plugin_bk_header_rewrite.gateway = G(Gateway)
            fake_plugin_bk_header_rewrite.save(update_fields=["gateway"])
        elif mismatch == "config_id":
            config_id = G(
                PluginConfig,
                gateway=fake_gateway,
                type=fake_plugin_type_bk_header_rewrite,
                yaml=fake_plugin_bk_header_rewrite.yaml,
            ).id

        if mismatch != "unbound":
            G(
                PluginBinding,
                gateway=binding_gateway,
                scope_type=binding_scope_type,
                scope_id=binding_scope.id,
                config=fake_plugin_bk_header_rewrite,
            )

        configs_before = list(PluginConfig.objects.order_by("id").values())
        bindings_before = list(PluginBinding.objects.order_by("id").values())
        response = request_view(
            method,
            "plugins.config.details",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": scope_type,
                "scope_id": scope.id,
                "code": code,
                "id": config_id,
            },
            data={
                "type_id": fake_plugin_type_bk_header_rewrite.id,
                "name": "updated-plugin",
                "yaml": yaml_dumps({"set": [{"key": "foo", "value": "updated"}], "remove": []}),
            },
        )

        assert response.status_code == 404
        assert list(PluginConfig.objects.order_by("id").values()) == configs_before
        assert list(PluginBinding.objects.order_by("id").values()) == bindings_before
        scope_updated_time = scope.updated_time
        scope.refresh_from_db()
        assert scope.updated_time == scope_updated_time
        binding_scope_updated_time = binding_scope.updated_time
        binding_scope.refresh_from_db()
        assert binding_scope.updated_time == binding_scope_updated_time
        publish.assert_not_called()
        audit.assert_not_called()

    @pytest.mark.parametrize("method, status_code", [("GET", 200), ("PUT", 200), ("DELETE", 204)])
    @pytest.mark.parametrize("scope_type", ["stage", "resource"])
    def test_details_with_matching_binding(
        self,
        request_view,
        mocker,
        fake_gateway,
        fake_stage,
        fake_resource,
        fake_admin_user,
        fake_plugin_bk_header_rewrite,
        fake_plugin_type_bk_header_rewrite,
        method,
        status_code,
        scope_type,
    ):
        publish = mocker.patch("apigateway.apis.web.plugin.views.trigger_gateway_publish")
        audit = mocker.patch("apigateway.apis.web.plugin.views.Auditor.record_plugin_op_success")
        scope = fake_stage if scope_type == "stage" else fake_resource
        binding = G(
            PluginBinding,
            gateway=fake_gateway,
            scope_type=scope_type,
            scope_id=scope.id,
            config=fake_plugin_bk_header_rewrite,
        )
        config_before = PluginConfig.objects.get(id=fake_plugin_bk_header_rewrite.id)
        response = request_view(
            method,
            "plugins.config.details",
            gateway=fake_gateway,
            user=fake_admin_user,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": scope_type,
                "scope_id": scope.id,
                "code": fake_plugin_type_bk_header_rewrite.code,
                "id": fake_plugin_bk_header_rewrite.id,
            },
            data={
                "type_id": fake_plugin_type_bk_header_rewrite.id,
                "name": "updated-plugin",
                "yaml": yaml_dumps({"set": [{"key": "foo", "value": "updated"}], "remove": []}),
            },
        )

        assert response.status_code == status_code, response.json()
        if method == "GET":
            assert response.json()["data"]["id"] == fake_plugin_bk_header_rewrite.id
            assert response.json()["data"]["yaml"] == config_before.yaml
            publish.assert_not_called()
            audit.assert_not_called()
            return

        if method == "PUT":
            fake_plugin_bk_header_rewrite.refresh_from_db()
            binding.refresh_from_db()
            assert fake_plugin_bk_header_rewrite.config == {
                "set": [{"key": "foo", "value": "updated"}],
                "remove": [],
            }
            assert fake_plugin_bk_header_rewrite.name == "updated-plugin"
            assert binding.source == "user_update"
            source = PublishSourceEnum.PLUGIN_UPDATE
            op_type = OpTypeEnum.MODIFY
        else:
            assert not PluginConfig.objects.filter(id=fake_plugin_bk_header_rewrite.id).exists()
            assert not PluginBinding.objects.filter(id=binding.id).exists()
            source = PublishSourceEnum.PLUGIN_UNBIND
            op_type = OpTypeEnum.DELETE

        if scope_type == "stage":
            publish.assert_called_once_with(source, fake_admin_user.username, fake_gateway.id, scope.id)
        else:
            publish.assert_not_called()
            scope_updated_time = scope.updated_time
            scope.refresh_from_db()
            assert scope.updated_time > scope_updated_time

        audit.assert_called_once()
        assert audit.call_args.kwargs["op_type"] == op_type
        assert audit.call_args.kwargs["gateway_id"] == fake_gateway.id
        assert audit.call_args.kwargs["instance_id"] == fake_plugin_bk_header_rewrite.id
        assert audit.call_args.kwargs["data_before"]["yaml"] == config_before.yaml
        if method == "PUT":
            assert audit.call_args.kwargs["data_after"]["yaml"] == fake_plugin_bk_header_rewrite.yaml
        else:
            assert audit.call_args.kwargs["data_after"] == {}

    def test_retrieve(
        self, request_view, fake_gateway, fake_stage, echo_plugin, echo_plugin_type, echo_plugin_stage_binding
    ):
        response = request_view(
            "GET",
            "plugins.config.details",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": "stage",
                "scope_id": fake_stage.id,
                "code": echo_plugin_type.code,
                "id": echo_plugin.id,
            },
        )

        assert response.status_code == 200

        result = response.json()

        plugin = result["data"]
        assert plugin["id"] == echo_plugin.pk

    @pytest.mark.parametrize(
        "config_tmpl, status_code",
        [
            [yaml_dumps({"set": [{"key": "foo", "value": "bar"}], "remove": []}), 200],  # success
            ["", 400],  # config is None
            ["foo: bar", 400],  # config validate failure by schema
        ],
    )
    def test_update(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_plugin_bk_header_rewrite,
        fake_plugin_type_bk_header_rewrite,
        fake_plugin_stage_bk_header_rewrite_binding,
        config_tmpl,
        status_code,
    ):
        response = request_view(
            "PUT",
            "plugins.config.details",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": "stage",
                "scope_id": fake_stage.id,
                "code": fake_plugin_type_bk_header_rewrite.code,
                "id": fake_plugin_bk_header_rewrite.id,
            },
            data={
                "type_id": fake_plugin_type_bk_header_rewrite.pk,
                "description": "description",
                "name": "name",
                "yaml": config_tmpl,
            },
        )

        binding = PluginBinding.objects.filter(
            gateway=fake_gateway,
            scope_type="stage",
            scope_id=fake_stage.id,
            config=fake_plugin_bk_header_rewrite,
        ).first()

        assert response.status_code == status_code

        if status_code == 200:
            result = response.json()
            plugin = result["data"]
            assert plugin["id"] == fake_plugin_bk_header_rewrite.pk
            assert require_value(binding).source == "user_update"

    def test_update_rejects_incompatible_plugin_for_ai_resource(
        self,
        request_view,
        fake_gateway,
        fake_resource,
        fake_plugin_bk_header_rewrite,
        fake_plugin_type_bk_header_rewrite,
        fake_plugin_resource_bk_header_rewrite_binding,
    ):
        fake_plugin_type_bk_header_rewrite.code = PluginTypeCodeEnum.BK_STATUS_REWRITE.value
        fake_plugin_type_bk_header_rewrite.save(update_fields=["code"])
        fake_resource.kind = ResourceKindEnum.AI.value
        fake_resource.save(update_fields=["kind"])

        response = request_view(
            "PUT",
            "plugins.config.details",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": "resource",
                "scope_id": fake_resource.id,
                "code": fake_plugin_type_bk_header_rewrite.code,
                "id": fake_plugin_bk_header_rewrite.id,
            },
            data={
                "type_id": fake_plugin_type_bk_header_rewrite.pk,
                "description": "description",
                "name": "name",
                "yaml": yaml_dumps({"set": [{"key": "foo", "value": "bar"}], "remove": []}),
            },
        )

        assert response.status_code == 400

    @pytest.mark.parametrize("plugin_type_code", OAUTH2_SYSTEM_MANAGED_PLUGIN_CODES)
    def test_update_rejects_system_managed_oauth2_plugin_for_resource(
        self,
        request_view,
        fake_gateway,
        fake_resource,
        fake_plugin_bk_header_rewrite,
        fake_plugin_type_bk_header_rewrite,
        fake_plugin_resource_bk_header_rewrite_binding,
        plugin_type_code,
    ):
        fake_plugin_type_bk_header_rewrite.code = plugin_type_code
        fake_plugin_type_bk_header_rewrite.save(update_fields=["code"])

        response = request_view(
            "PUT",
            "plugins.config.details",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": "resource",
                "scope_id": fake_resource.id,
                "code": plugin_type_code,
                "id": fake_plugin_bk_header_rewrite.id,
            },
            data={
                "type_id": fake_plugin_type_bk_header_rewrite.pk,
                "description": "description",
                "name": "name",
                "yaml": yaml_dumps({"set": {"foo": "bar"}, "remove": []}),
            },
        )

        assert response.status_code == 400
        assert "不兼容" in str(response.json())

    def test_delete(
        self, request_view, fake_gateway, fake_stage, echo_plugin, echo_plugin_type, echo_plugin_stage_binding
    ):
        response = request_view(
            "DELETE",
            "plugins.config.details",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "scope_type": "stage",
                "scope_id": fake_stage.id,
                "code": echo_plugin_type.code,
                "id": echo_plugin.id,
            },
        )

        assert response.status_code == 204

    def test_check_if_changed(
        self,
        request_view,
        fake_gateway,
        fake_stage,
        fake_plugin_bk_header_rewrite,
        fake_plugin_check_changed_binding,
    ):
        yaml = yaml_dumps(
            {
                "set": [{"key": "foo", "value": "bar"}],
                "remove": [{"key": "baz"}],
            }
        )

        view = PluginConfigRetrieveUpdateDestroyApi()

        # update yaml
        fake_input_data1 = {
            "name": fake_plugin_bk_header_rewrite.name,
            "type_id": fake_plugin_check_changed_binding[0],
            "yaml": "",
        }
        assert view._check_if_changed(fake_input_data1, fake_plugin_bk_header_rewrite)

        # update type_id
        fake_input_data3 = {
            "name": fake_plugin_bk_header_rewrite.name,
            "type_id": fake_plugin_check_changed_binding[1],
            "yaml": yaml,
        }
        assert view._check_if_changed(fake_input_data3, fake_plugin_bk_header_rewrite)

        # no update
        fake_input_data4 = {
            "name": fake_plugin_bk_header_rewrite.name,
            "type_id": fake_plugin_check_changed_binding[0],
            "yaml": yaml,
        }
        assert not view._check_if_changed(fake_input_data4, fake_plugin_bk_header_rewrite)


class TestPluginBindingListApi:
    def test_retrieve(
        self,
        request_view,
        fake_gateway,
        echo_plugin_type,
        fake_stage,
        fake_resource,
        echo_plugin_stage_binding,
        echo_plugin_resource_binding,
    ):
        response = request_view(
            "GET",
            "plugins.bindings",
            gateway=fake_gateway,
            path_params={
                "gateway_id": fake_gateway.id,
                "code": echo_plugin_type.code,
            },
        )

        assert response.status_code == 200

        result = response.json()

        data = result["data"]
        stages = data["stages"]
        resources = data["resources"]

        assert len(stages) == 1
        assert stages[0]["name"] == fake_stage.name

        assert len(resources) == 1
        assert resources[0]["name"] == fake_resource.name


def test_stage_update_rejects_resource_only_plugin(
    request_view, fake_gateway, fake_stage, echo_plugin_type, echo_plugin, echo_plugin_stage_binding
):
    echo_plugin_type.scope = PluginTypeScopeEnum.RESOURCE.value
    echo_plugin_type.save(update_fields=["scope"])
    original = echo_plugin.yaml
    response = request_view(
        "PUT",
        "plugins.config.details",
        gateway=fake_gateway,
        path_params={
            "gateway_id": fake_gateway.id,
            "scope_type": "stage",
            "scope_id": fake_stage.id,
            "code": echo_plugin_type.code,
            "id": echo_plugin.id,
        },
        data={"type_id": echo_plugin_type.pk, "name": "changed", "yaml": "body: changed"},
    )
    assert response.status_code == 400
    assert "不支持绑定" in str(response.json())
    echo_plugin.refresh_from_db()
    assert echo_plugin.yaml == original
