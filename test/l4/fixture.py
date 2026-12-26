"""Run the same ITSM/ESB fixtures as the cluster suite, locally in Dashboard."""

import json
import runpy
import sys
from pathlib import Path

import django
import requests

django.setup()
# Read the fixture identities from the local, flat Bruno environment.
variables = dict(
    line.strip().split(": ", 1)
    for line in Path("/l4/full.bru").read_text().splitlines()
    if ": " in line
)
if sys.argv[-2] == "prepare":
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
        "runId": sys.argv[-1],
        "app": variables["test_bk_app_code"],
        "maintainer": variables["v2_maintainer"],
    }
)
runpy.run_path("/l4/fixtures.py", run_name="__main__")
