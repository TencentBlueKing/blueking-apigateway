"""Exercise API permission writes through both queries and real gateway calls."""

import json
import os
from datetime import datetime, timezone
from urllib.parse import urlsplit

from .client import ApiClient, GatewayTestCase
from .test_release import resource_document


def parse_permission_expiry(value):
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S %z")


class PermissionFixture(GatewayTestCase):
    """Shared fixture for permission and application-record lifecycles."""

    fixture_kind = "perm"

    def setUp(self):
        super().setUp()
        self.app = ApiClient(
            self.client.base_url,
            os.environ["E2E_TEST_APP_CODE"],
            os.environ["E2E_TEST_APP_SECRET"],
            host=self.client.host,
        )
        self.assertNotEqual(self.app.app_code, self.client.app_code)
        self.gateway_id = self.create_gateway(self.gateway)["id"]
        self.sync_stage(self.gateway, "prod")
        document = resource_document(self.gateway, "permission")
        first = document["paths"]["/echo"]["get"]
        first["x-bk-apigateway-resource"].update(
            allowApplyPermission=True,
            authConfig={
                "appVerifiedRequired": True,
                "userVerifiedRequired": False,
                "resourcePermissionRequired": True,
            },
        )
        document["paths"]["/second"] = json.loads(
            json.dumps(document["paths"]["/echo"])
        )
        document["paths"]["/second"]["get"]["operationId"] = "second"
        document["paths"]["/second"]["get"]["x-bk-apigateway-resource"]["backend"][
            "path"
        ] = "/anything/permission/second"
        del document["paths"]["/hidden"]
        del document["paths"]["/removed"]
        document["paths"]["/ready"] = resource_document(self.gateway, "permission")[
            "paths"
        ]["/echo"]
        document["paths"]["/ready"]["get"]["operationId"] = "ready"
        result = self.sync_resources(document)
        resources = self.client.expect(
            "GET", self.public + "resources/", query={"fields": "id,name"}
        )
        self.resource_ids = {item["name"]: item["id"] for item in resources}
        self.assertCountEqual(self.resource_ids, ["echo", "second", "ready"])
        self.assertCountEqual(
            self.resource_ids.values(), [item["id"] for item in result["added"]]
        )
        self.create_version("1.0.0")
        self.publish("1.0.0", ["prod"])
        self.client.poll(
            lambda: self.client.request(
                "GET", f"/api/{self.gateway}/prod/ready", auth=False
            ),
            lambda response: response.status == 200,
            "permission fixture route readiness",
        )
        self.inner_permissions = f"/inner/gateways/{self.gateway}/permissions/"

    def assert_error(self, response, status, code):
        self.assertEqual(
            response.status, status, self.client.describe_response(response)
        )
        self.assertIsInstance(response.body, dict)
        actual = response.body.get("error", {}).get("code") or response.body.get(
            "code_name"
        )
        self.assertEqual(actual, code)

    def grant(self, app_code, dimension, names=None, expire_days=1):
        body = {
            "target_app_code": app_code,
            "grant_dimension": dimension,
            "expire_days": expire_days,
        }
        if names is not None:
            body["resource_names"] = names
        self.client.expect(
            "POST", self.sync + "permissions/grant/", status=201, body=body
        )

    def revoke(self, app_code, dimension, names=None):
        body = {"target_app_codes": [app_code], "grant_dimension": dimension}
        if names is not None:
            body["resource_names"] = names
        response = self.client.request(
            "DELETE", self.sync + "permissions/revoke/", body=body
        )
        self.assertEqual(response.status, 200)
        self.assertIsInstance(response.body, dict)
        self.assertNotIn("error", response.body)

    def permission_rows(self, dimension, *, app_code=None):
        return self.client.expect(
            "GET",
            self.sync + "permissions/",
            query={
                "grant_dimension": dimension,
                "bk_app_code": app_code or self.app.app_code,
                "limit": 100,
            },
        )["results"]

    def wait_access(self, app, resource, allowed):
        response = app.poll(
            lambda: app.request("GET", f"/api/{self.gateway}/prod/{resource}"),
            lambda response: response.status == (200 if allowed else 403),
            f"{resource} permission to become {'granted' if allowed else 'revoked'}",
        )
        if allowed:
            self.assertEqual(response.body["method"], "GET")
            self.assertEqual(
                urlsplit(response.body["url"]).path, f"/anything/permission/{resource}"
            )
        else:
            self.assert_error(response, 403, "APP_NO_PERMISSION")

    def web(self):
        return ApiClient(
            os.environ["E2E_DASHBOARD_BASE_URL"],
            self.client.app_code,
            self.client.app_secret,
            host=os.environ.get("E2E_DASHBOARD_HOST", ""),
        )

    def approve_api_record(self, *, dimension):
        web = self.web()
        headers = {"Cookie": os.environ["E2E_DASHBOARD_COOKIE"]}
        path = f"/backend/gateways/{self.gateway_id}/permissions/app-permission-apply/"
        pending = web.expect(
            "GET",
            path,
            headers=headers,
            query={"bk_app_code": self.app.app_code, "grant_dimension": dimension},
        )
        self.assertEqual(pending["count"], 1)
        apply = pending["results"][0]
        self.assertEqual(apply["status"], "pending")
        self.assertEqual(apply["bk_app_code"], self.app.app_code)
        web.expect(
            "POST",
            path + "approval/",
            status=201,
            headers=headers,
            body={
                "ids": [apply["id"]],
                "status": "approved",
                "comment": "API v2 E2E approval",
            },
        )


