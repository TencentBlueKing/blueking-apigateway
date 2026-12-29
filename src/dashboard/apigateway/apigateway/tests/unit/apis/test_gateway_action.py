from types import SimpleNamespace

import pytest
from django.core.exceptions import ImproperlyConfigured

from apigateway.apis.permissions import GatewayActionPermission


@pytest.mark.parametrize(
    ("method", "expected"),
    [("GET", "operate_gateway"), ("POST", "approve_gateway_permission"), ("DELETE", "manage_gateway")],
)
def test_method_specific_action_precedes_the_view_fallback(method, expected):
    view = SimpleNamespace(
        gateway_action="manage_gateway",
        gateway_action_map={"GET": "operate_gateway", "POST": "approve_gateway_permission"},
    )
    assert GatewayActionPermission().get_required_action(SimpleNamespace(method=method), view) == expected


def test_unknown_method_action_does_not_fall_back_to_valid_view_action():
    view = SimpleNamespace(gateway_action="operate_gateway", gateway_action_map={"POST": "invalid"})
    with pytest.raises(ImproperlyConfigured, match="invalid gateway action"):
        GatewayActionPermission().get_required_action(SimpleNamespace(method="POST"), view)


def test_no_action_declaration_defaults_to_gateway_management():
    assert (
        GatewayActionPermission().get_required_action(SimpleNamespace(method="GET"), SimpleNamespace())
        == "manage_gateway"
    )
