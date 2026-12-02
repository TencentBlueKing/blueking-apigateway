"""Follow MCP configuration, discovery, approval and versioned tool execution."""

import json
import os
from urllib.parse import urlsplit

from .client import ApiClient, GatewayTestCase
from .mcp_client import (
    StreamableMCP,
    authorization,
    initialize_params,
    rpc_message,
    rpc_request,
)
from .test_release import resource_document


class MCPFixture(GatewayTestCase):
    fixture_kind = "mcp"
    protocols = ("streamable_http",)

    def setUp(self):
        super().setUp()
        self.app = ApiClient(
            self.client.base_url,
            os.environ["E2E_TEST_APP_CODE"],
            os.environ["E2E_TEST_APP_SECRET"],
            host=self.client.host,
        )
        self.gateway_id = self.create_gateway(self.gateway)["id"]
        self.sync_stage(self.gateway, "prod")
        self.sync_resources(self.document("v1"))
        self.create_version("1.0.0")
        self.publish("1.0.0", ["prod"])
        self.client.poll(
            lambda: self.client.request(
                "GET", f"/api/{self.gateway}/prod/ready", auth=False
            ),
            lambda response: response.status == 200,
            "MCP resource publication",
        )
        self.servers = {}
        for protocol in self.protocols:
            short_name = "sse" if protocol == "sse" else "http"
            self.servers[protocol] = self.sync_server(short_name, protocol)

    def document(self, version):
        document = resource_document(self.gateway, version, include_removed=False)
        document["paths"].pop("/hidden")
        document["paths"]["/ready"] = json.loads(json.dumps(document["paths"]["/echo"]))
        document["paths"]["/ready"]["get"]["operationId"] = "ready"
        # The tool uses its virtual application authorization to reach the API.
        document["paths"]["/echo"]["get"]["x-bk-apigateway-resource"]["authConfig"] = {
            "appVerifiedRequired": True,
            "userVerifiedRequired": False,
            "resourcePermissionRequired": True,
        }
        return document

    def sync_server(self, short_name, protocol, **changes):
        definition = {
            "name": short_name,
            "description": f"MCP E2E {self.gateway}",
            "title": f"E2E {short_name}",
            "resource_names": ["echo"],
            "tool_names": ["echo_alias"],
            "is_public": True,
            "status": 1,
            "protocol_type": protocol,
            "target_app_codes": [self.client.app_code],
            "raw_response_enabled": True,
            **changes,
        }
        synced = self.client.expect(
            "POST",
            self.sync + "stages/prod/mcp-servers/",
            body={"mcp_servers": [definition]},
        )
        self.assertEqual(len(synced), 1)
        name = f"{self.gateway}-prod-{short_name}"
        self.assertEqual(synced[0]["name"], name)
        if definition["status"] == 0:
            self.assertGreater(synced[0]["id"], 0)
            self.assertEqual(
                self.client.expect(
                    "GET", "/inner/mcp-servers/-/lookup/", query={"names": name}
                ),
                [],
            )
            return synced[0]
        response = self.client.poll(
            lambda: self.client.request(
                "GET", "/inner/mcp-servers/-/lookup/", query={"names": name}
            ),
            lambda result: (
                result.status == 200 and len(result.body.get("data", [])) == 1
            ),
            "synced MCP Server lookup",
        )
        server = response.body["data"][0]
        self.assertEqual(server["name"], name)
        self.assertIsInstance(server["id"], int)
        if synced[0]["id"]:
            self.assertEqual(synced[0]["id"], server["id"])
        return server

    def protocol_path(self, server, *, application=True, protocol="mcp"):
        suffix = "/application" if application else ""
        return f"/mcp-servers/{server['name']}{suffix}/{protocol}"

    def wait_proxy(self, server, *, client=None, user=False):
        caller = client or self.client
        path = self.protocol_path(server, application=not user)
        headers = {
            **authorization(caller, user=user),
            "Accept": "application/json, text/event-stream",
        }
        self.client.poll(
            lambda: caller.request(
                "POST",
                path,
                headers=headers,
                body=rpc_request("initialize", initialize_params()),
            ),
            lambda response: response.status == 200,
            "MCP Proxy configuration and permission refresh",
        )
        rpc = StreamableMCP(caller, path, user=user)
        initialized = rpc.request("initialize", initialize_params())
        self.assertIn("tools", initialized["capabilities"])
        return rpc

    def assert_tool(self, rpc, version):
        tools = rpc.request("tools/list")["tools"]
        self.assertEqual([tool["name"] for tool in tools], ["echo_alias"])
        query = tools[0]["inputSchema"]["properties"]["query_param"]
        self.assertIn(f"value_{version}", query["properties"])
        output = rpc.request(
            "tools/call",
            {
                "name": "echo_alias",
                "arguments": {"query_param": {f"value_{version}": [self.gateway]}},
            },
        )
        self.assertFalse(output.get("isError", False))
        self.assertEqual(len(output["content"]), 1)
        echo = json.loads(output["content"][0]["text"])
        self.assertEqual(echo["method"], "GET")
        self.assertEqual(urlsplit(echo["url"]).path, f"/anything/{version}/echo")
        self.assertEqual(echo["args"][f"value_{version}"], self.gateway)


