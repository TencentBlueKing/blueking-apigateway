from django.http import Http404
from django.utils.translation import gettext_lazy
from rest_framework import permissions

from apigateway.common.tenant.query import gateway_filter_by_app_tenant_id
from apigateway.common.tenant.request import get_user_tenant_id
from apigateway.core.constants import GatewayStatusEnum
from apigateway.core.models import Gateway


class GatewayDisplayablePermission(permissions.BasePermission):
    """Allow public active gateways within the user's tenant and global gateways."""

    message = gettext_lazy("网关不存在")

    def has_permission(self, request, view):
        gateway_name = view.kwargs.get("gateway_name")
        if not gateway_name:
            raise Http404

        gateway = gateway_filter_by_app_tenant_id(
            Gateway.objects.filter(
                name=gateway_name,
                status=GatewayStatusEnum.ACTIVE.value,
                is_public=True,
            ),
            get_user_tenant_id(request),
        ).first()
        if not gateway:
            raise Http404

        request.gateway = gateway
        return True
