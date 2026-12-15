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

import pytest

from apigateway.apps.data_plane.constants import DataPlaneApisixVersionEnum
from apigateway.controller.constants import DELETE_PUBLISH_ID
from apigateway.controller.convertor import RouteConvertor
from apigateway.controller.convertor.constants import (
    LABEL_KEY_APISIX_VERSION,
    MATCH_SUB_PATH_PRIORITY,
    SUBPATH_PARAM_NAME,
)
from apigateway.controller.models import Route, Timeout
from apigateway.controller.models.constants import HttpMethodEnum
from apigateway.controller.release_data import PluginData, StageBackendConfig
from apigateway.core.constants import BackendKindEnum, BackendTypeEnum, ProxyTypeEnum, ResourceKindEnum

pytestmark = pytest.mark.no_meta_schema

APISIX_VERSION_3_13 = DataPlaneApisixVersionEnum.V3_13.value
APISIX_VERSION_3_16 = DataPlaneApisixVersionEnum.V3_16.value

OAUTH2_PLUGIN_CODES = {
    "bk-oauth2-protected-resource",
    "bk-oauth2-verify",
    "bk-oauth2-appcode-validate",
    "bk-oauth2-audience-validate",
}


def _backend_snapshot(backend_id, kind):
    return StageBackendConfig(
        backend_id=backend_id,
        backend_name=f"backend-{backend_id}",
        backend_kind=kind,
        backend_type=BackendTypeEnum.HTTP.value,
        config={},
    )


def _ai_resource(*, path="/v1/chat/completions"):
    return {
        "id": 11,
        "name": "chat-completions",
        "kind": ResourceKindEnum.AI.value,
        "method": "ANY",
        "path": path,
        "enable_websocket": True,
        "disabled_stages": [],
        "proxy": {
            "type": ProxyTypeEnum.HTTP.value,
            "backend_id": 10,
            "config": json.dumps({"path": "/ignored", "method": "GET", "match_subpath": True, "timeout": 99}),
        },
        "contexts": {"resource_auth": {"config": json.dumps({})}},
        "plugins": [],
    }


def _standard_resource():
    return {
        "id": 1,
        "name": "test-resource",
        "method": "GET",
        "path": "/test/path",
        "disabled_stages": [],
        "proxy": {
            "type": ProxyTypeEnum.HTTP.value,
            "backend_id": 1,
            "config": json.dumps({"method": "GET", "path": "/backend/path"}),
        },
        "contexts": {"resource_auth": {"config": json.dumps({})}},
    }


