from apigateway.service.oauth2_client_scope import (
    get_oauth2_mcp_server_scope_map,
    get_oauth2_resource_scope_map,
)


def test_resource_scope_map_returns_empty_without_gateways():
    assert (
        get_oauth2_resource_scope_map(
            gateway_ids=[],
            oauth_client_type="public",
            resource_name="user",
        )
        == {}
    )


def test_mcp_scope_map_returns_empty_without_gateways():
    assert (
        get_oauth2_mcp_server_scope_map(
            gateway_ids=[],
            oauth_client_type="public",
            mcp_server_name="tools",
        )
        == {}
    )
