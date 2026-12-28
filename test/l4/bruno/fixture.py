"""Run the same ITSM/ESB fixtures as the cluster suite, locally in Dashboard."""

import json
import runpy
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from time import monotonic, sleep

import django
import requests
from django.conf import settings

ITSM_APPROVER = "l4-second-admin"
FIXTURE_PREFIX = "APIGW_E2E_FIXTURES="


def replace_itsm_fixtures(run_id, fixtures):
    outcomes = {"approved": "approve", "rejected": "reject"}
    tickets = {row["ticket_id"]: outcomes[row["expected_status"]] for row in fixtures}
    response = requests.post(
        f"{settings.BK_ITSM4_URL_PREFIX}/fixtures/",
        json={"run_id": run_id, "operator": ITSM_APPROVER, "tickets": tickets},
        timeout=10,
    )
    response.raise_for_status()


def verify_itsm_approvers(run_id, app):
    from apigateway.apps.mcp_server.models import MCPServerAppPermissionApply
    from apigateway.apps.permission.models import (
        AppPermissionRecord,
        AppResourcePermission,
    )
    from apigateway.biz.bk_itsm import ITSM_PERMISSION_APPROVAL_HANDLER

    gateway = f"bp-e2e-itsm-{run_id}"
    resource_records = (
        AppPermissionRecord.objects.filter(gateway__name=gateway, bk_app_code=app)
        .order_by("status")
        .values_list("status", "handled_by")
    )
    mcp_records = (
        MCPServerAppPermissionApply.objects.filter(
            mcp_server__gateway__name=gateway, bk_app_code=app
        )
        .order_by("status")
        .values_list("status", "handled_by")
    )
    resource_grants = AppResourcePermission.objects.filter(
        gateway__name=gateway, bk_app_code=app
    ).values_list("handled_by", flat=True)

    expected_records = [
        ("approved", ITSM_APPROVER),
        ("rejected", ITSM_PERMISSION_APPROVAL_HANDLER),
    ]
    expected = (expected_records, expected_records, [ITSM_APPROVER])
    deadline = monotonic() + 10
    while True:
        actual = (
            list(resource_records.all()),
            list(mcp_records.all()),
            list(resource_grants.all()),
        )
        if actual == expected:
            print(
                "Verified ITSM approver backfill for resource records, resource grants, and MCP records"
            )
            return
        if monotonic() >= deadline:
            raise RuntimeError(
                f"ITSM approver backfill incomplete, expected {expected!r}, got {actual!r}"
            )
        sleep(0.25)


django.setup()
# Read the fixture identities from the local, flat Bruno environment.
variables = dict(
    line.strip().split(": ", 1)
    for line in Path("/l4/full.bru").read_text().splitlines()
    if ": " in line
)
action, run_id = sys.argv[-2:]
if action == "verify-itsm":
    verify_itsm_approvers(run_id, variables["test_bk_app_code"])
    sys.exit(0)

if action == "prepare":
    ticket = variables["v2_dashboard_cookie"]
    response = requests.get(
        f"http://{variables['dashboard_host']}/backend/settings/env-vars/",
        headers={"Host": "127.0.0.1", "Cookie": ticket},
        timeout=10,
    )
    response.raise_for_status()
    cookies = [ticket, *(f"{key}={value}" for key, value in response.cookies.items())]
    print("APIGW_E2E_COOKIE=" + "; ".join(cookies))

sys.argv[-1] = json.dumps(
    {
        "runId": run_id,
        "app": variables["test_bk_app_code"],
        "maintainer": variables["v2_maintainer"],
    }
)
if action == "prepare":
    # Register the exact ITSM tickets created by the shared fixture before
    # Bruno can submit callbacks for them.
    output = StringIO()
    with redirect_stdout(output):
        runpy.run_path("/l4/fixtures.py", run_name="__main__")
    for line in output.getvalue().splitlines():
        if line.startswith(FIXTURE_PREFIX):
            payload = json.loads(line.removeprefix(FIXTURE_PREFIX))
            replace_itsm_fixtures(run_id, payload["itsmFixtures"])
            break
    else:
        raise RuntimeError("Shared fixture did not return ITSM tickets")
    print(output.getvalue(), end="")
else:
    runpy.run_path("/l4/fixtures.py", run_name="__main__")
    replace_itsm_fixtures(run_id, [])
