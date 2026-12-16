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
from types import SimpleNamespace

import pytest
from django_dynamic_fixture import G

from apigateway.apps.data_plane.constants import DataPlaneApisixVersionEnum
from apigateway.biz.resource_version import ResourceVersionHandler
from apigateway.controller.constants import DELETE_PUBLISH_ID
from apigateway.controller.distributor.base import DATA_PLANE_CONNECTION_CHECK_FAILED_MESSAGE, BaseDistributor
from apigateway.controller.distributor.connection import (
    DistributorConnectionError,
    check_gateway_distributor_connection,
)
from apigateway.controller.distributor.etcd import GatewayResourceDistributor, GlobalResourceDistributor, SyncFail
from apigateway.core.models import Backend, BackendConfig, Proxy, ResourceVersion

APISIX_VERSION_3_13 = DataPlaneApisixVersionEnum.V3_13.value
APISIX_VERSION_3_16 = DataPlaneApisixVersionEnum.V3_16.value


class TestSyncFail:
    """Test SyncFail exception"""

    def test_sync_fail_creation(self):
        """Test creating SyncFail exception"""
        resources = ["resource1", "resource2"]
        exc = SyncFail(resources)

        assert exc.resources == resources
        assert "sync resources failed" in str(exc)
        assert "resource1" in str(exc)

    def test_sync_fail_empty_resources(self):
        """Test SyncFail with empty resources"""
        exc = SyncFail([])
        assert exc.resources == []
        assert "sync resources failed" in str(exc)