class TestRouteConvertor:
    """Test RouteConvertor class"""

    @pytest.fixture
    def mock_release_data(self, mocker):
        """Mock release data"""
        mock_data = mocker.Mock()
        mock_data.gateway.name = "test-gateway"
        mock_data.gateway.oauth2_app_enabled = True
        mock_data.stage.name = "test-stage"
        mock_data.stage.vars = {"env": "test"}
        mock_data.resource_configs = []
        mock_data.stage_backend_configs = {
            1: _backend_snapshot(1, BackendKindEnum.STANDARD.value),
            2: _backend_snapshot(2, BackendKindEnum.STANDARD.value),
        }
        mock_data.get_resource_plugins.return_value = []
        return mock_data

    @pytest.fixture
    def backend_service_mapping(self):
        """Backend service mapping"""
        return {1: "test-service-id", 2: "another-service-id"}

    @pytest.fixture
    def convertor(self, mock_release_data, backend_service_mapping):
        """Create RouteConvertor instance"""
        return RouteConvertor(
            release_data=mock_release_data,
            backend_service_mapping=backend_service_mapping,
            publish_id=123,
            apisix_version=APISIX_VERSION_3_13,
            revoke_flag=False,
        )

    def test_init(self, mock_release_data, backend_service_mapping):
        """Test RouteConvertor initialization"""
        convertor = RouteConvertor(
            release_data=mock_release_data,
            backend_service_mapping=backend_service_mapping,
            publish_id=123,
            apisix_version=APISIX_VERSION_3_13,
            revoke_flag=True,
        )
        assert convertor._publish_id == 123
        assert convertor._revoke_flag is True
        assert convertor._backend_service_mapping == backend_service_mapping

    def test_init_requires_apisix_version(self, mock_release_data, backend_service_mapping):
        """Test RouteConvertor requires apisix_version."""
        with pytest.raises(TypeError):
            RouteConvertor(  # ty: ignore[missing-argument]
                release_data=mock_release_data,
                backend_service_mapping=backend_service_mapping,
                publish_id=123,
            )

    def test_get_service_id(self, convertor):
        """Test _get_service_id method"""
        # Test existing backend_id
        service_id = convertor._get_service_id(1)
        assert service_id == "test-service-id"

        # Test another backend_id
        service_id = convertor._get_service_id(2)
        assert service_id == "another-service-id"

        # Test non-existent backend_id
        with pytest.raises(NameError, match="stage service not found in registry"):
            convertor._get_service_id(999)

    def test_convert_with_revoke_flag(self, mock_release_data, backend_service_mapping):
        """Test convert method with revoke flag"""
        convertor = RouteConvertor(
            release_data=mock_release_data,
            backend_service_mapping=backend_service_mapping,
            publish_id=DELETE_PUBLISH_ID,
            apisix_version=APISIX_VERSION_3_13,
            revoke_flag=True,
        )
        routes = convertor.convert()
        assert routes == []

    def test_convert_with_publish_id(self, mock_release_data, backend_service_mapping):
        """Test convert method with publish_id"""
        convertor = RouteConvertor(
            release_data=mock_release_data,
            backend_service_mapping=backend_service_mapping,
            publish_id=123,
            apisix_version=APISIX_VERSION_3_13,
            revoke_flag=False,
        )
        routes = convertor.convert()
        # Should have the release version detect route
        assert len(routes) == 1
        route = routes[0]
        assert isinstance(route, Route)
        assert route.id == "test-gateway.test-stage.-1"
        assert "builtin-mock-release-version" in route.name
        assert route.uris == ["/api/test-gateway/test-stage/__apigw_version"]
        assert route.methods == [HttpMethodEnum.GET]

    def test_release_version_detect_route_carries_apisix_version(self, mock_release_data, backend_service_mapping):
        """The __apigw_version detect route body and labels must reflect the data plane apisix_version"""
        convertor = RouteConvertor(
            release_data=mock_release_data,
            backend_service_mapping=backend_service_mapping,
            publish_id=123,
            apisix_version=APISIX_VERSION_3_16,
            revoke_flag=False,
        )
        route = convertor._get_release_version_detect_route()

        body = json.loads(route.plugins["bk-mock"].model_dump()["response_example"])
        assert body["apisix_version"] == APISIX_VERSION_3_16
        assert route.labels.get_label(LABEL_KEY_APISIX_VERSION) == APISIX_VERSION_3_16

    def test_convert_http_route(self, convertor, mock_release_data):
        """Test _convert_http_route method"""
        resource = {
            "id": 1,
            "name": "test-resource",
            "description": "test description",
            "method": "GET",
            "path": "/test/path",
            "disabled_stages": [],
            "enable_websocket": False,
            "proxy": {
                "type": ProxyTypeEnum.HTTP.value,
                "backend_id": 1,
                "config": json.dumps(
                    {
                        "method": "GET",
                        "path": "/backend/path",
                        "timeout": 30,
                        "match_subpath": False,
                    }
                ),
            },
            "contexts": {
                "resource_auth": {
                    "config": json.dumps(
                        {
                            "app_verified_required": True,
                            "auth_verified_required": True,
                            "resource_perm_required": True,
                            "skip_auth_verification": False,
                        }
                    )
                }
            },
        }

        route = convertor._convert_http_route(resource)
        assert route is not None
        assert isinstance(route, Route)
        assert route.id == "test-gateway.test-stage.1"
        assert route.service_id == "test-service-id"
        assert "kind" not in route.model_dump(mode="json", exclude_none=True)
        assert route.methods == [HttpMethodEnum.GET]
        assert len(route.plugins) > 0
        assert "bk-resource-context" in route.plugins
        assert "bk-proxy-rewrite" in route.plugins
        assert route.plugins["bk-resource-context"].bk_resource_id == 1
        assert route.plugins["bk-resource-context"].bk_resource_name == "test-resource"
        assert (
            route.plugins["bk-resource-context"].model_dump(mode="json", exclude_none=True)["bk_resource_kind"]
            == ResourceKindEnum.STANDARD.value
        )
        assert route.plugins["bk-resource-context"].bk_resource_auth == {
            "verified_app_required": True,
            "verified_user_required": True,
            "resource_perm_required": True,
            "skip_user_verification": False,
        }

    def test_convert_ai_route_omits_standard_proxy_settings(self, mock_release_data):
        mock_release_data.stage_backend_configs = {10: _backend_snapshot(10, BackendKindEnum.AI.value)}
        convertor = RouteConvertor(
            release_data=mock_release_data,
            backend_service_mapping={10: "test-gateway.test-stage.456-10"},
            publish_id=123,
            apisix_version=APISIX_VERSION_3_16,
        )

        route = convertor._convert_http_route(_ai_resource())

        assert route is not None
        assert route.methods == [HttpMethodEnum.POST]
        assert "kind" not in route.model_dump(mode="json", exclude_none=True)
        assert route.uris == [
            "/api/test-gateway/test-stage/v1/chat/completions",
            "/api/test-gateway/test-stage/v1/chat/completions/",
        ]
        assert route.service_id == "test-gateway.test-stage.456-10"
        assert "bk-resource-context" in route.plugins
        assert (
            route.plugins["bk-resource-context"].model_dump(mode="json", exclude_none=True)["bk_resource_kind"]
            == ResourceKindEnum.AI.value
        )
        assert "bk-proxy-rewrite" not in route.plugins
        assert route.timeout is None
        assert route.enable_websocket is None
        assert route.priority is None

    def test_convert_ai_route_with_path_parameter(self, mock_release_data):
        mock_release_data.stage_backend_configs = {10: _backend_snapshot(10, BackendKindEnum.AI.value)}
        convertor = RouteConvertor(
            release_data=mock_release_data,
            backend_service_mapping={10: "model-service-id"},
            publish_id=123,
            apisix_version=APISIX_VERSION_3_16,
        )

        route = convertor._convert_http_route(_ai_resource(path="/v1/chat/{conversation_id}"))

        assert route is not None
        assert route.uris == ["/api/test-gateway/test-stage/v1/chat/:conversation_id/?"]
        assert route.priority is None

    def test_convert_ai_route_with_compatible_resource_plugin(self, mock_release_data):
        mock_release_data.stage_backend_configs = {10: _backend_snapshot(10, BackendKindEnum.AI.value)}
        resource = _ai_resource()
        mock_release_data.get_resource_plugins.return_value = [PluginData("bk-cors", {}, "resource")]
        convertor = RouteConvertor(
            release_data=mock_release_data,
            backend_service_mapping={10: "model-service-id"},
            publish_id=123,
            apisix_version=APISIX_VERSION_3_16,
        )

        route = convertor._convert_http_route(resource)

        assert route is not None
        assert "bk-cors" in route.plugins

    def test_convert_ai_route_trusts_resource_plugin_binding(self, mock_release_data):
        mock_release_data.stage_backend_configs = {10: _backend_snapshot(10, BackendKindEnum.AI.value)}
        resource = _ai_resource()
        mock_release_data.get_resource_plugins.return_value = [PluginData("bk-header-rewrite", {}, "resource")]
        convertor = RouteConvertor(
            release_data=mock_release_data,
            backend_service_mapping={10: "model-service-id"},
            publish_id=123,
            apisix_version=APISIX_VERSION_3_16,
        )

        route = convertor._convert_http_route(resource)

        assert route is not None
        assert "bk-resource-header-rewrite" in route.plugins

    @staticmethod
    def _oauth2_plugins(route):
        return {
            code: route.plugins[code].model_dump(exclude_none=True)
            for code in OAUTH2_PLUGIN_CODES
            if code in route.plugins
        }

    @staticmethod
    def _convertor_for(mock_release_data, resource_kind, apisix_version=APISIX_VERSION_3_16):
        backend_service_mapping = (
            {1: "standard-service"} if resource_kind == ResourceKindEnum.STANDARD.value else {10: "ai-service"}
        )
        return RouteConvertor(
            release_data=mock_release_data,
            backend_service_mapping=backend_service_mapping,
            publish_id=123,
            apisix_version=apisix_version,
        )

    @pytest.mark.parametrize("resource_kind", [ResourceKindEnum.STANDARD.value, ResourceKindEnum.AI.value])
    @pytest.mark.parametrize(
        ("auth_config", "gateway_oauth2_app_enabled", "expected"),
        [
            # 用户认证 + 应用认证：用户委托 token 走应用通道，缺少凭证交给旧流程
            (
                {"auth_verified_required": True, "app_verified_required": True},
                True,
                {"support_public": False, "support_personal": False, "support_app": True, "challenge": False},
            ),
            # 旧默认配置（字段缺省时 U、A 视为 true）
            (
                {},
                True,
                {"support_public": False, "support_personal": False, "support_app": True, "challenge": False},
            ),
            # 仅应用认证：应用 token 走应用通道
            (
                {"auth_verified_required": False, "app_verified_required": True},
                True,
                {"support_public": False, "support_personal": False, "support_app": True, "challenge": False},
            ),
            # public 开启：缺少凭证返回 401
            (
                {"auth_verified_required": True, "app_verified_required": True, "oauth2_public_client_enabled": True},
                True,
                {"support_public": True, "support_personal": False, "support_app": True, "challenge": True},
            ),
            # personal 开启、应用认证关闭
            (
                {
                    "auth_verified_required": True,
                    "app_verified_required": False,
                    "oauth2_personal_client_enabled": True,
                },
                True,
                {"support_public": False, "support_personal": True, "support_app": False, "challenge": True},
            ),
            # 网关关闭应用通道，public 不受影响
            (
                {
                    "auth_verified_required": True,
                    "app_verified_required": True,
                    "oauth2_public_client_enabled": True,
                    "oauth2_personal_client_enabled": True,
                },
                False,
                {"support_public": True, "support_personal": True, "support_app": False, "challenge": True},
            ),
            # 网关关闭应用通道，且无 public/personal：不注入
            ({"auth_verified_required": True, "app_verified_required": True}, False, None),
            ({"auth_verified_required": False, "app_verified_required": True}, False, None),
            # 用户认证但不要求应用认证、无 public/personal：不注入
            ({"auth_verified_required": True, "app_verified_required": False}, True, None),
            # 无需认证：不注入
            ({"auth_verified_required": False, "app_verified_required": False}, True, None),
        ],
    )
    def test_convert_route_injects_oauth2_plugins(
        self,
        mock_release_data,
        resource_kind,
        auth_config,
        gateway_oauth2_app_enabled,
        expected,
    ):
        mock_release_data.gateway.oauth2_app_enabled = gateway_oauth2_app_enabled
        resource = _standard_resource() if resource_kind == ResourceKindEnum.STANDARD.value else _ai_resource()
        resource["contexts"]["resource_auth"]["config"] = json.dumps(auth_config)
        convertor = self._convertor_for(mock_release_data, resource_kind)

        oauth2_plugins = self._oauth2_plugins(convertor._convert_http_route(resource))

        if expected is None:
            assert oauth2_plugins == {}
            return

        assert oauth2_plugins == {
            "bk-oauth2-protected-resource": {"challenge_on_missing_credential": expected["challenge"]},
            "bk-oauth2-verify": {},
            "bk-oauth2-appcode-validate": {
                "support_public": expected["support_public"],
                "support_personal": expected["support_personal"],
                "support_app": expected["support_app"],
            },
            "bk-oauth2-audience-validate": {},
        }

    @pytest.mark.parametrize("resource_kind", [ResourceKindEnum.STANDARD.value, ResourceKindEnum.AI.value])
    def test_convert_route_skips_oauth2_plugins_on_old_data_plane(self, mock_release_data, resource_kind):
        resource = _standard_resource() if resource_kind == ResourceKindEnum.STANDARD.value else _ai_resource()
        resource["contexts"]["resource_auth"]["config"] = json.dumps(
            {"auth_verified_required": True, "app_verified_required": True, "oauth2_public_client_enabled": True}
        )
        convertor = self._convertor_for(mock_release_data, resource_kind, apisix_version=APISIX_VERSION_3_13)

        assert self._oauth2_plugins(convertor._convert_http_route(resource)) == {}

    @pytest.mark.parametrize("resource_kind", [ResourceKindEnum.STANDARD.value, ResourceKindEnum.AI.value])
    @pytest.mark.parametrize(
        ("token_source_config", "personal_enabled", "expected"),
        [
            # 绑定即屏蔽应用通道，不区分 source、allow_fallback
            ({"source": "bearer"}, False, None),
            ({}, False, None),
            ({"source": "api_key", "allow_fallback": False}, False, None),
            ({"source": "api_key", "allow_fallback": True}, False, None),
            # 已开启 personal：按原条件下发，仅关闭应用通道
            ({"source": "bearer"}, True, {"support_personal": True, "support_app": False, "challenge": True}),
            ({}, True, {"support_personal": True, "support_app": False, "challenge": True}),
            (
                {"source": "api_key", "allow_fallback": False},
                True,
                {"support_personal": True, "support_app": False, "challenge": True},
            ),
            # 未绑定：沿用原注入规则
            (None, False, {"support_personal": False, "support_app": True, "challenge": False}),
            (None, True, {"support_personal": True, "support_app": True, "challenge": True}),
        ],
    )
    def test_convert_route_disables_app_channel_for_access_token_source(
        self,
        mock_release_data,
        resource_kind,
        token_source_config,
        personal_enabled,
        expected,
    ):
        resource = _standard_resource() if resource_kind == ResourceKindEnum.STANDARD.value else _ai_resource()
        resource["contexts"]["resource_auth"]["config"] = json.dumps(
            {
                "auth_verified_required": True,
                "app_verified_required": True,
                "oauth2_personal_client_enabled": personal_enabled,
            }
        )
        if token_source_config is not None:
            # ReleaseData 从同一份快照的 plugins 构造 PluginData
            resource["plugins"] = [{"type": "bk-access-token-source", "config": token_source_config}]
            mock_release_data.get_resource_plugins.return_value = [
                PluginData("bk-access-token-source", token_source_config, "resource")
            ]
        convertor = self._convertor_for(mock_release_data, resource_kind)

        route = convertor._convert_http_route(resource)
        oauth2_plugins = self._oauth2_plugins(route)

        if token_source_config is not None:
            assert route.plugins["bk-access-token-source"].model_dump(exclude_none=True) == token_source_config
        if expected is None:
            assert oauth2_plugins == {}
            return

        assert oauth2_plugins == {
            "bk-oauth2-protected-resource": {"challenge_on_missing_credential": expected["challenge"]},
            "bk-oauth2-verify": {},
            "bk-oauth2-appcode-validate": {
                "support_public": False,
                "support_personal": expected["support_personal"],
                "support_app": expected["support_app"],
            },
            "bk-oauth2-audience-validate": {},
        }

    def test_generated_oauth2_plugin_overwrites_historical_resource_binding(self, mock_release_data):
        resource = _standard_resource()
        resource["contexts"]["resource_auth"]["config"] = json.dumps(
            {
                "auth_verified_required": True,
                "app_verified_required": True,
                "oauth2_public_client_enabled": True,
                "oauth2_personal_client_enabled": False,
            }
        )
        mock_release_data.get_resource_plugins.return_value = [
            PluginData(
                "bk-oauth2-appcode-validate",
                {"support_public": False, "support_personal": True},
                "resource",
            )
        ]
        convertor = self._convertor_for(mock_release_data, ResourceKindEnum.STANDARD.value)

        route = convertor._convert_http_route(resource)

        assert route.plugins["bk-oauth2-appcode-validate"].model_dump(exclude_none=True) == {
            "support_public": True,
            "support_personal": False,
            "support_app": True,
        }

    @pytest.mark.parametrize(
        ("resource_kind", "backend_kind"),
        [
            (ResourceKindEnum.AI.value, BackendKindEnum.STANDARD.value),
            (ResourceKindEnum.STANDARD.value, BackendKindEnum.AI.value),
        ],
    )
    def test_convert_route_trusts_resource_backend_kind_relationship(
        self,
        mock_release_data,
        resource_kind,
        backend_kind,
    ):
        resource = _ai_resource()
        resource["kind"] = resource_kind
        mock_release_data.stage_backend_configs = {10: _backend_snapshot(10, backend_kind)}
        convertor = RouteConvertor(
            release_data=mock_release_data,
            backend_service_mapping={10: "model-service-id"},
            publish_id=123,
            apisix_version=APISIX_VERSION_3_16,
        )

        route = convertor._convert_http_route(resource)

        assert route is not None
        assert route.service_id == "model-service-id"

    def test_convert_http_route_with_any_method(self, convertor, mock_release_data):
        """Test _convert_http_route with ANY method"""
        resource = {
            "id": 1,
            "name": "test-resource",
            "method": "ANY",
            "path": "/test/path",
            "disabled_stages": [],
            "proxy": {
                "type": ProxyTypeEnum.HTTP.value,
                "backend_id": 1,
                "config": json.dumps({"method": "ANY", "path": "/backend/path"}),
            },
            "contexts": {"resource_auth": {"config": json.dumps({})}},
        }

        route = convertor._convert_http_route(resource)
        assert route is not None
        assert route.methods == []

    def test_convert_http_route_disabled_stage(self, convertor, mock_release_data):
        """Test _convert_http_route with disabled stage"""
        resource = {
            "id": 1,
            "name": "test-resource",
            "method": "GET",
            "path": "/test/path",
            "disabled_stages": ["test-stage"],
            "proxy": {
                "type": ProxyTypeEnum.HTTP.value,
                "backend_id": 1,
                "config": json.dumps({}),
            },
            "contexts": {"resource_auth": {"config": json.dumps({})}},
        }

        route = convertor._convert_http_route(resource)
        assert route is None

    def test_convert_http_route_non_http_proxy(self, convertor, mock_release_data):
        """Test _convert_http_route with non-HTTP proxy type"""
        resource = {
            "id": 1,
            "name": "test-resource",
            "method": "GET",
            "path": "/test/path",
            "disabled_stages": [],
            "proxy": {
                "type": "MOCK",
                "backend_id": 1,
                "config": json.dumps({}),
            },
            "contexts": {"resource_auth": {"config": json.dumps({})}},
        }

        route = convertor._convert_http_route(resource)
        assert route is None

    def test_convert_http_route_missing_backend_id(self, convertor, mock_release_data):
        """Test _convert_http_route with missing backend_id"""
        resource = {
            "id": 1,
            "name": "test-resource",
            "method": "GET",
            "path": "/test/path",
            "disabled_stages": [],
            "proxy": {
                "type": ProxyTypeEnum.HTTP.value,
                "backend_id": 0,
                "config": json.dumps({}),
            },
            "contexts": {"resource_auth": {"config": json.dumps({})}},
        }

        with pytest.raises(ValueError, match="backend_id is 0 or not set"):
            convertor._convert_http_route(resource)

    def test_convert_http_route_with_websocket(self, convertor, mock_release_data):
        """Test _convert_http_route with websocket enabled"""
        resource = {
            "id": 1,
            "name": "test-resource",
            "method": "GET",
            "path": "/test/path",
            "disabled_stages": [],
            "enable_websocket": True,
            "proxy": {
                "type": ProxyTypeEnum.HTTP.value,
                "backend_id": 1,
                "config": json.dumps({}),
            },
            "contexts": {"resource_auth": {"config": json.dumps({})}},
        }

        route = convertor._convert_http_route(resource)
        assert route.enable_websocket is True

    def test_convert_uris_simple(self, convertor, mock_release_data):
        """Test _convert_uris with simple path"""
        uris, priority = convertor._convert_uris("/test/path", match_subpath=False)
        assert len(uris) == 2
        assert "/api/test-gateway/test-stage/test/path" in uris
        assert "/api/test-gateway/test-stage/test/path/" in uris
        assert priority == 0

    def test_convert_uris_with_match_subpath(self, convertor, mock_release_data):
        """Test _convert_uris with match_subpath"""
        uris, priority = convertor._convert_uris("/test/path", match_subpath=True)
        assert len(uris) == 2
        assert "/api/test-gateway/test-stage/test/path" in uris
        assert f"/api/test-gateway/test-stage/test/path/*{SUBPATH_PARAM_NAME}" in uris
        assert priority < 0  # Should be negative due to MATCH_SUB_PATH_PRIORITY

    def test_convert_uris_with_params(self, convertor, mock_release_data):
        """Test _convert_uris with path parameters"""
        uris, priority = convertor._convert_uris("/test/:id/path", match_subpath=False)
        assert len(uris) == 1
        assert "/api/test-gateway/test-stage/test/:id/path/?" in uris
        assert priority == 0

    def test_convert_uris_with_params_and_match_subpath(self, convertor, mock_release_data):
        # /test/{id}/path -> /test/:id/path/
        uris, priority = convertor._convert_uris("/test/{id}/path", match_subpath=True)
        assert len(uris) == 2
        assert "/api/test-gateway/test-stage/test/:id/path" in uris
        assert f"/api/test-gateway/test-stage/test/:id/path/*{SUBPATH_PARAM_NAME}" in uris
        assert priority < 0  # Should be negative due to MATCH_SUB_PATH_PRIORITY

    def test_convert_uris_with_params_and_no_match_subpath(self, convertor, mock_release_data):
        uris, priority = convertor._convert_uris("/test/{id}/path", match_subpath=False)
        assert len(uris) == 1
        assert "/api/test-gateway/test-stage/test/:id/path/?" in uris
        assert priority == 0

    def test_convert_route_timeout(self, convertor):
        """Test _convert_route_timeout method"""
        # With timeout
        resource_proxy = {"timeout": 60}
        timeout = convertor._convert_route_timeout(resource_proxy)
        assert timeout is not None
        assert isinstance(timeout, Timeout)
        assert timeout.connect == 60
        assert timeout.send == 60
        assert timeout.read == 60

        # Without timeout
        resource_proxy = {}
        timeout = convertor._convert_route_timeout(resource_proxy)
        assert timeout is None

    def test_convert_route_timeout_none(self, convertor):
        """Test _convert_route_timeout method with None"""
        resource_proxy = {}
        timeout = convertor._convert_route_timeout(resource_proxy)
        assert timeout is None

    def test_build_resource_context_plugin(self, convertor):
        resource = {
            "id": 1,
            "name": "test-resource",
            "contexts": {
                "resource_auth": {
                    "config": json.dumps(
                        {
                            "app_verified_required": True,
                            "auth_verified_required": False,
                            "resource_perm_required": False,
                            "skip_auth_verification": True,
                        }
                    )
                }
            },
        }

        plugin = convertor._build_resource_context_plugin(resource)

        assert plugin.model_dump(exclude_none=True) == {
            "bk_resource_id": 1,
            "bk_resource_name": "test-resource",
            "bk_resource_kind": ResourceKindEnum.STANDARD.value,
            "bk_resource_auth": {
                "verified_app_required": True,
                "verified_user_required": False,
                "resource_perm_required": False,
                "skip_user_verification": True,
            },
        }

    def test_build_bk_proxy_rewrite_config_simple(self, convertor, mock_release_data):
        """Test _build_bk_proxy_rewrite_config with simple config"""
        resource_proxy = {"path": "/backend/path", "method": "POST"}
        config = convertor._build_bk_proxy_rewrite_config(resource_proxy)
        assert "uri" in config
        assert config["uri"] == "/backend/path"
        assert config["method"] == "POST"

    def test_build_bk_proxy_rewrite_config_with_match_subpath(self, convertor, mock_release_data):
        """Test _build_bk_proxy_rewrite_config with match_subpath"""
        resource_proxy = {"path": "/backend/path", "match_subpath": True}
        config = convertor._build_bk_proxy_rewrite_config(resource_proxy)
        assert config["match_subpath"] is True
        assert config["subpath_param_name"] == SUBPATH_PARAM_NAME
        assert config["uri"] == f"/backend/path/${{{SUBPATH_PARAM_NAME}}}"

    def test_build_bk_proxy_rewrite_config_with_any_method(self, convertor, mock_release_data):
        """Test _build_bk_proxy_rewrite_config with ANY method"""
        resource_proxy = {"path": "/backend/path", "method": "ANY"}
        config = convertor._build_bk_proxy_rewrite_config(resource_proxy)
        assert "method" not in config

    def test_build_bk_proxy_rewrite_config_with_upstream_uri(self, convertor, mock_release_data):
        # URI should be rendered with ${env.varName}
        resource_proxy = {"path": "/api/{env.env}/users/{userId}/profile", "method": "GET"}
        config = convertor._build_bk_proxy_rewrite_config(resource_proxy)
        assert config["uri"] == "/api/test/users/${userId}/profile"
        assert config["method"] == "GET"

    def test_get_release_version_detect_route(self, mock_release_data, backend_service_mapping):
        """Test _get_release_version_detect_route method"""
        convertor = RouteConvertor(
            release_data=mock_release_data,
            backend_service_mapping=backend_service_mapping,
            publish_id=12345,
            apisix_version=APISIX_VERSION_3_13,
            revoke_flag=False,
        )
        route = convertor._get_release_version_detect_route()
        assert route.id == "test-gateway.test-stage.-1"
        assert "builtin-mock-release-version" in route.name
        assert route.uris == ["/api/test-gateway/test-stage/__apigw_version"]
        assert route.methods == [HttpMethodEnum.GET]
        assert "bk-mock" in route.plugins
        assert route.timeout is not None
        assert route.timeout.connect == 60

    def test_calculate_match_subpath_route_priority(self, convertor):
        """Test _calculate_match_subpath_route_priority method with various path inputs."""
        test_cases = [
            {"path": "a/b/c", "expected": MATCH_SUB_PATH_PRIORITY + 5},
            {"path": "a/:abc/c", "expected": MATCH_SUB_PATH_PRIORITY + 5},
            {"path": "", "expected": MATCH_SUB_PATH_PRIORITY},
            {"path": "a/abc/c", "expected": MATCH_SUB_PATH_PRIORITY + 7},
            {"path": "test", "expected": MATCH_SUB_PATH_PRIORITY + 4},
            {"path": ":id/:name/:type", "expected": MATCH_SUB_PATH_PRIORITY + 5},
            {"path": "api/:version/users/:id", "expected": MATCH_SUB_PATH_PRIORITY + 13},
            {"path": "/", "expected": MATCH_SUB_PATH_PRIORITY + 1},
            {"path": "api/v1/users/:id/profile", "expected": MATCH_SUB_PATH_PRIORITY + 22},
        ]

        for test_case in test_cases:
            result = convertor._calculate_match_subpath_route_priority(test_case["path"])
            assert result == test_case["expected"], (
                f"Failed for path '{test_case['path']}': expected {test_case['expected']}, got {result}"
            )

    def test_calculate_match_subpath_route_priority_edge_cases(self, convertor):
        """Test edge cases for _calculate_match_subpath_route_priority method."""
        # Test with only colons (should be replaced with 'a')
        # ":::" -> split by "/" -> [":::"] -> replace "::" with "a" -> ["a"] -> join -> "a" -> len = 1
        result = convertor._calculate_match_subpath_route_priority(":::")
        expected = MATCH_SUB_PATH_PRIORITY + 1
        assert result == expected

        # Test with empty segments
        # "a//b" -> split by "/" -> ["a", "", "b"] -> no changes -> join -> "a//b" -> len = 4
        result = convertor._calculate_match_subpath_route_priority("a//b")
        expected = MATCH_SUB_PATH_PRIORITY + 4
        assert result == expected

        # Test with leading and trailing slashes
        # "/a/b/" -> split by "/" -> ["", "a", "b", ""] -> no changes -> join -> "/a/b/" -> len = 5
        result = convertor._calculate_match_subpath_route_priority("/a/b/")
        expected = MATCH_SUB_PATH_PRIORITY + 5
        assert result == expected
