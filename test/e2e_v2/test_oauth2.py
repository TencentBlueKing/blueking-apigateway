"""Check OAuth2 scope unions, gateway switches and protected resource metadata."""

import json
import os

from .client import GatewayTestCase
from .test_release import resource_document


class OAuth2ScopeTest(GatewayTestCase):
    fixture_kind = "oauth"

    def scope(self, kind, surface="resources"):
        result = self.client.expect(
            "GET",
            f"/inner/oauth2/client-scopes/{surface}/",
            query={
                "oauth_client_type": kind,
                "gateway_name": self.gateway,
                "limit": 100,
            },
        )
        self.assertEqual(result["count"], len(result["results"]))
        return {item["name"]: item for item in result["results"]}

    def document(self, app_only=False):
        document = resource_document(self.gateway, "oauth", include_removed=False)
        document["paths"].pop("/hidden")
        config = document["paths"]["/echo"]["get"]["x-bk-apigateway-resource"][
            "authConfig"
        ]
        config.update(
            appVerifiedRequired=True,
            userVerifiedRequired=not app_only,
            resourcePermissionRequired=True,
        )
        for name, field in (
            ("public", "oauth2PublicClientEnabled"),
            ("personal", "oauth2PersonalClientEnabled"),
        ):
            operation = json.loads(json.dumps(document["paths"]["/echo"]))
            operation["get"]["operationId"] = name
            operation["get"]["x-bk-apigateway-resource"]["authConfig"].update(
                userVerifiedRequired=True, **{field: True}
            )
            document["paths"]["/" + name] = operation
        return document

    def test_scope_modes_multi_stage_union_and_switch(self):
        self.create_gateway(self.gateway)
        self.client.expect(
            "POST", self.sync, body={"is_public": True, "oauth2_app_enabled": True}
        )
        for stage in ("test", "prod"):
            self.sync_stage(self.gateway, stage)
        self.sync_resources(self.document())
        self.create_version("1.0.0")
        self.publish("1.0.0", ["test", "prod"])
        self.client.poll(
            lambda: self.scope("app_delegated"),
            lambda rows: self.gateway in rows,
            "OAuth2 resource projection",
        )
        expected = {
            "public": {"public"},
            "personal": {"personal"},
            "app_delegated": {"echo", "public", "personal"},
            "app_only": set(),
        }
        for mode, names in expected.items():
            rows = self.scope(mode)
            if names:
                self.assertEqual(
                    {r["name"] for r in rows[self.gateway]["resources"]}, names
                )
                self.assertEqual(rows[self.gateway]["resource_count"], len(names))
            else:
                self.assertEqual(rows, {})
        self.sync_resources(self.document(app_only=True))
        self.create_version("1.1.0")
        self.publish("1.1.0", ["test"])
        self.client.poll(
            lambda: self.scope("app_only"),
            lambda rows: self.gateway in rows,
            "second-stage OAuth2 scope",
        )
        self.assertEqual(
            {r["name"] for r in self.scope("app_only")[self.gateway]["resources"]},
            {"echo"},
        )
        self.assertIn(
            "echo",
            {r["name"] for r in self.scope("app_delegated")[self.gateway]["resources"]},
        )
        lookup = f"/inner/gateways/{self.gateway}/released-resources/-/lookup/"
        rows = self.client.expect(
            "GET", lookup, query={"names": "echo,personal,public,missing"}
        )
        by_name = {row["name"]: row for row in rows}
        self.assertEqual(set(by_name), {"echo", "public", "personal"})
        self.assertTrue(by_name["echo"]["oauth2_app_only_enabled"])
        self.assertFalse(by_name["echo"]["oauth2_app_delegated_enabled"])
        self.assertTrue(by_name["public"]["oauth2_public_client_enabled"])
        self.assertTrue(by_name["personal"]["oauth2_personal_client_enabled"])
        self.client.expect(
            "POST",
            self.sync + "stages/prod/mcp-servers/",
            body={
                "mcp_servers": [
                    {
                        "name": "scope",
                        "description": "OAuth2 scope regression fixture",
                        "resource_names": ["echo"],
                        "tool_names": ["echo"],
                        "status": 1,
                        "is_public": True,
                        "protocol_type": "streamable_http",
                        "oauth2_public_client_enabled": True,
                        "oauth2_personal_client_enabled": True,
                    }
                ]
            },
        )
        server_name = self.gateway + "-prod-scope"
        self.client.poll(
            lambda: self.scope("app_delegated", "mcp-servers"),
            lambda rows: self.gateway in rows,
            "MCP scope projection",
        )
        for mode in ("public", "personal", "app_delegated"):
            servers = self.scope(mode, "mcp-servers")[self.gateway]
            self.assertEqual(
                [item["name"] for item in servers["mcp_servers"]], [server_name]
            )
            self.assertEqual(servers["mcp_server_count"], 1)
        invalid = self.client.request(
            "GET",
            "/inner/oauth2/client-scopes/mcp-servers/",
            query={"oauth_client_type": "app_only"},
        )
        self.assertEqual(invalid.status, 400, self.client.describe_response(invalid))
        self.assertEqual(invalid.body["error"]["code"], "INVALID_ARGUMENT")
        self.client.expect(
            "POST", self.sync, body={"is_public": True, "oauth2_app_enabled": False}
        )
        self.assertEqual(self.scope("app_delegated"), {})
        self.assertEqual(self.scope("app_only"), {})
        self.assertEqual(
            [
                item["name"]
                for item in self.scope("personal")[self.gateway]["resources"]
            ],
            ["personal"],
        )
        self.assertEqual(
            [
                item["name"]
                for item in self.scope("app_delegated", "mcp-servers")[self.gateway][
                    "mcp_servers"
                ]
            ],
            [server_name],
        )
        switched = self.client.expect("GET", lookup, query={"names": "echo,personal"})
        self.assertTrue(
            all(
                not row["oauth2_app_delegated_enabled"]
                and not row["oauth2_app_only_enabled"]
                for row in switched
            )
        )
        self.assertTrue(
            next(row for row in switched if row["name"] == "personal")[
                "oauth2_personal_client_enabled"
            ]
        )
        # Public scope metadata returns raw JSON, without the normal data envelope.
        resource = self.client.base_url + "/api/v2/open/gateways/"
        metadata = self.client.request(
            "GET",
            "/open/.well-known/oauth-protected-resource",
            query={"resource": resource},
            auth=False,
        )
        self.assertEqual(metadata.status, 200, self.client.describe_response(metadata))
        self.assertEqual(metadata.body["resource"], resource)
        self.assertEqual(metadata.body["bearer_methods_supported"], ["header"])
        self.assertEqual(
            metadata.body["authorization_servers"], [os.environ["E2E_AUTH_SERVER_URL"]]
        )
        bad = self.client.request(
            "GET",
            "/open/.well-known/oauth-protected-resource",
            query={"resource": "invalid"},
            auth=False,
        )
        self.assertEqual(bad.status, 400, self.client.describe_response(bad))
