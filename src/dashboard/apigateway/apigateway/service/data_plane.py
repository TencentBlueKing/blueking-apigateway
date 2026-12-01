#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
# Copyright (C) Tencent. All rights reserved.
# Licensed under the MIT License (the "License"); you may not use this file except
# in compliance with the License. You may obtain a copy of the License at
#
# https://opensource.org/licenses/MIT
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

from apigateway.apps.data_plane.constants import get_ai_gateway_data_planes_compatibility_error
from apigateway.common.exceptions import DomainValidationError

if TYPE_CHECKING:
    from collections.abc import Iterable

    from apigateway.apps.data_plane.models import DataPlane
    from apigateway.core.models import Gateway


class GatewayDataPlaneCompatibilityError(DomainValidationError):
    """The selected data planes cannot serve this gateway kind."""


def validate_gateway_data_plane_compatibility(gateway: Gateway, data_planes: Iterable[DataPlane]) -> None:
    if not gateway.is_ai_gateway:
        return

    compatibility_error = get_ai_gateway_data_planes_compatibility_error(
        (data_plane.name, data_plane.apisix_version) for data_plane in data_planes
    )
    if compatibility_error:
        raise GatewayDataPlaneCompatibilityError(compatibility_error)
