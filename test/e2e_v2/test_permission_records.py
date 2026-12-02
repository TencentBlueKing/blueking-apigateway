"""Verify ownership and allowed states of API and MCP application records."""

import os

from .test_permissions import PermissionFixture


class PermissionRecordLifecycleTest(PermissionFixture):
    fixture_kind = "records"

    def operate_params(self, *, app_code=None):
        return {
            "target_app_code": app_code or self.app.app_code,
            "operated_by": os.environ.get("E2E_MAINTAINER", "admin"),
        }

    def check_api_record(self, record_id, state):
        result = self.client.expect(
            "GET",
            f"/inner/gateways/permissions/apply-records/{record_id}/",
            query={"target_app_code": self.app.app_code},
        )
        self.assertEqual(
            (
                result["id"],
                result["bk_app_code"],
                result["gateway_name"],
                result["apply_status"],
            ),
            (record_id, self.app.app_code, self.gateway, state),
        )
        records = self.client.expect(
            "GET",
            "/inner/gateways/permissions/apply-records/",
            query={
                "target_app_code": self.app.app_code,
                "query": self.gateway,
                "limit": 100,
            },
        )
        matched = [item for item in records["results"] if item["id"] == record_id]
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["apply_status"], state)
        return result

    def test_api_application_cancel_and_delete(self):
        application = self.client.expect(
            "POST",
            self.inner_permissions + "app-permissions/apply/",
            status=201,
            body={
                "target_app_code": self.app.app_code,
                "grant_dimension": "resource",
                "resource_ids": [self.resource_ids["echo"]],
                "expire_days": 180,
                "reason": self.gateway,
            },
        )
        control_id = self.client.expect(
            "POST",
            self.inner_permissions + "app-permissions/apply/",
            status=201,
            body={
                "target_app_code": self.app.app_code,
                "grant_dimension": "resource",
                "resource_ids": [self.resource_ids["second"]],
                "expire_days": 180,
                "reason": self.gateway,
            },
        )["record_id"]
        record_id = application["record_id"]
        self.check_api_record(control_id, "pending")
        self.check_api_record(record_id, "pending")
        path = f"/inner/gateways/permissions/apply-records/{record_id}/"
        wrong = self.operate_params(app_code=self.client.app_code)
        self.assert_error(
            self.client.request("POST", path + "cancel/", body=wrong), 404, "NOT_FOUND"
        )
        self.assert_error(
            self.client.request("DELETE", path, query=wrong), 404, "NOT_FOUND"
        )
        self.assert_error(
            self.client.request(
                "GET", path, query={"target_app_code": self.client.app_code}
            ),
            404,
            "NOT_FOUND",
        )
        self.assert_error(
            self.client.request("DELETE", path, query=self.operate_params()),
            400,
            "FAILED_PRECONDITION",
        )
        self.check_api_record(record_id, "pending")
        self.client.expect(
            "POST", path + "cancel/", status=204, body=self.operate_params()
        )
        canceled = self.check_api_record(record_id, "canceled")
        self.assertTrue(canceled["handled_time"])
        self.assertTrue(canceled["handled_by"])
        self.assert_error(
            self.client.request("POST", path + "cancel/", body=self.operate_params()),
            400,
            "FAILED_PRECONDITION",
        )
        self.check_api_record(record_id, "canceled")
        self.client.expect("DELETE", path, status=204, query=self.operate_params())
        self.assert_error(
            self.client.request(
                "GET", path, query={"target_app_code": self.app.app_code}
            ),
            404,
            "NOT_FOUND",
        )
        self.assert_error(
            self.client.request("DELETE", path, query=self.operate_params()),
            404,
            "NOT_FOUND",
        )
        remaining = self.client.expect(
            "GET",
            "/inner/gateways/permissions/apply-records/",
            query={
                "target_app_code": self.app.app_code,
                "query": self.gateway,
                "limit": 100,
            },
        )
        self.assertNotIn(record_id, [item["id"] for item in remaining["results"]])
        self.assertEqual(self.permission_rows("resource"), [])
        self.check_api_record(control_id, "pending")

    def check_mcp_record(self, record_id, server_id, state):
        result = self.client.expect(
            "GET",
            f"/inner/mcp-server/permissions/apply-records/{record_id}/",
            query={"target_app_code": self.app.app_code},
        )
        self.assertEqual(result["mcp_server"]["id"], server_id)
        self.assertEqual(
            (result["record"]["id"], result["record"]["apply_status"]),
            (record_id, state),
        )
        records = self.client.expect(
            "GET",
            "/inner/mcp-server/permissions/apply-records/",
            query={"target_app_code": self.app.app_code, "query": self.gateway},
        )
        matched = [item for item in records if item["record"]["id"] == record_id]
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["mcp_server"]["id"], server_id)
        self.assertEqual(matched[0]["record"]["apply_status"], state)
        return result["record"]

    def test_mcp_application_cancel_and_delete(self):
        synced = self.client.expect(
            "POST",
            self.sync + "stages/prod/mcp-servers/",
            body={
                "mcp_servers": [
                    {
                        "name": "records",
                        "description": "Record lifecycle fixture",
                        "resource_names": ["echo"],
                        "tool_names": ["echo"],
                        "is_public": True,
                        "status": 1,
                        "protocol_type": "streamable_http",
                    }
                ]
            },
        )
        server_name = synced[0]["name"]
        lookup = "/inner/mcp-servers/-/lookup/"
        ready = self.client.poll(
            lambda: self.client.request("GET", lookup, query={"names": server_name}),
            lambda response: (
                response.status == 200 and len(response.body.get("data", [])) == 1
            ),
            "MCP record fixture availability",
        )
        server_id = ready.body["data"][0]["id"]
        application = self.client.expect(
            "POST",
            "/inner/mcp-server/permissions/apply/",
            body={
                "target_app_code": self.app.app_code,
                "mcp_server_ids": [server_id],
                "applied_by": os.environ.get("E2E_MAINTAINER", "admin"),
                "reason": self.gateway,
            },
        )
        self.assertEqual(len(application), 1)
        self.assertEqual(application[0]["mcp_server_id"], server_id)
        self.assertEqual(application[0]["bk_app_code"], self.app.app_code)
        control = self.client.expect(
            "POST",
            "/inner/mcp-server/permissions/apply/",
            body={
                "target_app_code": self.client.app_code,
                "mcp_server_ids": [server_id],
                "applied_by": os.environ.get("E2E_MAINTAINER", "admin"),
                "reason": self.gateway,
            },
        )[0]
        record_id = application[0]["record_id"]
        self.check_mcp_record(record_id, server_id, "pending")
        path = f"/inner/mcp-server/permissions/apply-records/{record_id}/"
        wrong = self.operate_params(app_code=self.client.app_code)
        self.assert_error(
            self.client.request("POST", path + "cancel/", body=wrong), 404, "NOT_FOUND"
        )
        self.assert_error(
            self.client.request("DELETE", path, query=wrong), 404, "NOT_FOUND"
        )
        self.assert_error(
            self.client.request(
                "GET", path, query={"target_app_code": self.client.app_code}
            ),
            404,
            "NOT_FOUND",
        )
        self.assert_error(
            self.client.request("DELETE", path, query=self.operate_params()),
            400,
            "FAILED_PRECONDITION",
        )
        self.check_mcp_record(record_id, server_id, "pending")
        self.client.expect(
            "POST", path + "cancel/", status=204, body=self.operate_params()
        )
        canceled = self.check_mcp_record(record_id, server_id, "canceled")
        self.assertTrue(canceled["handled_time"])
        self.assertTrue(canceled["handled_by"])
        self.assert_error(
            self.client.request("POST", path + "cancel/", body=self.operate_params()),
            400,
            "FAILED_PRECONDITION",
        )
        self.check_mcp_record(record_id, server_id, "canceled")
        self.client.expect("DELETE", path, status=204, query=self.operate_params())
        self.assert_error(
            self.client.request(
                "GET", path, query={"target_app_code": self.app.app_code}
            ),
            404,
            "NOT_FOUND",
        )
        self.assert_error(
            self.client.request("DELETE", path, query=self.operate_params()),
            404,
            "NOT_FOUND",
        )
        remaining = self.client.expect(
            "GET",
            "/inner/mcp-server/permissions/apply-records/",
            query={"target_app_code": self.app.app_code, "query": self.gateway},
        )
        self.assertNotIn(record_id, [item["record"]["id"] for item in remaining])

        control_record = self.client.expect(
            "GET",
            f"/inner/mcp-server/permissions/apply-records/{control['record_id']}/",
            query={"target_app_code": self.client.app_code},
        )
        self.assertEqual(control_record["record"]["id"], control["record_id"])
        self.assertEqual(control_record["record"]["apply_status"], "pending")
        self.assertEqual(control_record["mcp_server"]["id"], server_id)