class TestGatewayResourceDistributor:
    """Test GatewayResourceDistributor class"""

    def test_etcd_distributor_is_base_distributor(self, mocker):
        """Test that EtcdDistributor is a BaseDistributor"""
        mock_release = mocker.Mock()
        mock_release.gateway = mocker.Mock()
        mock_release.gateway.name = "test-gateway"
        mock_release.stage = mocker.Mock()
        mock_release.stage.name = "prod"
        mock_data_plane = mocker.Mock()
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        assert isinstance(distributor, BaseDistributor)

    def test_test_connection_success(self, mocker):
        mock_release = mocker.Mock()
        mock_data_plane = mocker.Mock()
        mock_data_plane.id = 1
        mock_data_plane.name = "default"
        mock_etcd_client = mocker.Mock()
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client", return_value=mock_etcd_client)

        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        success, message = distributor.test_connection()

        assert success is True
        assert message == "ok"
        mock_etcd_client.status.assert_called_once()

    def test_test_connection_failure(self, mocker):
        mock_release = mocker.Mock()
        mock_data_plane = mocker.Mock()
        mock_data_plane.id = 1
        mock_data_plane.name = "default"
        mock_etcd_client = mocker.Mock()
        mock_etcd_client.status.side_effect = RuntimeError("connect failed")
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client", return_value=mock_etcd_client)

        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        success, message = distributor.test_connection()

        assert success is False
        assert message == DATA_PLANE_CONNECTION_CHECK_FAILED_MESSAGE.format(id=1, name="default")
        assert "connect failed" not in message

    def test_check_gateway_distributor_connection_client_init_failure(self, mocker):
        mock_release = mocker.Mock()
        mock_data_plane = mocker.Mock()
        mock_data_plane.id = 1
        mock_data_plane.name = "default"
        mock_data_plane.etcd_configs = {}
        mocker.patch(
            "apigateway.controller.distributor.etcd.new_etcd_client",
            side_effect=RuntimeError("connect failed"),
        )

        with pytest.raises(DistributorConnectionError) as err:
            check_gateway_distributor_connection(mock_release, mock_data_plane)

        message = str(err.value)
        assert message == DATA_PLANE_CONNECTION_CHECK_FAILED_MESSAGE.format(id=1, name="default")
        assert "connect failed" not in message

    def test_gateway_property(self, mocker):
        """Test gateway property"""
        mock_release = mocker.Mock()
        mock_release.gateway = mocker.Mock()
        mock_release.gateway.name = "test-gateway"
        mock_data_plane = mocker.Mock()
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        assert distributor.gateway == mock_release.gateway

    def test_stage_property(self, mocker):
        """Test stage property"""
        mock_release = mocker.Mock()
        mock_release.stage = mocker.Mock()
        mock_release.stage.name = "prod"
        mock_data_plane = mocker.Mock()
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        assert distributor.stage == mock_release.stage

    def test_get_registry(self, mocker):
        """Test _get_registry method"""
        mock_gateway = mocker.Mock()
        mock_gateway.name = "test-gateway"

        mock_stage = mocker.Mock()
        mock_stage.name = "prod"

        # Mock EtcdRegistry
        mock_etcd_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")

        mock_release = mocker.Mock()
        mock_release.gateway = mock_gateway
        mock_release.stage = mock_stage
        mock_data_plane = mocker.Mock()
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        # FIXME: mock release
        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        registry = distributor._get_registry(mock_gateway, mock_stage)

        # Verify EtcdRegistry was called with correct key_prefix
        mock_etcd_registry.assert_called_once()
        call_args = mock_etcd_registry.call_args[1]
        assert "key_prefix" in call_args
        assert "test-gateway" in call_args["key_prefix"]
        assert "prod" in call_args["key_prefix"]

    def test_get_registry_should_fail_when_prefix_is_empty(self, mocker):
        mock_gateway = mocker.Mock()
        mock_gateway.name = "test-gateway"
        mock_stage = mocker.Mock()
        mock_stage.name = "prod"
        mock_release = mocker.Mock()
        mock_release.gateway = mock_gateway
        mock_release.stage = mock_stage
        mock_data_plane = mocker.Mock()
        mock_data_plane.id = 1
        mock_data_plane.etcd_namespace_prefix = ""
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)

        with pytest.raises(ValueError, match="etcd_namespace_prefix is empty"):
            distributor._get_registry(mock_gateway, mock_stage)

    @pytest.mark.django_db
    def test_distribute_skips_unreferenced_backend_with_forbidden_rendered_address(
        self, mocker, settings, fake_release_v2, fake_backend, fake_resource
    ):
        settings.FORBIDDEN_HOSTS = ["blocked.example.com:8443"]
        gateway = fake_release_v2.gateway
        stage = fake_release_v2.stage
        stage.vars = {"domain": "blocked.example.com"}
        stage.save(update_fields=["_vars"])

        unused_backend = G(Backend, gateway=gateway, name="unused")
        blocked_backend = G(Backend, gateway=gateway, name="blocked")
        for backend, host in ((unused_backend, "idle.example.com"), (blocked_backend, "{env.domain}:8443")):
            G(
                BackendConfig,
                gateway=gateway,
                stage=stage,
                backend=backend,
                _config={"hosts": [{"host": host, "scheme": "https"}]},
            )

        # Editing the draft does not change which backend the selected version references.
        Proxy.objects.filter(resource=fake_resource).update(backend=blocked_backend)
        data_plane = SimpleNamespace(
            name="test", apisix_version=APISIX_VERSION_3_16, etcd_namespace_prefix="/test", etcd_configs={}
        )
        etcd_client = mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client").return_value
        prefix = f"/test/v2/gateway/{gateway.name}/{stage.name}/"
        service_id_prefix = f"{gateway.name}.{stage.name[:10]}.{stage.pk}-"
        blocked_key = f"{prefix}service/{service_id_prefix}{blocked_backend.pk}"
        etcd_client.get_prefix.return_value = [(None, SimpleNamespace(key=blocked_key.encode()))]
        etcd_client.delete.return_value = True
        mocker.patch("apigateway.service.gateway_jwt.GatewayJWTHandler.get_private_key", return_value="test-key")

        distributor = GatewayResourceDistributor(fake_release_v2, data_plane)
        assert distributor.distribute(release_task_id="test-task-id", publish_id=123) == (True, "")

        payloads = {call.args[0]: json.loads(call.args[1]) for call in etcd_client.put.call_args_list}
        used_service_id = f"{service_id_prefix}{fake_backend.pk}"
        assert {key for key in payloads if key.startswith(f"{prefix}service/")} == {
            f"{prefix}service/{used_service_id}",
            f"{prefix}service/{service_id_prefix}{unused_backend.pk}",
        }
        assert (
            payloads[f"{prefix}route/{gateway.name}.{stage.name}.{fake_resource.pk}"]["service_id"] == used_service_id
        )
        etcd_client.delete.assert_called_once_with(blocked_key)

        # A new version that references the same backend must fail before touching etcd.
        fake_release_v2.resource_version = G(
            ResourceVersion,
            gateway=gateway,
            schema_version=fake_release_v2.resource_version.schema_version,
            _data=json.dumps(ResourceVersionHandler.make_version(gateway)),
        )
        etcd_client.reset_mock()
        success, message = distributor.distribute(release_task_id="test-task-id", publish_id=124)
        assert success is False
        assert f"backend {blocked_backend.pk} has a forbidden host or port" in message
        etcd_client.get_prefix.assert_not_called()
        etcd_client.put.assert_not_called()
        etcd_client.delete.assert_not_called()

    def test_distribute_success(self, mocker):
        """Test distribute method success case"""
        mock_release = mocker.Mock()
        mock_release.gateway = mocker.Mock()
        mock_release.gateway.name = "test-gateway"
        mock_release.stage = mocker.Mock()
        mock_release.stage.name = "prod"

        # Mock dependencies
        mock_convertor = mocker.patch(
            "apigateway.controller.distributor.etcd.GatewayApisixResourceTransformer", autospec=True
        )
        mock_convertor_instance = mock_convertor.return_value
        resources = [mocker.sentinel.release_marker, mocker.sentinel.detect_route]
        mock_convertor_instance.get_transformed_resources.return_value = resources

        mock_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")
        mock_registry_instance = mock_registry.return_value
        mock_registry_instance.sync_resources_by_key_prefix.return_value = []

        mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")

        mock_data_plane = mocker.Mock()
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        success, message = distributor.distribute(release_task_id="test-task-id", publish_id=123)

        assert success is True
        assert message == ""

        mock_registry_instance.sync_resources_by_key_prefix.assert_called_once_with(resources)
        mock_convertor.return_value.transform.assert_called_once_with()
        mock_convertor.assert_called_once_with(mock_release, mock_data_plane.apisix_version, publish_id=123)

    def test_distribute_failure(self, mocker):
        """Test distribute method failure case"""
        mock_release = mocker.Mock()
        mock_release.gateway = mocker.Mock()
        mock_release.gateway.name = "test-gateway"
        mock_release.stage = mocker.Mock()
        mock_release.stage.name = "prod"

        # Mock dependencies to raise exception
        mock_convertor = mocker.patch("apigateway.controller.distributor.etcd.GatewayApisixResourceTransformer")
        mock_convertor.return_value.transform.side_effect = Exception("Test error")

        registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry").return_value
        mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")

        mock_data_plane = mocker.Mock()
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        success, message = distributor.distribute(release_task_id="test-task-id", publish_id=123)

        assert success is False
        assert "distribute gateway resources to etcd failed" in message
        assert "Test error" in message
        registry.sync_resources_by_key_prefix.assert_not_called()

    def test_revoke_with_delete_publish_id(self, mocker):
        """Test revoke method with DELETE_PUBLISH_ID"""
        mock_release = mocker.Mock()
        mock_release.gateway = mocker.Mock()
        mock_release.gateway.name = "test-gateway"
        mock_release.gateway.is_ai_gateway = False
        mock_release.stage = mocker.Mock()
        mock_release.stage.name = "prod"
        mock_release.resource_version = mocker.Mock()
        mock_release.resource_version.version = "1.0.0"

        # mock_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")
        # mock_registry_instance = mock_registry.return_value
        mock_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")
        mock_registry_instance = mock_registry.return_value
        mock_registry_instance.sync_resources_by_key_prefix.return_value = []

        mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")

        mock_data_plane = mocker.Mock()
        mock_data_plane.apisix_version = APISIX_VERSION_3_13
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        success, message = distributor.revoke(release_task_id="test-task-id", publish_id=DELETE_PUBLISH_ID)

        assert success is True
        assert message == "ok"
        mock_registry_instance.delete_resources_by_key_prefix.assert_called_once()

    def test_revoke_with_regular_publish_id(self, mocker):
        """Test revoke method with regular publish_id"""
        mock_release = mocker.Mock()
        mock_release.gateway = mocker.Mock()
        mock_release.gateway.name = "test-gateway"
        mock_release.stage = mocker.Mock()
        mock_release.stage.name = "prod"

        mock_convertor = mocker.patch(
            "apigateway.controller.distributor.etcd.GatewayApisixResourceTransformer", autospec=True
        )
        mock_convertor_instance = mock_convertor.return_value
        resources = [mocker.sentinel.release_marker, mocker.sentinel.detect_route]
        mock_convertor_instance.get_transformed_resources.return_value = resources

        mock_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")
        mock_registry_instance = mock_registry.return_value
        mock_registry_instance.sync_resources_by_key_prefix.return_value = []

        mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")

        mock_data_plane = mocker.Mock()
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        success, message = distributor.revoke(release_task_id="test-task-id", publish_id=123)

        assert success is True
        assert message == "ok"
        mock_registry_instance.delete_resources_by_key_prefix.assert_called_once()

        mock_registry_instance.sync_resources_by_key_prefix.assert_called_once_with(resources)
        mock_convertor.return_value.transform.assert_called_once_with()
        mock_convertor.assert_called_once_with(
            mock_release, mock_data_plane.apisix_version, publish_id=123, revoke_flag=True
        )

    def test_revoke_failure(self, mocker):
        """Test revoke method failure case"""
        mock_release = mocker.Mock()
        mock_release.gateway = mocker.Mock()
        mock_release.gateway.name = "test-gateway"
        mock_release.gateway.is_ai_gateway = False
        mock_release.stage = mocker.Mock()
        mock_release.stage.name = "prod"

        mock_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")
        mock_registry_instance = mock_registry.return_value
        mock_registry_instance.delete_resources_by_key_prefix.side_effect = Exception("Delete error")

        mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")

        mock_data_plane = mocker.Mock()
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        success, message = distributor.revoke(release_task_id="test-task-id", publish_id=123)

        assert success is False
        assert "revoke gateway resources from etcd failed" in message
        assert "Delete error" in message

    def test_distribute_passes_data_plane_apisix_version(self, mocker):
        """distribute should pass the data plane apisix_version into the transformer"""
        mock_release = mocker.Mock()
        mock_release.gateway = mocker.Mock()
        mock_release.gateway.name = "test-gateway"
        mock_release.stage = mocker.Mock()
        mock_release.stage.name = "prod"

        mock_transformer = mocker.patch("apigateway.controller.distributor.etcd.GatewayApisixResourceTransformer")
        mock_transformer.return_value.get_transformed_resources.return_value = []
        mock_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")
        mock_registry.return_value.sync_resources_by_key_prefix.return_value = []
        mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")

        mock_data_plane = mocker.Mock()
        mock_data_plane.apisix_version = APISIX_VERSION_3_16
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        distributor.distribute(release_task_id="test-task-id", publish_id=123)

        assert mock_transformer.call_args.args[1] == APISIX_VERSION_3_16

    def test_revoke_passes_data_plane_apisix_version(self, mocker):
        """revoke should pass the data plane apisix_version into the transformer"""
        mock_release = mocker.Mock()
        mock_release.gateway = mocker.Mock()
        mock_release.gateway.name = "test-gateway"
        mock_release.stage = mocker.Mock()
        mock_release.stage.name = "prod"

        mock_transformer = mocker.patch("apigateway.controller.distributor.etcd.GatewayApisixResourceTransformer")
        mock_transformer.return_value.get_transformed_resources.return_value = []
        mock_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")
        mock_registry.return_value.sync_resources_by_key_prefix.return_value = []
        mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")

        mock_data_plane = mocker.Mock()
        mock_data_plane.apisix_version = APISIX_VERSION_3_16
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GatewayResourceDistributor(mock_release, mock_data_plane)
        distributor.revoke(release_task_id="test-task-id", publish_id=123)

        assert mock_transformer.call_args.args[1] == APISIX_VERSION_3_16


