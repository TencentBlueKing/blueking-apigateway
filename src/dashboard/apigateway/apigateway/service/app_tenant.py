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

from typing import TYPE_CHECKING

from django.conf import settings

from apigateway.common.tenant.constants import TenantModeEnum
from apigateway.common.tenant.validators import is_app_tenant_compatible_with_gateway
from apigateway.components.bkauth import get_app_tenant_info

if TYPE_CHECKING:
    from collections.abc import Iterable

    from apigateway.core.models import Gateway


def check_app_can_apply_permission_for_gateways(bk_app_code: str, gateways: Iterable[Gateway]) -> tuple[bool, str]:
    """Check tenant eligibility before creating permission applications.

    Look up the application once when the batch includes non-global gateways.
    The reason preserves the V2 application error message.
    """
    if not settings.ENABLE_MULTI_TENANT_MODE:
        return True, ""

    single_tenant_gateways = [gateway for gateway in gateways if gateway.tenant_mode != TenantModeEnum.GLOBAL.value]
    if not single_tenant_gateways:
        return True, ""

    app_tenant_mode, app_tenant_id = get_app_tenant_info(bk_app_code)
    for gateway in single_tenant_gateways:
        if not is_app_tenant_compatible_with_gateway(
            app_tenant_mode, app_tenant_id, gateway.tenant_mode, gateway.tenant_id
        ):
            return False, (
                f"app_code={bk_app_code} is belongs to tenant {app_tenant_id}, "
                f"should not apply the gateway of tenant {gateway.tenant_id}"
            )

    return True, ""
