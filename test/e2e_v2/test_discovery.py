"""Check public discovery against exact and internal gateway lookups."""

from .client import GatewayTestCase
from .test_release import resource_document


class GatewayDiscoveryTest(GatewayTestCase):
    fixture_kind = "find"

    def test_public_and_internal_gateway_visibility(self):
        visible = self.create_gateway(self.gateway)
        private = self.gateway + "-p"
        unpublished = self.gateway + "-u"
        self.create_gateway(private)
        self.create_gateway(unpublished)
        for name in (self.gateway, private):
            self.sync_stage(name, "prod")
            self.sync_resources(resource_document(name, "discovery"), gateway=name)
            self.create_version("1.0.0", gateway=name)
            self.client.expect(
                "POST",
                f"/sync/gateways/{name}/resource_versions/release/",
                body={"version": "1.0.0", "stage_names": ["prod"]},
            )
        self.client.expect(
            "POST", f"/sync/gateways/{private}/", body={"is_public": False}
        )
        names = f"{self.gateway},{private},{unpublished},missing-e2e-gateway"
        open_lookup = "/open/gateways/-/lookup/"
        self.client.poll(
            lambda: self.client.expect("GET", open_lookup, query={"names": names}),
            lambda rows: [row["name"] for row in rows] == [self.gateway],
            "public gateway discovery",
        )
        self.assertEqual(
            [
                row["name"]
                for row in self.client.expect(
                    "GET", open_lookup, query={"ids": visible["id"]}
                )
            ],
            [self.gateway],
        )
        self.assertEqual(
            self.client.expect(
                "GET", open_lookup, query={"ids": visible["id"], "names": private}
            ),
            [],
        )
        internal = self.client.expect(
            "GET",
            "/inner/gateways/-/lookup/",
            query={"gateway_names": names, "fields": "id,name"},
        )
        self.assertCountEqual(
            [row["name"] for row in internal], [self.gateway, private, unpublished]
        )
        self.assertTrue(all(set(row) == {"id", "name"} for row in internal))
        for surface in ("open", "inner"):
            rows = self.client.expect(
                "GET",
                f"/{surface}/gateways/",
                query={"name": self.gateway, "fuzzy": False},
            )
            self.assertEqual([row["name"] for row in rows], [self.gateway])
            detail = self.client.expect("GET", f"/{surface}/gateways/{self.gateway}/")
            self.assertEqual(
                (detail["id"], detail["name"]), (visible["id"], self.gateway)
            )
        for path, query in (
            (open_lookup, {}),
            (
                "/inner/gateways/-/lookup/",
                {"gateway_names": names, "fields": "invalid_field"},
            ),
        ):
            response = self.client.request("GET", path, query=query)
            self.assertEqual(
                response.status, 400, self.client.describe_response(response)
            )
            self.assertEqual(response.body["error"]["code"], "INVALID_ARGUMENT")
