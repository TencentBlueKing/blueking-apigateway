"""Verify version snapshots, independent stages and rollback through real calls."""

import json
import unittest
from urllib.parse import urlsplit

from .client import GatewayTestCase


def resource_document(
    gateway: str, version: str, *, include_removed: bool = True
) -> dict:
    """Use httpbin's returned URL to distinguish the actual published route."""
    paths = {}
    resources = [("echo", True), ("hidden", False)]
    if include_removed:
        resources.append(("removed", True))
    for name, public in resources:
        paths[f"/{name}"] = {
            "get": {
                "operationId": name,
                "description": f"{name} {version}",
                "parameters": [
                    {
                        "name": f"value_{version}",
                        "in": "query",
                        "required": False,
                        "schema": {"type": "string"},
                    }
                ],
                "responses": {"200": {"description": "httpbin echo"}},
                "x-bk-apigateway-resource": {
                    "descriptionEn": f"{name} {version}",
                    "isPublic": public,
                    "allowApplyPermission": False,
                    "backend": {
                        "name": "default",
                        "method": "get",
                        "path": f"/anything/{version}/{name}",
                    },
                    "authConfig": {
                        "userVerifiedRequired": False,
                        "appVerifiedRequired": False,
                        "resourcePermissionRequired": False,
                    },
                },
            }
        }
    return {
        "openapi": "3.0.0",
        "info": {"title": gateway, "version": "1.0.0"},
        "paths": paths,
    }


