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

from django.utils.translation import gettext_lazy as _

from apigateway.apps.permission.constants import GrantDimensionEnum, PermissionApplyExpireDaysEnum
from apigateway.biz.resource_version import ResourceVersionHandler
from apigateway.common.error_codes import error_codes
from apigateway.service.app_tenant import check_app_can_apply_permission_for_gateways

from .manager import PermissionDimensionManager

if TYPE_CHECKING:
    from apigateway.apps.permission.models import AppPermissionApply
    from apigateway.core.models import Gateway


def check_app_can_apply_gateway_permission(bk_app_code: str, gateway: Gateway) -> tuple[bool, str]:
    return check_app_can_apply_permission_for_gateways(bk_app_code, (gateway,))


def apply_web_document_resource_permission(
    bk_app_code: str,
    gateway: Gateway,
    resource_name: str,
    reason: str,
    username: str,
) -> AppPermissionApply:
    """Apply for a published public resource selected from Web documentation.

    The caller first checks the user's application selection and tenant
    eligibility. The manager retains conflict checks and notification handling.
    """
    resource = _get_applicable_resource(gateway.id, resource_name)
    manager = PermissionDimensionManager.get_manager(GrantDimensionEnum.RESOURCE.value)
    return manager.apply_permission(
        bk_app_code=bk_app_code,
        gateway=gateway,
        resource_ids=[resource["id"]],
        grant_dimension=GrantDimensionEnum.RESOURCE.value,
        reason=reason,
        expire_days=PermissionApplyExpireDaysEnum.FOREVER.value,
        username=username,
    )


def _get_applicable_resource(gateway_id: int, resource_name: str) -> dict:
    resources = ResourceVersionHandler.get_released_public_resources(gateway_id)
    for resource in resources:
        if resource["name"] != resource_name:
            continue

        if (
            resource["app_verified_required"]
            and resource["resource_perm_required"]
            and resource["allow_apply_permission"]
        ):
            return resource
        break

    raise error_codes.NOT_FOUND.format(
        _("请检查资源是否已发布、公开、启用应用权限校验并允许申请权限。"),
        replace=True,
    )
