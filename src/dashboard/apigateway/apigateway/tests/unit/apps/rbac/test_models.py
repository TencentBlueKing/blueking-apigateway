from django.db.models import BigAutoField, CharField, DateTimeField

from apigateway.apps.rbac.constants import GatewayRoleEnum
from apigateway.apps.rbac.models import GatewayMember


class TestGatewayMember:
    def test_model_contract(self):
        id_field = GatewayMember._meta.get_field("id")
        username_field = GatewayMember._meta.get_field("username")
        expires_field = GatewayMember._meta.get_field("expires")
        role_field = GatewayMember._meta.get_field("role")

        assert isinstance(id_field, BigAutoField)
        assert getattr(username_field, "db_index", None) is True
        assert isinstance(role_field, CharField)
        assert isinstance(expires_field, DateTimeField)
        assert expires_field.null is True
        assert expires_field.blank is True
        choices = role_field.choices
        assert isinstance(choices, list)
        assert [value for value, _ in choices] == GatewayRoleEnum.get_values()
        assert ("gateway", "username") in GatewayMember._meta.unique_together