class ReleaseLifecycleTest(GatewayTestCase):
    def wait_route(self, stage, version, resource="echo"):
        path = f"/api/{self.gateway}/{stage}/{resource}"

        def matches(response):
            return (
                response.status == 200
                and isinstance(response.body, dict)
                and urlsplit(response.body.get("url", "")).path
                == f"/anything/{version}/{resource}"
            )

        response = self.client.poll(
            lambda: self.client.request("GET", path, auth=False),
            matches,
            f"{self.gateway}/{stage}/{resource} to execute {version}",
        )
        self.assertEqual(response.body["method"], "GET")

    def assert_released(self, stage, version, names):
        path = self.public + f"released/stages/{stage}/resources/"
        self.client.poll(
            lambda: self.client.request("GET", path),
            lambda response: (
                response.status == 200
                and isinstance(response.body, dict)
                and {
                    item["name"]
                    for item in response.body.get("data", {}).get("results", [])
                }
                == set(names)
            ),
            f"released resources for {stage}",
        )
        page = self.client.expect("GET", path, query={"limit": 1, "offset": 0})
        self.assertEqual(page["count"], len(names))
        self.assertEqual(len(page["results"]), 1)
        following = self.client.expect("GET", path, query={"limit": 1, "offset": 1})
        self.assertEqual(following["count"], len(names))
        self.assertEqual(len(following["results"]), max(0, len(names) - 1))
        if following["results"]:
            self.assertNotEqual(page["results"][0]["id"], following["results"][0]["id"])
        detail_response = self.client.poll(
            lambda: self.client.request("GET", path + "echo/"),
            lambda response: response.status == 200,
            f"released resource projection for {stage}",
        )
        detail = detail_response.body["data"]
        self.assertEqual(
            (detail["name"], detail["method"], detail["path"]), ("echo", "GET", "/echo")
        )
        self.assertEqual(
            [item["name"] for item in detail["schema"]["parameters"]],
            [f"value_{version}"],
        )
        old_detail = self.client.expect(
            "GET",
            self.public + "resources/echo/",
            query={"stage_name": stage},
            headers={"Accept-Language": "en"},
        )
        self.assertEqual(old_detail["schema"], detail["schema"])
        self.assertEqual(old_detail["description"], f"echo {version}")
        return detail

    def test_release_versions_to_independent_stages_and_rollback(self):
        created = self.create_gateway(self.gateway)
        self.assertEqual(self.create_gateway(self.gateway)["id"], created["id"])
        self.client.expect(
            "POST",
            self.sync + "related-apps/",
            status=201,
            body={"related_app_codes": [self.client.app_code]},
        )
        stage_ids = {}
        for stage in ("test", "prod"):
            result = self.sync_stage(self.gateway, stage)
            self.assertEqual(result["name"], stage)
            self.assertIsInstance(result["id"], int)
            self.assertEqual(self.sync_stage(self.gateway, stage)["id"], result["id"])
            stage_ids[stage] = result["id"]
        self.assertNotEqual(stage_ids["test"], stage_ids["prod"])

        v1_doc = resource_document(self.gateway, "v1")
        first = self.sync_resources(v1_doc)
        self.assertEqual(len(first["added"]), 3)
        self.assertEqual(first["updated"], [])
        self.assertEqual(first["deleted"], [])
        replay = self.sync_resources(v1_doc)
        self.assertEqual(replay["added"], [])
        self.assertEqual(replay["deleted"], [])
        self.assertCountEqual(
            [item["id"] for item in replay["updated"]],
            [item["id"] for item in first["added"]],
        )
        editing = self.client.expect(
            "GET", self.public + "resources/", query={"fields": "id,name,method,path"}
        )
        self.assertCountEqual([item["name"] for item in editing], ["echo", "removed"])
        self.assertTrue(
            all(set(item) == {"id", "name", "method", "path"} for item in editing)
        )

        v1 = self.create_version("1.0.0")
        self.publish("1.0.0", ["test", "prod"])
        for stage in ("test", "prod"):
            self.wait_route(stage, "v1")
            self.wait_route(stage, "v1", "removed")
            self.assert_released(stage, "v1", ["echo", "removed"])

        v2_doc = resource_document(self.gateway, "v2", include_removed=False)
        updated = self.sync_resources(v2_doc)
        self.assertEqual(updated["added"], [])
        self.assertEqual(len(updated["updated"]), 2)
        self.assertEqual(len(updated["deleted"]), 1)
        v2 = self.create_version("1.1.0")
        # Draft changes after version creation must not change either saved snapshot.
        draft = resource_document(self.gateway, "draft", include_removed=False)
        draft["paths"]["/draft"] = json.loads(json.dumps(draft["paths"]["/echo"]))
        draft["paths"]["/draft"]["get"]["operationId"] = "draft"
        self.sync_resources(draft)
        self.wait_route("test", "v1")
        self.assert_released("test", "v1", ["echo", "removed"])

        self.publish("1.1.0", ["test"])
        self.wait_route("test", "v2")
        self.wait_route("prod", "v1")
        self.assert_released("test", "v2", ["echo"])
        self.assert_released("prod", "v1", ["echo", "removed"])
        self.client.poll(
            lambda: self.client.request(
                "GET", f"/api/{self.gateway}/test/removed", auth=False
            ),
            lambda response: response.status == 404,
            "V2 removed route to disappear",
        )
        self.wait_route("prod", "v1", "removed")
        for resource in ("hidden", "draft"):
            response = self.client.request(
                "GET", self.public + f"released/stages/test/resources/{resource}/"
            )
            self.assertEqual(
                response.status, 404, self.client.describe_response(response)
            )

        inner = self.client.expect(
            "GET",
            f"/inner/gateways/{self.gateway}/released-resources/",
            query={"limit": 1},
        )
        self.assertEqual(inner["count"], 3)
        self.assertEqual(len(inner["results"]), 1)
        inner_all = self.client.expect(
            "GET",
            f"/inner/gateways/{self.gateway}/released-resources/",
            query={"limit": 100},
        )
        self.assertCountEqual(
            [item["name"] for item in inner_all["results"]],
            ["echo", "hidden", "removed"],
        )
        self.assertEqual(
            next(item for item in inner_all["results"] if item["name"] == "echo")[
                "description"
            ],
            "echo v2",
        )

        lookup = self.sync + "resource_versions/-/lookup/"
        self.assertEqual(
            self.client.expect("GET", lookup, query={"ids": v1["id"]})[0]["version"],
            "1.0.0",
        )
        self.assertEqual(
            self.client.expect("GET", lookup, query={"versions": "1.1.0"})[0]["id"],
            v2["id"],
        )
        self.assertEqual(
            self.client.expect(
                "GET", lookup, query={"ids": v1["id"], "versions": "1.1.0"}
            ),
            [],
        )
        versions = self.client.expect(
            "GET", self.sync + "resource_versions/", query={"limit": 1, "offset": 1}
        )
        self.assertEqual(versions["count"], 2)
        self.assertEqual([item["version"] for item in versions["results"]], ["1.1.0"])
        self.assertEqual(
            self.client.expect("GET", self.sync + "resource_versions/latest/")[
                "version"
            ],
            "1.1.0",
        )

        other = "bp-e2e-other-" + self.gateway.rsplit("-", 1)[-1]
        self.create_gateway(other)
        self.sync_stage(other, "prod")
        self.sync_resources(resource_document(other, "foreign"), gateway=other)
        foreign_version = self.create_version("9.0.0", gateway=other)
        self.assertEqual(
            self.client.expect("GET", lookup, query={"ids": foreign_version["id"]}), []
        )
        invalid = self.client.request(
            "POST",
            self.sync + "resource_versions/release/",
            body={"version": "1.1.0", "stage_names": ["missing"]},
        )
        self.assertEqual(invalid.status, 400, self.client.describe_response(invalid))
        self.assertTrue(
            "stage_names" in str(invalid.body),
            "Missing stage error must identify stage_names",
        )
        foreign = self.client.request(
            "POST",
            self.sync + "resource_versions/release/",
            body={"version": "9.0.0", "stage_names": ["prod"]},
        )
        self.assertEqual(foreign.status, 400, self.client.describe_response(foreign))
        self.assertTrue(
            "version" in str(foreign.body),
            "Foreign version error must identify version",
        )
        self.wait_route("test", "v2")
        self.wait_route("prod", "v1")

        self.publish("1.0.0", ["test"])
        self.wait_route("test", "v1")
        self.wait_route("test", "v1", "removed")
        self.assert_released("test", "v1", ["echo", "removed"])
        self.assert_released("prod", "v1", ["echo", "removed"])


if __name__ == "__main__":
    unittest.main()
