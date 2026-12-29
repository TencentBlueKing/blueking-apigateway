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


from apigateway.apis.web.backend import serializers


def test_ai_backend_config_rejects_non_mapping_instance():
    slz = serializers.AIBackendConfigSLZ(data={"stage_id": 1, "instances": [[{}]]})

    assert not slz.is_valid()
    assert "instances" in slz.errors


def test_ai_backend_connectivity_rejects_zero_backend_id():
    slz = serializers.AIBackendConnectivityInputSLZ(
        data={
            "backend_id": 0,
            "config": {
                "stage_id": 1,
                "instance": {"name": "primary", "provider": "openai", "api_key": "secret", "model_options": {}},
            },
        },
        context={"gateway": None},
    )

    assert not slz.is_valid()
    assert set(slz.errors) == {"backend_id"}


def test_backend_config_rejects_forbidden_host():
    slz = serializers.BackendConfigSLZ(
        data={
            "stage_id": 1,
            "timeout": 30,
            "loadbalance": "roundrobin",
            "hosts": [{"scheme": "http", "host": "localhost:8080"}],
        }
    )
    assert not slz.is_valid()
    assert "不能使用该地址或端口" in str(slz.errors["hosts"])
