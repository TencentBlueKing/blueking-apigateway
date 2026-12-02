"""Verify real approval callbacks with isolated synthetic external tickets."""

import json
import os
import secrets
import subprocess
from uuid import uuid4

from .test_mcp import MCPFixture


def run_django_fixture(source):
    """Run an explicitly configured fixture command with source on stdin."""
    raw = os.environ.get("E2E_DJANGO_FIXTURE_CMD", "")
    if not raw:
        raise RuntimeError("E2E_DJANGO_FIXTURE_CMD must provide a JSON argv array")
    command = json.loads(raw)
    if (
        not isinstance(command, list)
        or not command
        or not all(isinstance(part, str) and part for part in command)
    ):
        raise ValueError("E2E_DJANGO_FIXTURE_CMD must be a nonempty JSON argv array")
    result = subprocess.run(
        command,
        input=source,
        text=True,
        capture_output=True,
        timeout=60,
        check=False,
    )
    if result.returncode:
        raise AssertionError(
            f"Django fixture command failed with exit {result.returncode}"
        )


class ItsmCallbackTest(MCPFixture):
    fixture_kind = "itsm"

    def bind_ticket(self, kind, record_id, ticket_id, token, *, cancel=False):
        if not self.gateway.startswith("bp-e2e-itsm-"):
            raise ValueError("Ticket fixtures require this test's owned gateway")
        values = {
            "kind": kind,
            "gateway": self.gateway,
            "app": self.app.app_code,
            "record": record_id,
            "ticket": ticket_id,
            "token": token,
            "cancel": cancel,
            "operator": os.environ.get("E2E_MAINTAINER", "admin"),
        }
        run_django_fixture(
            "from django.db import transaction\n"
            "from apigateway.apps.permission.models import AppPermissionApply, AppPermissionRecord\n"
            "from apigateway.apps.mcp_server.models import MCPServerAppPermissionApply\n"
            "from apigateway.service.bk_itsm import _mark_ticket_canceling\n"
            f"fixture = {values!r}\n"
            "assert fixture['gateway'].startswith('bp-e2e-itsm-')\n"
            "with transaction.atomic():\n"
            "    if fixture['kind'] == 'resource':\n"
            "        query = AppPermissionApply.objects.filter(apply_record_id=fixture['record'], gateway__name=fixture['gateway'], bk_app_code=fixture['app'], status='pending')\n"
            "    else:\n"
            "        assert fixture['kind'] == 'mcp_server'\n"
            "        query = MCPServerAppPermissionApply.objects.filter(id=fixture['record'], mcp_server__gateway__name=fixture['gateway'], bk_app_code=fixture['app'], status='pending')\n"
            "    assert query.count() == 1\n"
            "    query.update(itsm_ticket_id=fixture['ticket'], itsm_callback_token=fixture['token'])\n"
            "    if fixture['kind'] == 'resource':\n"
            "        assert AppPermissionRecord.objects.filter(id=fixture['record'], gateway__name=fixture['gateway'], bk_app_code=fixture['app']).update(itsm_ticket_id=fixture['ticket']) == 1\n"
            "if fixture['cancel']:\n"
            "    assert _mark_ticket_canceling(fixture['ticket'], fixture['operator']) is True\n"
        )

    def record_state(self, kind, record_id):
        group = "gateways" if kind == "resource" else "mcp-server"
        record = self.client.expect(
            "GET",
            f"/inner/{group}/permissions/apply-records/{record_id}/",
            query={"target_app_code": self.app.app_code},
        )
        return (
            record["apply_status"]
            if kind == "resource"
            else record["record"]["apply_status"]
        )

    def apply(self, kind):
        if kind == "resource":
            resources = self.client.expect(
                "GET", self.public + "resources/", query={"fields": "id,name"}
            )
            resource_id = next(
                item["id"] for item in resources if item["name"] == "echo"
            )
            return self.client.expect(
                "POST",
                f"/inner/gateways/{self.gateway}/permissions/app-permissions/apply/",
                status=201,
                body={
                    "target_app_code": self.app.app_code,
                    "grant_dimension": "resource",
                    "resource_ids": [resource_id],
                    "expire_days": 180,
                    "reason": self.gateway,
                },
            )["record_id"]
        return self.client.expect(
            "POST",
            "/inner/mcp-server/permissions/apply/",
            body={
                "target_app_code": self.app.app_code,
                "mcp_server_ids": [self.servers["streamable_http"]["id"]],
                "applied_by": os.environ.get("E2E_MAINTAINER", "admin"),
                "reason": self.gateway,
            },
        )[0]["record_id"]

    def callback(self, payload, *, client=None):
        response = (client or self.client).request(
            "POST", "/inner/itsm/callback/", body=payload
        )
        return response

    def assert_bad_callback(self, response, phrase):
        self.assertEqual(response.status, 400, self.client.describe_response(response))
        self.assertEqual(response.body["error"]["code"], "INVALID_ARGUMENT")
        self.assertIn(phrase, response.body["error"]["message"])

    def check_callback_lifecycle(self, kind):
        for state in ("rejected", "canceled", "approved"):
            with self.subTest(kind=kind, state=state):
                record_id = self.apply(kind)
                token = secrets.token_urlsafe(24)
                ticket_id = "e2e-" + uuid4().hex
                self.bind_ticket(
                    kind, record_id, ticket_id, token, cancel=state == "canceled"
                )
                payload = {
                    "callback_token": token,
                    "ticket": {
                        "id": ticket_id,
                        "approve_result": state == "approved",
                        "form_data": {
                            "apply_record_id": record_id,
                            "grant_dimension": kind,
                        },
                    },
                }
                self.assertEqual(self.record_state(kind, record_id), "pending")
                wrong_source = self.callback(payload, client=self.app)
                self.assert_bad_callback(wrong_source, "invalid callback source app")
                self.assert_bad_callback(
                    self.callback({**payload, "callback_token": "invalid-e2e-token"}),
                    "invalid callback_token",
                )
                self.assert_bad_callback(
                    self.callback(
                        {
                            **payload,
                            "ticket": {**payload["ticket"], "id": "invalid-e2e-ticket"},
                        }
                    ),
                    "ticket id mismatch",
                )
                self.assertEqual(self.record_state(kind, record_id), "pending")
                accepted = self.callback(payload)
                self.assertEqual(
                    accepted.status, 200, self.client.describe_response(accepted)
                )
                self.assertEqual(accepted.body, {"result": True, "message": "success"})
                self.assertEqual(self.record_state(kind, record_id), state)
                repeated = self.callback(payload)
                self.assertEqual(
                    repeated.status, 200, self.client.describe_response(repeated)
                )
                self.assertEqual(self.record_state(kind, record_id), state)
        if kind == "resource":
            page = self.app.expect(
                "GET",
                "/open/app/permissions/",
                query={"gateway_name": self.gateway, "grant_dimension": "resource"},
            )
            self.assertEqual(page["count"], 1)
            self.assertEqual(page["results"][0]["resource_name"], "echo")
        else:
            self.assert_tool(
                self.wait_proxy(self.servers["streamable_http"], client=self.app), "v1"
            )

    def test_api_ticket_results_and_validation(self):
        self.check_callback_lifecycle("resource")

    def test_mcp_ticket_results_and_validation(self):
        self.check_callback_lifecycle("mcp_server")
