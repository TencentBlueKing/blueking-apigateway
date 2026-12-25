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

from apigateway.core.models import Gateway
from apigateway.service.app_tenant import check_app_can_apply_permission_for_gateways


@pytest.mark.no_meta_schema
def test_tenant_lookup_failure_prevents_eligibility(mocker, settings):
    settings.ENABLE_MULTI_TENANT_MODE = True
    mocker.patch(
        "apigateway.service.app_tenant.get_app_tenant_info",
        side_effect=RuntimeError("app lookup failed"),
    )

    with pytest.raises(RuntimeError, match="app lookup failed"):
        check_app_can_apply_permission_for_gateways("test-app", (Gateway(tenant_mode="single", tenant_id="a"),))
