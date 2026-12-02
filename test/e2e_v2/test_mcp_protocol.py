"""Exercise MCP transport methods through application and user gateway routes."""

from .mcp_client import SSEMCP, authorization, initialize_params, rpc_request
from .test_mcp import MCPFixture


class MCPProtocolTest(MCPFixture):
    fixture_kind = "mcpp"
    protocols = ("streamable_http", "sse")

    def test_streamable_http_methods_and_identity(self):
        server = self.servers["streamable_http"]
        for user in (False, True):
            with self.subTest(user=user):
                rpc = self.wait_proxy(server, user=user)
                self.assert_tool(rpc, "v1")
                headers = {
                    **authorization(self.client, user=user),
                    "Accept": "text/event-stream",
                }
                response = self.client.request(
                    "GET",
                    self.protocol_path(server, application=not user),
                    headers=headers,
                )
                self.assertEqual(
                    response.status, 405, self.client.describe_response(response)
                )
                self.assertEqual(response.headers.get("allow"), "POST")
                self.assertTrue(
                    response.headers.get("content-type", "").startswith("text/plain")
                )
        wrong = self.client.request(
            "POST",
            self.protocol_path(server),
            headers={"Accept": "text/event-stream"},
            body=rpc_request("initialize", initialize_params()),
        )
        self.assertEqual(wrong.status, 400, self.client.describe_response(wrong))
        self.assertIsInstance(wrong.body, str)
        self.assertIn("Accept", wrong.body)

    def test_sse_sessions_and_legacy_message_paths(self):
        server = self.servers["sse"]
        # The MCP Proxy must observe the server before opening long-lived streams.
        self.client.poll(
            lambda: self.client.request(
                "POST",
                self.protocol_path(server, protocol="sse"),
                body=rpc_request("ping"),
            ),
            lambda result: (
                result.status == 400
                and isinstance(result.body, str)
                and "sessionid" in result.body
            ),
            "SSE handler availability",
        )
        for user in (False, True):
            with self.subTest(user=user):
                path = self.protocol_path(server, application=not user, protocol="sse")
                session = SSEMCP(self.client, path, user=user)
                self.addCleanup(session.close)
                initialize = session.request("initialize", initialize_params())
                self.assertIn("tools", initialize["capabilities"])
                session.notify_initialized()
                self.assert_tool(session, "v1")
                old_path = session.endpoint.replace("/sse?", "/sse/message?", 1)
                legacy = self.client.request(
                    "POST",
                    old_path,
                    headers=session.headers,
                    body=rpc_request("ping", request_id=99),
                )
                self.assertEqual(
                    legacy.status, 404, self.client.describe_response(legacy)
                )
                self.assertTrue(
                    legacy.headers.get("content-type", "").startswith("text/plain")
                )
                self.assertIn("404", legacy.body)
                self.assertEqual(session.request("ping"), {})
                invalid = self.client.request(
                    "POST",
                    path + "?sessionid=invalid-e2e-session",
                    headers=session.headers,
                    body=rpc_request("ping"),
                )
                self.assertEqual(
                    invalid.status, 404, self.client.describe_response(invalid)
                )
                self.assertIn("session not found", invalid.body)
                session.close()
