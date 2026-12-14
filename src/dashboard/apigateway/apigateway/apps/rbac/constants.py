from blue_krill.data_types.enum import StructuredEnum
from django.utils.translation import gettext_lazy as _

from apigateway.utils.enum import enum_field


class GatewayResourceTypeEnum(StructuredEnum):
    GATEWAY = enum_field("gateway", _("网关"))


class GatewayRoleEnum(StructuredEnum):
    ADMINISTRATOR = enum_field("administrator", _("管理员"))
    OPERATOR = enum_field("operator", _("运营者"))


class GatewayActionEnum(StructuredEnum):
    MANAGE_GATEWAY = enum_field("manage_gateway", _("管理网关"))
    OPERATE_GATEWAY = enum_field("operate_gateway", _("运营网关"))
    APPROVE_GATEWAY_PERMISSION = enum_field("approve_gateway_permission", _("管理网关权限"))


GATEWAY_ROLE_ACTIONS = {
    GatewayRoleEnum.ADMINISTRATOR.value: (
        GatewayActionEnum.MANAGE_GATEWAY.value,
        GatewayActionEnum.OPERATE_GATEWAY.value,
        GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value,
    ),
    GatewayRoleEnum.OPERATOR.value: (
        GatewayActionEnum.OPERATE_GATEWAY.value,
        GatewayActionEnum.APPROVE_GATEWAY_PERMISSION.value,
    ),
}

# GatewayMember 续期与 IAM 授权有效期保持一致。
GATEWAY_MEMBER_EXPIRE_DAYS = 365
