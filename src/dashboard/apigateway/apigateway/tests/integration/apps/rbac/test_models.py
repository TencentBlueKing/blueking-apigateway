import pytest
from django.db import IntegrityError, transaction
from django_dynamic_fixture import G

from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember

pytestmark = pytest.mark.django_db


class TestGatewayMember:
    def test_gateway_and_username_are_unique(self, fake_gateway):
        GatewayMember.objects.create(
            gateway=fake_gateway,
            username="alice",
            role=GatewayRoleEnum.ADMINISTRATOR.value,
        )

        with pytest.raises(IntegrityError), transaction.atomic():
            GatewayMember.objects.create(
                gateway=fake_gateway,
                username="alice",
                role=GatewayRoleEnum.OPERATOR.value,
            )

    def test_member_is_deleted_with_gateway(self, fake_gateway):
        member = G(
            GatewayMember,
            gateway=fake_gateway,
            username="alice",
            role=GatewayRoleEnum.ADMINISTRATOR.value,
        )

        fake_gateway.delete()

        assert not GatewayMember.objects.filter(id=member.id).exists()
