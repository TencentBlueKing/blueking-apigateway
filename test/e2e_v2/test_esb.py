"""Exercise isolated ESB application fixtures and exact permission records."""

import os
import unittest
from uuid import uuid4

from .client import ApiClient


class EsbPermissionTest(unittest.TestCase):
    def setUp(self):
        self.client = ApiClient.from_env()
        required = (
            "E2E_ESB_SYSTEM_ID",
            "E2E_ESB_COMPONENT_ID",
            "E2E_ESB_GRANTED_COMPONENT_ID",
            "E2E_ESB_APP_CODE",
        )
        missing = [key for key in required if not os.environ.get(key)]
        if missing:
            raise RuntimeError("Dedicated ESB fixtures required: " + ", ".join(missing))
        self.system = int(os.environ["E2E_ESB_SYSTEM_ID"])
        self.component = int(os.environ["E2E_ESB_COMPONENT_ID"])
        self.granted = int(os.environ["E2E_ESB_GRANTED_COMPONENT_ID"])
        self.app = os.environ["E2E_ESB_APP_CODE"]
        self.assertNotEqual(self.component, self.granted)
        self.query = {"target_app_code": self.app}
        self.prefix = "/inner/esb/systems/"

    def test_system_components_application_records_and_renewal(self):
        systems = self.client.expect(
            "GET", self.prefix, query={"user_auth_type": "default"}
        )
        system = next(item for item in systems if item["id"] == self.system)
        self.assertIsInstance(system["name"], str)
        components = self.client.expect(
            "GET",
            self.prefix + f"{self.system}/permissions/components/",
            query=self.query,
        )
        by_id = {item["id"]: item for item in components}
        self.assertIn(self.component, by_id)
        self.assertIn(self.granted, by_id)
        self.assertEqual(by_id[self.component]["system_name"], system["name"])
        self.assertEqual(by_id[self.granted]["permission_status"], "owned")
        reason = "api-v2-e2e-" + uuid4().hex
        application = self.client.expect(
            "POST",
            self.prefix + f"{self.system}/permissions/apply/",
            status=201,
            body={
                **self.query,
                "component_ids": [self.component],
                "expire_days": 180,
                "reason": reason,
            },
        )
        record_id = application["record_id"]
        detail_path = self.prefix + f"permissions/apply-records/{record_id}/"
        record = self.client.expect("GET", detail_path, query=self.query)
        self.assertEqual(
            (
                record["id"],
                record["bk_app_code"],
                record["reason"],
                record["apply_status"],
            ),
            (record_id, self.app, reason, "pending"),
        )
        self.assertEqual([row["id"] for row in record["components"]], [self.component])
        page = self.client.expect(
            "GET",
            self.prefix + "permissions/apply-records/",
            query={**self.query, "limit": 1, "offset": 0},
        )
        self.assertGreaterEqual(page["count"], 1)
        self.assertEqual(page["results"][0]["id"], record_id)
        wrong = self.client.request(
            "GET", detail_path, query={"target_app_code": self.client.app_code}
        )
        self.assertEqual(wrong.status, 404, self.client.describe_response(wrong))
        self.assertEqual(wrong.body["error"]["code"], "NOT_FOUND")
        rows = self.client.expect(
            "GET", self.prefix + "permissions/app-permissions/", query=self.query
        )
        before = next(row for row in rows if row["id"] == self.granted)
        self.assertEqual(before["permission_status"], "owned")
        self.client.expect(
            "POST",
            self.prefix + "permissions/renew/",
            status=204,
            body={**self.query, "component_ids": [self.granted], "expire_days": 360},
        )
        renewed = self.client.expect(
            "GET", self.prefix + "permissions/app-permissions/", query=self.query
        )
        after = next(row for row in renewed if row["id"] == self.granted)
        self.assertEqual(after["permission_status"], "owned")
        self.assertGreater(after["expires_in"], before["expires_in"])
        invalid = self.client.request(
            "POST",
            self.prefix + f"{self.system}/permissions/apply/",
            body={
                **self.query,
                "component_ids": [
                    int(os.environ.get("E2E_ESB_OTHER_COMPONENT_ID", "2147483647"))
                ],
                "expire_days": 180,
            },
        )
        self.assertEqual(invalid.status, 400, self.client.describe_response(invalid))
        self.assertEqual(invalid.body["error"]["code"], "INVALID_ARGUMENT")
        preserved = self.client.expect("GET", detail_path, query=self.query)
        self.assertEqual(
            (preserved["id"], preserved["apply_status"]), (record_id, "pending")
        )
