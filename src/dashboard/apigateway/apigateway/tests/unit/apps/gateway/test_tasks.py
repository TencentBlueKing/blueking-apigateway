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
from unittest.mock import patch

from apigateway.apps.gateway.tasks import InactiveGatewayNotifier, notify_inactive_gateway_maintainers


class TestNotifyInactiveGatewayMaintainersTask:
    @patch("apigateway.apps.gateway.tasks.InactiveGatewayNotifier.notify")
    def test_feature_flag_disabled(self, mock_notify, settings):
        settings.ENABLE_GATEWAY_OPERATION_STATUS = False
        settings.ENABLE_MULTI_TENANT_MODE = False
        notify_inactive_gateway_maintainers()
        mock_notify.assert_not_called()

    @patch("apigateway.apps.gateway.tasks.InactiveGatewayNotifier.notify")
    def test_feature_flag_enabled(self, mock_notify, settings):
        settings.ENABLE_GATEWAY_OPERATION_STATUS = True
        settings.ENABLE_MULTI_TENANT_MODE = False
        notify_inactive_gateway_maintainers()
        mock_notify.assert_called_once()

    @patch("apigateway.apps.gateway.tasks.InactiveGatewayNotifier.notify")
    def test_multi_tenant_mode_enabled(self, mock_notify, settings):
        settings.ENABLE_GATEWAY_OPERATION_STATUS = True
        settings.ENABLE_MULTI_TENANT_MODE = True
        notify_inactive_gateway_maintainers()
        mock_notify.assert_not_called()


class TestInactiveGatewayNotifierDedupeByGatewaySet:
    def test_same_gateway_set_merged(self):
        user_to_gateways = {
            "user1": {1, 2},
            "user2": {1, 2},
            "user3": {3},
        }
        result = InactiveGatewayNotifier._dedupe_by_gateway_set(user_to_gateways)
        assert frozenset({1, 2}) in result
        assert sorted(result[frozenset({1, 2})]) == ["user1", "user2"]
        assert result[frozenset({3})] == ["user3"]
