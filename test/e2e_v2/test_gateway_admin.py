"""Verify member deletion and the running gateway lifecycle on owned fixtures."""

import os

from .client import ApiClient, GatewayTestCase
from .test_release import resource_document


class GatewayAdministrationTest(GatewayTestCase):
    fixture_kind = "admin"

    def delete_gateway(self, name):
        if name in self._created_gateways:
            super().delete_gateway(name)

    def web_client(self):
        return ApiClient(
            os.environ["E2E_DASHBOARD_BASE_URL"],
            self.client.app_code,
            self.client.app_secret,
            host=os.environ.get("E2E_DASHBOARD_HOST", ""),
        )

    def delete_web_gateway(self, gateway_id):
        web = self.web_client()
        headers = {"Cookie": os.environ["E2E_DASHBOARD_COOKIE"]}
        path = f"/backend/gateways/{gateway_id}/"
        web.expect(
            "PUT", path + "status/", status=204, body={"status": 0}, headers=headers
        )
        web.expect("DELETE", path, status=204, headers=headers)

    def test_members_disable_enable_and_delete(self):
        created = self.create_gateway(self.gateway)
        administrator = os.environ.get("E2E_MAINTAINER", "admin")
        second = os.environ.get("E2E_SECOND_MAINTAINER")
        if not second or second == administrator:
            raise RuntimeError("E2E_SECOND_MAINTAINER must name a distinct test user")
        self.client.expect(
            "POST", self.sync, body={"maintainers": [administrator, second]}
        )
        removed = self.client.expect(
            "DELETE",
            f"/inner/gateways/{self.gateway}/maintainers/",
            query={"maintainers": second},
        )
        self.assertEqual(removed["deleted"], [second])
        detail = self.client.expect("GET", f"/inner/gateways/{self.gateway}/")
        self.assertEqual(detail["maintainers"], [administrator])
        web = self.web_client()
        headers = {"Cookie": os.environ["E2E_DASHBOARD_COOKIE"]}
        web_gateway = f"/backend/gateways/{created['id']}/"
        audit = web.expect(
            "GET",
            web_gateway + "audits/logs/",
            headers=headers,
            query={"op_type": "delete"},
        )
        self.assertTrue(
            any(
                second
                in {row["username"] for row in event["data_before"]["maintainers"]}
                and {row["username"] for row in event["data_after"]["maintainers"]}
                == {administrator}
                for event in audit["results"]
            ),
            "Member removal must record the previous and resulting administrators",
        )
        self.assertEqual(
            self.client.expect(
                "DELETE",
                f"/inner/gateways/{self.gateway}/maintainers/",
                query={"maintainers": second},
            )["deleted"],
            [],
        )
        self.sync_stage(self.gateway, "prod")
        self.sync_resources(resource_document(self.gateway, "admin"))
        self.create_version("1.0.0")
        self.publish("1.0.0", ["prod"])
        route = f"/api/{self.gateway}/prod/echo"
        self.client.poll(
            lambda: self.client.request("GET", route, auth=False),
            lambda r: r.status == 200,
            "gateway enabled route",
        )
        self.client.expect(
            "POST",
            self.sync + "stages/prod/mcp-servers/",
            body={
                "mcp_servers": [
                    {
                        "name": "lifecycle",
                        "description": "Gateway lifecycle regression fixture",
                        "resource_names": ["echo"],
                        "tool_names": ["echo"],
                        "status": 1,
                        "is_public": True,
                        "protocol_type": "streamable_http",
                    }
                ]
            },
        )
        mcp = self.client.poll(
            lambda: self.client.expect(
                "GET",
                "/inner/mcp-servers/-/lookup/",
                query={"names": self.gateway + "-prod-lifecycle"},
            ),
            bool,
            "MCP Server linked to the active gateway",
        )[0]
        web_mcp = web_gateway + f"mcp-servers/{mcp['id']}/"
        self.assertEqual(web.expect("GET", web_mcp, headers=headers)["status"], 1)
        active_delete = self.client.request(
            "DELETE", f"/inner/gateways/{self.gateway}/"
        )
        self.assertEqual(
            active_delete.status, 400, self.client.describe_response(active_delete)
        )
        self.assertEqual(active_delete.body["error"]["code"], "FAILED_PRECONDITION")
        self.client.expect(
            "PUT",
            f"/inner/gateways/{self.gateway}/status/",
            status=204,
            body={"status": 0},
        )
        self.assertEqual(web.expect("GET", web_gateway, headers=headers)["status"], 0)
        self.assertEqual(web.expect("GET", web_mcp, headers=headers)["status"], 0)
        self.client.poll(
            lambda: self.client.request("GET", route, auth=False),
            lambda r: r.status == 404,
            "disabled gateway route removal",
        )
        self.client.expect(
            "PUT",
            f"/inner/gateways/{self.gateway}/status/",
            status=204,
            body={"status": 1},
        )
        self.client.poll(
            lambda: self.client.request("GET", route, auth=False),
            lambda r: r.status == 200,
            "re-enabled gateway route",
        )
        self.delete_gateway(self.gateway)
        gone = self.client.request("GET", f"/inner/gateways/{self.gateway}/")
        self.assertEqual(gone.status, 404, self.client.describe_response(gone))
        lookup = self.client.expect(
            "GET", "/inner/gateways/-/lookup/", query={"gateway_names": self.gateway}
        )
        self.assertEqual(lookup, [])
        self.assertIsInstance(created["id"], int)

    def test_protected_prefix_rejects_owned_non_bp_gateway(self):
        name = "e2e-protected-" + self.gateway.rsplit("-", 1)[-1]
        created = self.client.expect(
            "POST",
            f"/sync/gateways/{name}/",
            body={
                "description": "Owned prefix rejection fixture",
                "maintainers": [os.environ.get("E2E_MAINTAINER", "admin")],
            },
        )
        self.addCleanup(self.delete_web_gateway, created["id"])
        for method, suffix, kwargs in (
            ("PUT", "status/", {"body": {"status": 0}}),
            ("DELETE", "", {}),
        ):
            response = self.client.request(
                method, f"/inner/gateways/{name}/{suffix}", **kwargs
            )
            self.assertEqual(
                response.status, 400, self.client.describe_response(response)
            )
            self.assertEqual(response.body["error"]["code"], "INVALID_ARGUMENT")
        self.assertEqual(
            self.client.expect("GET", f"/inner/gateways/{name}/")["id"], created["id"]
        )
