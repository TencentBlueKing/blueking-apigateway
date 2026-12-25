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
from apigateway.controller.distributor.etcd import GatewayResourceDistributor
from apigateway.core.models import Backend, BackendConfig, Proxy, ResourceVersion

APISIX_VERSION_3_13 = DataPlaneApisixVersionEnum.V3_13.value
APISIX_VERSION_3_16 = DataPlaneApisixVersionEnum.V3_16.value


class TestGatewayResourceDistributor:
    """Test GatewayResourceDistributor class"""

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