class TestGlobalResourceDistributor:
    """Test GlobalResourceDistributor class"""

    def test_global_distributor_is_base_distributor(self, mocker):
        """Test that GlobalResourceDistributor is a BaseDistributor"""
        mock_data_plane = mocker.Mock()
        mock_data_plane.etcd_configs = {"host": "127.0.0.1", "port": 2379}
        mock_data_plane.etcd_namespace_prefix = "/bk-gateway"
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GlobalResourceDistributor(mock_data_plane)
        assert isinstance(distributor, BaseDistributor)

    def test_get_registry(self, mocker):
        """Test _get_registry method returns EtcdRegistry with correct key prefix"""
        # Mock GlobalKeyPrefixHandler
        mock_key_prefix_handler = mocker.patch("apigateway.controller.distributor.etcd.GlobalKeyPrefixHandler")
        mock_handler_instance = mock_key_prefix_handler.return_value
        mock_handler_instance.get_release_key_prefix.return_value = "test/global/prefix/"

        # Mock EtcdRegistry
        mock_etcd_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client", return_value=mocker.Mock())

        mock_data_plane = mocker.Mock()
        mock_data_plane.etcd_configs = {"host": "127.0.0.1", "port": 2379}
        mock_data_plane.etcd_namespace_prefix = "/bk-gateway"

        distributor = GlobalResourceDistributor(mock_data_plane)
        registry = distributor._get_registry()

        # Verify GlobalKeyPrefixHandler was called
        mock_key_prefix_handler.assert_called_once()
        mock_handler_instance.get_release_key_prefix.assert_called_once()

        # Verify EtcdRegistry was called with correct key_prefix
        mock_etcd_registry.assert_called_once()
        call_args = mock_etcd_registry.call_args[1]
        assert call_args["key_prefix"] == "test/global/prefix/"
        assert "etcd_client" in call_args
        assert registry == mock_etcd_registry.return_value

    def test_distribute_success(self, mocker):
        """Test distribute method success case"""
        # Mock GlobalApisixResourceTransformer
        mock_transformer = mocker.patch("apigateway.controller.distributor.etcd.GlobalApisixResourceTransformer")
        mock_transformer_instance = mock_transformer.return_value
        mock_transformer_instance.get_transformed_resources.return_value = [
            {"type": "route", "name": "test-route"},
            {"type": "service", "name": "test-service"},
        ]

        # Mock EtcdRegistry
        mock_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")
        mock_registry_instance = mock_registry.return_value
        mock_registry_instance.sync_resources_by_key_prefix.return_value = []

        # Mock ReleaseProcedureLogger
        mock_logger = mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")

        mock_data_plane = mocker.Mock()
        mock_data_plane.etcd_configs = {"host": "127.0.0.1", "port": 2379}
        mock_data_plane.etcd_namespace_prefix = "/bk-gateway"
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GlobalResourceDistributor(mock_data_plane)
        success, message = distributor.distribute(release_task_id="test-task-id", publish_id=123)

        # Verify success
        assert success is True
        assert message == "ok"

        # Verify transformer was called
        mock_transformer_instance.transform.assert_called_once()
        mock_transformer_instance.get_transformed_resources.assert_called_once()

        # Verify registry sync was called with correct resources
        mock_registry_instance.sync_resources_by_key_prefix.assert_called_once()
        call_args = mock_registry_instance.sync_resources_by_key_prefix.call_args[0][0]
        assert len(call_args) == 2
        assert {"type": "route", "name": "test-route"} in call_args
        assert {"type": "service", "name": "test-service"} in call_args

    def test_distribute_sync_fail(self, mocker):
        """Test distribute method when sync fails with SyncFail exception"""
        # Mock GlobalApisixResourceTransformer
        mock_transformer = mocker.patch("apigateway.controller.distributor.etcd.GlobalApisixResourceTransformer")
        mock_transformer_instance = mock_transformer.return_value
        mock_transformer_instance.get_transformed_resources.return_value = [{"type": "route", "name": "test-route"}]

        # Mock EtcdRegistry to return failed resources
        mock_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")
        mock_registry_instance = mock_registry.return_value
        mock_registry_instance.sync_resources_by_key_prefix.return_value = [{"type": "route", "name": "failed-route"}]

        # Mock ReleaseProcedureLogger
        mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")

        mock_data_plane = mocker.Mock()
        mock_data_plane.etcd_configs = {"host": "127.0.0.1", "port": 2379}
        mock_data_plane.etcd_namespace_prefix = "/bk-gateway"
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GlobalResourceDistributor(mock_data_plane)
        success, message = distributor.distribute(release_task_id="test-task-id", publish_id=123)

        # Verify failure
        assert success is False
        assert "distribute global resources to etcd failed" in message
        assert "SyncFail" in message

    def test_distribute_transformer_exception(self, mocker):
        """Test distribute method when transformer raises exception"""
        # Mock GlobalApisixResourceTransformer to raise exception
        mock_transformer = mocker.patch("apigateway.controller.distributor.etcd.GlobalApisixResourceTransformer")
        mock_transformer_instance = mock_transformer.return_value
        mock_transformer_instance.transform.side_effect = Exception("Transformer error")

        # Mock EtcdRegistry
        mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")

        # Mock ReleaseProcedureLogger
        mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")

        mock_data_plane = mocker.Mock()
        mock_data_plane.etcd_configs = {"host": "127.0.0.1", "port": 2379}
        mock_data_plane.etcd_namespace_prefix = "/bk-gateway"
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GlobalResourceDistributor(mock_data_plane)
        success, message = distributor.distribute(release_task_id="test-task-id", publish_id=123)

        # Verify failure
        assert success is False
        assert "distribute global resources to etcd failed" in message
        assert "Transformer error" in message

    def test_distribute_registry_exception(self, mocker):
        """Test distribute method when registry operations raise exception"""
        # Mock GlobalApisixResourceTransformer
        mock_transformer = mocker.patch("apigateway.controller.distributor.etcd.GlobalApisixResourceTransformer")
        mock_transformer_instance = mock_transformer.return_value
        mock_transformer_instance.get_transformed_resources.return_value = []

        # Mock EtcdRegistry to raise exception
        mock_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")
        mock_registry_instance = mock_registry.return_value
        mock_registry_instance.sync_resources_by_key_prefix.side_effect = Exception("Registry error")

        # Mock ReleaseProcedureLogger
        mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")

        mock_data_plane = mocker.Mock()
        mock_data_plane.etcd_configs = {"host": "127.0.0.1", "port": 2379}
        mock_data_plane.etcd_namespace_prefix = "/bk-gateway"
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GlobalResourceDistributor(mock_data_plane)
        success, message = distributor.distribute(release_task_id="test-task-id", publish_id=123)

        # Verify failure
        assert success is False
        assert "distribute global resources to etcd failed" in message
        assert "Registry error" in message

    def test_revoke_not_implemented(self, mocker):
        """Test that revoke method raises NotImplementedError"""
        mock_data_plane = mocker.Mock()
        mock_data_plane.etcd_configs = {"host": "127.0.0.1", "port": 2379}
        mock_data_plane.etcd_namespace_prefix = "/bk-gateway"
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GlobalResourceDistributor(mock_data_plane)

        with pytest.raises(NotImplementedError):
            distributor.revoke(release_task_id="test-task-id", publish_id=123)

    def test_get_registry_should_fail_when_prefix_is_empty(self, mocker):
        mock_data_plane = mocker.Mock()
        mock_data_plane.id = 1
        mock_data_plane.etcd_configs = {"host": "127.0.0.1", "port": 2379}
        mock_data_plane.etcd_namespace_prefix = ""
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GlobalResourceDistributor(mock_data_plane)

        with pytest.raises(ValueError, match="etcd_namespace_prefix is empty"):
            distributor._get_registry()

    def test_distribute_passes_data_plane_apisix_version(self, mocker):
        """distribute should pass the data plane apisix_version into the global transformer"""
        mock_transformer = mocker.patch("apigateway.controller.distributor.etcd.GlobalApisixResourceTransformer")
        mock_transformer.return_value.get_transformed_resources.return_value = []
        mock_registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry")
        mock_registry.return_value.sync_resources_by_key_prefix.return_value = []
        mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")

        mock_data_plane = mocker.Mock()
        mock_data_plane.apisix_version = APISIX_VERSION_3_16
        mock_data_plane.etcd_configs = {"host": "127.0.0.1", "port": 2379}
        mock_data_plane.etcd_namespace_prefix = "/bk-gateway"
        mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
        distributor = GlobalResourceDistributor(mock_data_plane)
        distributor.distribute(release_task_id="test-task-id", publish_id=123)

        assert mock_transformer.call_args.args[0] == APISIX_VERSION_3_16


@pytest.mark.parametrize("operation", ["distribute", "revoke"])
def test_gateway_distributor_reports_failed_resources(mocker, operation):
    release = mocker.Mock()
    data_plane = mocker.Mock()
    mocker.patch("apigateway.controller.distributor.etcd.new_etcd_client")
    transformer = mocker.patch(
        "apigateway.controller.distributor.etcd.GatewayApisixResourceTransformer", autospec=True
    )
    transformer.return_value.get_transformed_resources.return_value = [mocker.sentinel.resource]
    registry = mocker.patch("apigateway.controller.distributor.etcd.EtcdRegistry").return_value
    registry.sync_resources_by_key_prefix.return_value = [mocker.sentinel.resource]
    mocker.patch("apigateway.controller.distributor.etcd.ReleaseProcedureLogger")
    success, message = getattr(GatewayResourceDistributor(release, data_plane), operation)("task", 123)
    assert success is False
    assert "sync resources failed" in message
    registry.sync_resources_by_key_prefix.assert_called_once_with([mocker.sentinel.resource])
