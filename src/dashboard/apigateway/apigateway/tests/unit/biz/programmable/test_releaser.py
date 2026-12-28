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

from apigateway.apps.programmable_gateway.models import ProgrammableGatewayDeployHistory
from apigateway.biz.programmable import ProgrammableGatewayReleaser
from apigateway.common.tenant.user_credentials import UserCredentials
from apigateway.core.constants import PublishSourceEnum
from apigateway.core.models import Gateway


class TestGetPaaSDeployStatusCache:
    @staticmethod
    def _get_status(
        tenant_id="default", app_code="demo", source=PublishSourceEnum.VERSION_PUBLISH.value, deploy_id="deploy-1"
    ):
        return ProgrammableGatewayReleaser._get_paas_deploy_status(
            Gateway(name=app_code),
            ProgrammableGatewayDeployHistory(source=source, deploy_id=deploy_id),
            UserCredentials(credentials="token", tenant_id=tenant_id),
        )

    @pytest.mark.parametrize("paas_status", ["successful", "failed", "interrupted"])
    def test_finished_status_is_cached(self, mocker, paas_status):
        mock_result = mocker.patch(
            "apigateway.biz.programmable.releaser.ProgrammableGatewayReleaser._get_paas_deploy_result",
            return_value={"status": paas_status},
        )

        assert self._get_status() == paas_status
        assert self._get_status() == paas_status
        mock_result.assert_called_once()

    @pytest.mark.parametrize("paas_result", [{"status": "pending"}, {}])
    def test_unfinished_status_is_not_cached(self, mocker, paas_result):
        mock_result = mocker.patch(
            "apigateway.biz.programmable.releaser.ProgrammableGatewayReleaser._get_paas_deploy_result",
            return_value=paas_result,
        )

        self._get_status()
        self._get_status()

        assert mock_result.call_count == 2

    @pytest.mark.parametrize(
        "other_scope",
        [
            {"tenant_id": "other"},
            {"app_code": "other"},
            {"source": PublishSourceEnum.STAGE_DISABLE.value},
            {"deploy_id": "deploy-2"},
        ],
    )
    def test_cache_is_scoped(self, mocker, other_scope):
        mock_result = mocker.patch(
            "apigateway.biz.programmable.releaser.ProgrammableGatewayReleaser._get_paas_deploy_result",
            return_value={"status": "failed"},
        )

        self._get_status()
        self._get_status(**other_scope)

        assert mock_result.call_count == 2
