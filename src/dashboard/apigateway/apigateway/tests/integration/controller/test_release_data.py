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
import dataclasses

import pytest
from django_dynamic_fixture import G

from apigateway.controller.release_data import ReleaseData, StageBackendConfig
from apigateway.core.constants import BackendKindEnum
from apigateway.core.models import Backend, BackendConfig


class TestReleaseData:
    """Test ReleaseData class"""

    def test_stage_backend_configs_are_typed_cached_snapshots(
        self,
        mocker,
        fake_gateway,
        fake_stage,
        django_assert_num_queries,
    ):
        standard_config = {
            "type": "node",
            "timeout": 30,
            "loadbalance": "roundrobin",
            "hosts": [{"scheme": "http", "host": "example.com", "weight": 100}],
        }
        standard_backend = G(
            Backend,
            gateway=fake_gateway,
            name="standard-service",
            kind=BackendKindEnum.STANDARD.value,
        )
        ai_backend = G(
            Backend,
            gateway=fake_gateway,
            name="model-service",
            kind=BackendKindEnum.AI.value,
        )
        standard_backend_config = BackendConfig.objects.create(
            gateway=fake_gateway,
            stage=fake_stage,
            backend=standard_backend,
            config=standard_config,
        )
        ai_backend_config = {
            "timeout": 300,
            "instances": [
                {
                    "name": "primary",
                    "provider": "openai",
                    "weight": 1,
                    "auth": {"header": {"Authorization": "Bearer secret"}},
                    "options": {"model": "gpt-4o"},
                }
            ],
        }
        ai_backend_config_model = BackendConfig.objects.create(
            gateway=fake_gateway,
            stage=fake_stage,
            backend=ai_backend,
            config=ai_backend_config,
        )
        release = mocker.Mock(gateway=fake_gateway, stage=fake_stage)
        release_data = ReleaseData(release)

        with django_assert_num_queries(1):
            configs = release_data.stage_backend_configs
            assert release_data.stage_backend_configs is configs

        assert configs[standard_backend.id] == StageBackendConfig(
            backend_id=standard_backend.id,
            backend_name=standard_backend.name,
            backend_kind=BackendKindEnum.STANDARD.value,
            backend_type=standard_backend.type,
            config=standard_backend_config.config,
        )
        assert configs[ai_backend.id] == StageBackendConfig(
            backend_id=ai_backend.id,
            backend_name=ai_backend.name,
            backend_kind=BackendKindEnum.AI.value,
            backend_type=ai_backend.type,
            config=ai_backend_config_model.config,
        )

        with pytest.raises(dataclasses.FrozenInstanceError):
            configs[ai_backend.id].backend_name = "changed"  # ty: ignore[invalid-assignment]