class MCPLifecycleTest(MCPFixture):
    def test_sync_discover_apply_approve_and_update_tools(self):
        server = self.servers["streamable_http"]
        self.assertEqual(
            self.sync_server("http", "streamable_http")["id"], server["id"]
        )
        rows = self.client.expect(
            "GET",
            "/inner/mcp-servers/-/lookup/",
            query={"ids": server["id"], "fields": "id,name"},
        )
        self.assertEqual(rows, [{"id": server["id"], "name": server["name"]}])
        self.assertEqual(
            self.client.expect(
                "GET",
                "/inner/mcp-servers/-/lookup/",
                query={"names": self.gateway + "-missing"},
            ),
            [],
        )
        inner = self.client.expect(
            "GET",
            "/inner/mcp-servers/",
            query={"keyword": self.gateway, "limit": 1, "order_by": "id"},
        )
        self.assertEqual(inner["count"], 1)
        self.assertEqual(inner["results"][0]["id"], server["id"])
        listed = self.client.expect(
            "GET", "/open/mcp-servers/", query={"keyword": self.gateway, "limit": 1}
        )
        self.assertEqual(listed["count"], 1)
        self.assertEqual(listed["results"][0]["id"], server["id"])
        batch = self.client.expect(
            "POST",
            "/open/mcp-servers/batch-query/",
            body={"names": [server["name"]], "fields": "id,name,title"},
        )
        self.assertEqual(
            batch, [{"id": server["id"], "name": server["name"], "title": "E2E http"}]
        )
        categories = self.client.expect("GET", "/open/mcp-servers/categories/")
        names = [row["name"] for row in categories]
        self.assertEqual(names, sorted(set(names)))
        self.assertTrue(categories, "MCP fixture requires an active server category")
        self.sync_server("http", "streamable_http", category_names=[names[0]])
        categorized = self.client.expect(
            "GET",
            "/open/mcp-servers/",
            query={"keyword": self.gateway, "category": names[0]},
        )
        self.assertEqual([row["id"] for row in categorized["results"]], [server["id"]])
        detail = self.client.expect(
            "GET",
            f"/open/mcp-servers/{server['id']}/",
            headers=authorization(self.client, user=True),
        )
        self.assertEqual(
            (detail["id"], detail["name"], detail["protocol_type"]),
            (server["id"], server["name"], "streamable_http"),
        )
        self.assertEqual(
            [(tool["name"], tool["tool_name"]) for tool in detail["tools"]],
            [("echo", "echo_alias")],
        )
        self.assertEqual(
            detail["tools"][0]["schema"]["parameters"][0]["name"], "value_v1"
        )
        user_rows = self.client.expect(
            "GET",
            "/open/user/mcp-servers/",
            query={"keyword": self.gateway},
            headers=authorization(self.client, user=True),
        )
        self.assertEqual([row["id"] for row in user_rows["results"]], [server["id"]])
        rpc = self.wait_proxy(server)
        self.assert_tool(rpc, "v1")
        denied = self.app.request(
            "POST",
            self.protocol_path(server),
            headers={"Accept": "application/json, text/event-stream"},
            body=rpc_request("initialize", initialize_params()),
        )
        self.assertEqual(denied.status, 403, self.client.describe_response(denied))
        self.assertEqual(denied.body["error"]["code"], "Forbidden")
        apply_body = {
            "bk_app_code": self.app.app_code,
            "mcp_server_ids": [server["id"]],
            "applied_by": os.environ.get("E2E_MAINTAINER", "admin"),
            "reason": self.gateway,
        }
        stopped = self.sync_server("stopped", "streamable_http", status=0)
        stopped_apply = self.client.request(
            "POST",
            "/open/mcp-servers/permissions/apply/",
            body={**apply_body, "mcp_server_ids": [stopped["id"]]},
        )
        self.assertEqual(
            stopped_apply.status, 404, self.client.describe_response(stopped_apply)
        )
        self.assertEqual(stopped_apply.body["error"]["code"], "NOT_FOUND")
        application = self.client.expect(
            "POST", "/open/mcp-servers/permissions/apply/", body=apply_body
        )
        self.assertEqual(len(application), 1)
        self.assertEqual(
            (application[0]["bk_app_code"], application[0]["mcp_server_id"]),
            (self.app.app_code, server["id"]),
        )
        record_id = application[0]["record_id"]
        lookup = "/open/mcp-servers/permissions/apply-records/-/lookup/"
        rows = self.client.expect(
            "GET", lookup, query={"bk_app_code": self.app.app_code, "ids": record_id}
        )
        self.assertEqual(
            [(row["id"], row["status"], row["mcp_server"]["id"]) for row in rows],
            [(record_id, "pending", server["id"])],
        )
        self.assertEqual(
            self.client.expect(
                "GET",
                lookup,
                query={"bk_app_code": self.client.app_code, "ids": record_id},
            ),
            [],
        )
        records = self.client.expect(
            "GET",
            "/open/mcp-servers/permissions/apply-records/",
            query={"bk_app_code": self.app.app_code, "mcp_server_id": server["id"]},
        )
        self.assertEqual([row["id"] for row in records["results"]], [record_id])
        duplicate = self.client.request(
            "POST", "/open/mcp-servers/permissions/apply/", body=apply_body
        )
        self.assertEqual(
            duplicate.status, 409, self.client.describe_response(duplicate)
        )
        self.assertEqual(duplicate.body["error"]["code"], "CONFLICT")
        web = ApiClient(
            os.environ["E2E_DASHBOARD_BASE_URL"],
            self.client.app_code,
            self.client.app_secret,
            host=os.environ.get("E2E_DASHBOARD_HOST", ""),
        )
        web.expect(
            "PUT",
            f"/backend/gateways/{self.gateway_id}/mcp-servers/{server['id']}/permissions/app-permission-apply/{record_id}/status/",
            status=204,
            headers={"Cookie": os.environ["E2E_DASHBOARD_COOKIE"]},
            body={"status": "approved", "comment": "MCP E2E approval"},
        )
        approved = self.client.expect(
            "GET", lookup, query={"bk_app_code": self.app.app_code, "ids": record_id}
        )
        self.assertEqual(approved[0]["status"], "approved")
        permissions = self.client.expect(
            "GET",
            "/open/mcp-servers/permissions/",
            query={"bk_app_code": self.app.app_code, "limit": 100},
        )
        own = [
            row
            for row in permissions["results"]
            if row["mcp_server"]["id"] == server["id"]
        ]
        self.assertEqual(len(own), 1)
        self.assertEqual(own[0]["grant_type"], "apply")
        server_permissions = self.client.expect(
            "GET",
            f"/open/mcp-servers/{server['id']}/permissions/",
            query={"limit": 100},
        )
        self.assertIn(
            self.app.app_code,
            [row["bk_app_code"] for row in server_permissions["results"]],
        )
        for path in (
            "/inner/mcp-server/permissions/",
            "/inner/mcp-server/permissions/app-permissions/",
        ):
            rows = self.client.expect(
                "GET",
                path,
                query={"target_app_code": self.app.app_code, "keyword": self.gateway},
            )
            own = [row for row in rows if row["mcp_server"]["id"] == server["id"]]
            self.assertEqual(len(own), 1)
            self.assertEqual(own[0]["permission"]["status"], "owned")
        self.assert_tool(self.wait_proxy(server, client=self.app), "v1")
        self.sync_resources(self.document("v2"))
        self.create_version("1.1.0")
        self.publish("1.1.0", ["prod"])
        self.client.poll(
            lambda: rpc.request("tools/list"),
            lambda result: (
                "value_v2"
                in result["tools"][0]["inputSchema"]["properties"]["query_param"][
                    "properties"
                ]
            ),
            "MCP tool schema refresh after publication",
        )
        self.assert_tool(rpc, "v2")
        missing = self.client.request(
            "POST",
            self.protocol_path(server),
            headers=rpc.headers,
            body=rpc_request(
                "tools/call", {"name": "missing_tool", "arguments": {}}, 999
            ),
        )
        self.assertEqual(missing.status, 200, self.client.describe_response(missing))
        error = rpc_message(missing.body, 999)["error"]
        self.assertEqual(error["code"], -32602)
        self.assertIn("missing_tool", error["message"])