class PermissionLifecycleTest(PermissionFixture):
    def test_apply_approve_renew_grant_and_revoke(self):
        self.wait_access(self.app, "echo", False)
        self.wait_access(self.app, "second", False)
        blocked = self.app.request(
            "POST",
            self.sync + "permissions/grant/",
            body={
                "target_app_code": self.app.app_code,
                "grant_dimension": "gateway",
                "expire_days": 1,
            },
        )
        self.assert_error(blocked, 403, "NO_PERMISSION")
        allowed = self.client.expect(
            "GET",
            self.inner_permissions + "app-permissions/allow-apply-by-gateway/",
            query={"target_app_code": self.app.app_code},
        )
        self.assertTrue(allowed["allow_apply_by_gateway"])
        resources = self.client.expect(
            "GET",
            self.inner_permissions + "resources/",
            query={"target_app_code": self.app.app_code},
        )
        by_name = {item["name"]: item for item in resources}
        self.assertEqual(by_name["echo"]["id"], self.resource_ids["echo"])
        self.assertEqual(by_name["echo"]["permission_level"], "normal")
        self.assertEqual(by_name["ready"]["permission_level"], "unlimited")
        apply_body = {
            "target_app_code": self.app.app_code,
            "grant_dimension": "resource",
            "resource_names": ["echo"],
            "expire_days": 180,
            "applicant": os.environ.get("E2E_MAINTAINER", "admin"),
            "reason": self.gateway,
        }
        wrong = dict(apply_body, target_app_code=self.client.app_code)
        self.assert_error(
            self.app.request("POST", self.public + "permissions/apply/", body=wrong),
            400,
            "INVALID_ARGUMENT",
        )
        application = self.app.expect(
            "POST", self.public + "permissions/apply/", body=apply_body
        )
        record_id = application["record_id"]
        self.assertIsInstance(record_id, int)
        self.assert_error(
            self.app.request(
                "POST", self.public + "permissions/apply/", body=apply_body
            ),
            400,
            "INVALID_ARGUMENT",
        )
        self.approve_api_record(dimension="resource")
        record = self.client.expect(
            "GET",
            f"/inner/gateways/permissions/apply-records/{record_id}/",
            query={"target_app_code": self.app.app_code},
        )
        self.assertEqual(
            (record["id"], record["apply_status"]), (record_id, "approved")
        )
        self.wait_access(self.app, "echo", True)
        self.wait_access(self.app, "second", False)

        current_query = {
            "gateway_name": self.gateway,
            "grant_dimension": "resource",
            "limit": 100,
        }
        current = self.app.expect("GET", "/open/app/permissions/", query=current_query)
        self.assertEqual(current["count"], 1)
        self.assertEqual(
            [
                (item["bk_app_code"], item["gateway_name"], item["resource_name"])
                for item in current["results"]
            ],
            [(self.app.app_code, self.gateway, "echo")],
        )
        selected = self.client.expect(
            "GET",
            "/open/gateways/-/permissions/",
            query=dict(current_query, target_app_code=self.app.app_code),
        )
        self.assertEqual(selected, current)
        self.assertEqual(
            self.client.expect("GET", "/open/app/permissions/", query=current_query)[
                "count"
            ],
            0,
        )
        before_expiry = parse_permission_expiry(current["results"][0]["expires"])
        self.client.expect(
            "POST",
            "/inner/gateways/permissions/renew/",
            status=204,
            body={
                "target_app_code": self.app.app_code,
                "resource_ids": [self.resource_ids["echo"]],
                "expire_days": 360,
            },
        )
        renewed = self.app.expect("GET", "/open/app/permissions/", query=current_query)[
            "results"
        ][0]
        self.assertGreater(parse_permission_expiry(renewed["expires"]), before_expiry)
        self.assertEqual(renewed["grant_type"], "renew")
        self.client.expect(
            "POST",
            "/inner/gateways/permissions/renew/",
            status=204,
            body={
                "target_app_code": self.app.app_code,
                "resource_ids": [self.resource_ids["echo"]],
                "expire_days": 0,
            },
        )
        permanent = self.app.expect(
            "GET", "/open/app/permissions/", query=current_query
        )
        self.assertEqual(
            parse_permission_expiry(permanent["results"][0]["expires"]),
            datetime(2100, 1, 1, tzinfo=timezone.utc),
        )
        self.assert_error(
            self.app.request(
                "POST", self.public + "permissions/apply/", body=apply_body
            ),
            400,
            "INVALID_ARGUMENT",
        )
        inner = self.client.expect(
            "GET",
            "/inner/gateways/permissions/app-permissions/",
            query={"target_app_code": self.app.app_code},
        )
        self.assertIn(
            self.resource_ids["echo"],
            [item["id"] for item in inner if item["gateway_name"] == self.gateway],
        )

        self.grant(self.app.app_code, "resource", ["second"])
        self.grant(self.client.app_code, "resource", ["echo"])
        self.assertCountEqual(
            [item["resource_name"] for item in self.permission_rows("resource")],
            ["echo", "second"],
        )
        self.wait_access(self.app, "second", True)
        self.wait_access(self.client, "echo", True)
        self.revoke(self.app.app_code, "resource", ["echo"])
        self.assertEqual(
            [item["resource_name"] for item in self.permission_rows("resource")],
            ["second"],
        )
        self.wait_access(self.app, "echo", False)
        self.wait_access(self.app, "second", True)
        self.wait_access(self.client, "echo", True)
        invalid_revoke = self.client.request(
            "DELETE",
            self.sync + "permissions/revoke/",
            body={
                "target_app_codes": [self.app.app_code],
                "grant_dimension": "resource",
            },
        )
        self.assert_error(invalid_revoke, 400, "INVALID_ARGUMENT")
        self.assertEqual(
            [item["resource_name"] for item in self.permission_rows("resource")],
            ["second"],
        )
        self.grant(self.app.app_code, "gateway")
        rows = self.permission_rows("gateway")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["grant_dimension"], "gateway")
        gateway_query = {"gateway_name": self.gateway, "grant_dimension": "gateway"}
        self.assertEqual(
            self.app.expect("GET", "/open/app/permissions/", query=gateway_query)[
                "count"
            ],
            1,
        )
        self.wait_access(self.app, "echo", True)
        self.revoke(self.app.app_code, "gateway")
        self.assertEqual(self.permission_rows("gateway"), [])
        self.assertEqual(
            self.app.expect("GET", "/open/app/permissions/", query=gateway_query)[
                "count"
            ],
            0,
        )
        self.wait_access(self.app, "echo", False)
        self.wait_access(self.client, "echo", True)

        gateway_apply = dict(apply_body, grant_dimension="gateway")
        gateway_apply.pop("resource_names")
        gateway_record = self.app.expect(
            "POST", self.public + "permissions/apply/", body=gateway_apply
        )["record_id"]
        self.approve_api_record(dimension="api")
        approved = self.client.expect(
            "GET",
            f"/inner/gateways/permissions/apply-records/{gateway_record}/",
            query={"target_app_code": self.app.app_code},
        )
        self.assertEqual(approved["apply_status"], "approved")
        self.assertEqual(approved["grant_dimension"], "api")
        self.assertEqual(
            self.app.expect("GET", "/open/app/permissions/", query=gateway_query)[
                "count"
            ],
            1,
        )
        self.wait_access(self.app, "echo", True)
        # Approval consumes the pending application. Its historical record remains readable.
        self.assert_error(
            self.client.request(
                "POST",
                f"/inner/gateways/permissions/apply-records/{gateway_record}/cancel/",
                body={
                    "target_app_code": self.app.app_code,
                    "operated_by": os.environ.get("E2E_MAINTAINER", "admin"),
                },
            ),
            404,
            "NOT_FOUND",
        )
        self.assertEqual(
            self.client.expect(
                "GET",
                f"/inner/gateways/permissions/apply-records/{gateway_record}/",
                query={"target_app_code": self.app.app_code},
            )["apply_status"],
            "approved",
        )
