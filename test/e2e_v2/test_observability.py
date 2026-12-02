"""Query real gateway request logs and process isolated monitoring callbacks."""

import json
import os
import time
from uuid import uuid4

from .client import ApiClient, GatewayTestCase
from .test_itsm import run_django_fixture
from .test_release import resource_document


class ObservabilityTest(GatewayTestCase):
    fixture_kind = "observe"

    def setUp(self):
        super().setUp()
        self.app = ApiClient(
            self.client.base_url,
            os.environ["E2E_TEST_APP_CODE"],
            os.environ["E2E_TEST_APP_SECRET"],
            host=self.client.host,
        )
        self.gateway_id = self.create_gateway(self.gateway)["id"]
        self.sync_stage(self.gateway, "prod")
        document = resource_document(self.gateway, "observe", include_removed=False)
        document["paths"].pop("/hidden")
        document["paths"]["/echo"]["get"]["x-bk-apigateway-resource"]["authConfig"] = {
            "appVerifiedRequired": True,
            "userVerifiedRequired": False,
            "resourcePermissionRequired": False,
        }
        self.sync_resources(document)
        rows = self.client.expect(
            "GET", self.public + "resources/", query={"fields": "id,name"}
        )
        self.resource_id = next(row["id"] for row in rows if row["name"] == "echo")
        self.create_version("1.0.0")
        self.publish("1.0.0", ["prod"])
        self.route = f"/api/{self.gateway}/prod/echo"
        self.client.poll(
            lambda: self.client.request("GET", self.route),
            lambda response: response.status == 200,
            "observability route readiness",
        )

    def assert_invalid(self, response):
        self.assertEqual(response.status, 400, self.client.describe_response(response))
        self.assertEqual(response.body["error"]["code"], "INVALID_ARGUMENT")

    def test_real_request_logs_filters_and_pagination(self):
        started = int(time.time())
        generated = []
        for caller in (self.app, self.app, self.client):
            # Workers can observe the new route at different times during publication.
            response = caller.poll(
                lambda caller=caller: caller.request("GET", self.route),
                lambda result: result.status != 404,
                "observability route on the receiving APISIX worker",
            )
            self.assertEqual(
                response.status, 200, self.client.describe_response(response)
            )
            self.assertEqual(response.body["method"], "GET")
            request_id = response.headers["x-bkapi-request-id"]
            self.assertTrue(request_id)
            generated.append((caller.app_code, request_id))
        self.assertEqual(len({request_id for _, request_id in generated}), 3)
        lookup = "/open/tools/log/query_by_request_id/"
        for app_code, request_id in generated:
            found = self.client.poll(
                lambda request_id=request_id: self.client.request(
                    "GET", lookup, query={"request_id": request_id}
                ),
                lambda r: r.status == 200 and len(r.body.get("data", [])) == 1,
                "APISIX access log ingestion",
            ).body["data"][0]
            self.assertEqual(
                (
                    found["request_id"],
                    found["app_code"],
                    found["resource_id"],
                    found["resource_name"],
                    found["stage"],
                    found["status"],
                ),
                (request_id, app_code, self.resource_id, "echo", "prod", 200),
            )
        self.assertEqual(
            self.client.expect("GET", lookup, query={"request_id": str(uuid4())}), []
        )
        request_ids = [rid for app, rid in generated if app == self.app.app_code]
        path = f"/inner/apps/{self.app.app_code}/monitor/request-logs/"
        query = {
            "gateway_name": self.gateway,
            "resource_name": "echo",
            "status": 200,
            "time_start": started - 60,
            "time_end": int(time.time()),
            "limit": 100,
        }
        data = self.client.poll(
            lambda: self.client.request("GET", path, query=query),
            lambda r: (
                r.status == 200
                and {row["request_id"] for row in r.body["data"]["results"]}
                == set(request_ids)
            ),
            "application log query to include this run's calls",
        ).body["data"]
        self.assertEqual(data["count"], 2)
        for row in data["results"]:
            self.assertEqual(
                (
                    row["gateway_name"],
                    row["stage"],
                    row["resource_name"],
                    row["status"],
                ),
                (self.gateway, "prod", "echo", 200),
            )
            self.assertIsInstance(row["timestamp"], int)
        pages = [
            self.client.expect(
                "GET", path, query={**query, "limit": 1, "offset": offset}
            )
            for offset in (0, 1)
        ]
        self.assertEqual([page["count"] for page in pages], [2, 2])
        self.assertCountEqual(
            [page["results"][0]["request_id"] for page in pages], request_ids
        )
        exact = self.client.expect(
            "GET", path, query={**query, "request_id": request_ids[0]}
        )
        self.assertEqual(exact["count"], 1)
        self.assertEqual(exact["results"][0]["request_id"], request_ids[0])
        foreign = self.client.expect(
            "GET", path, query={**query, "request_id": generated[2][1]}
        )
        self.assertEqual(foreign, {"count": 0, "results": []})
        self.assertEqual(
            self.client.expect("GET", path, query={**query, "status": 503}),
            {"count": 0, "results": []},
        )
        self.assertEqual(
            self.client.expect(
                "GET",
                path,
                query={**query, "time_start": started - 120, "time_end": started - 1},
            ),
            {"count": 0, "results": []},
        )
        self.assert_invalid(
            self.client.request("GET", path, query={**query, "limit": 101})
        )
        self.assert_invalid(
            self.client.request("GET", path, query={**query, "time_end": started - 61})
        )

    def remove_alarms(self, alarm_ids):
        if not self.gateway.startswith("bp-e2e-observe-") or not all(
            value.startswith("e2e-alarm-") for value in alarm_ids
        ):
            raise ValueError("Alarm cleanup requires this test's isolated fixture IDs")
        run_django_fixture(
            "from apigateway.apps.monitor.models import AlarmRecord\n"
            f"ids = {alarm_ids!r}\n"
            f"gateway_name = {self.gateway!r}\n"
            f"app_code = {self.app.app_code!r}\n"
            "assert gateway_name.startswith('bp-e2e-observe-')\n"
            "assert all(value.startswith('e2e-alarm-') for value in ids)\n"
            "AlarmRecord.objects.filter(alarm_id__in=ids, app_code=app_code, gateway__name=gateway_name).delete()\n"
        )

    def test_monitor_callback_queue_and_application_alarm_query(self):
        token = os.environ["E2E_MONITOR_TOKEN"]
        if not os.environ.get("E2E_DJANGO_FIXTURE_CMD"):
            raise RuntimeError(
                "E2E_DJANGO_FIXTURE_CMD is required for owned alarm cleanup"
            )
        now = int(time.time())
        # AlarmRecord accepts at most 32 characters, including the fixture prefix.
        alarm_ids = ["e2e-alarm-" + uuid4().hex[:22] for _ in range(3)]
        self.addCleanup(self.remove_alarms, alarm_ids)
        event = {
            "type": "ANOMALY_NOTICE",
            "strategy": {"id": 29},
            "event": {
                "id": alarm_ids[0],
                "begin_time": now,
                "create_time": now,
                "dimensions": {
                    "api_id": self.gateway_id,
                    "resource_id": self.resource_id,
                    "stage": "prod",
                    "app_code": self.app.app_code,
                    "code_name": "E2E_NO_NOTIFICATION",
                },
            },
        }
        callback = "/inner/monitor/alarm-types/app_request/callback/"
        response = self.client.request(
            "POST", callback, query={"token": token}, body=event, auth=False
        )
        self.assertEqual(response.status, 200, self.client.describe_response(response))
        self.assertEqual(
            response.body, {"code": 0, "result": True, "message": "OK", "data": None}
        )
        path = f"/inner/apps/{self.app.app_code}/monitor/alarm-records/"
        query = {
            "gateway_name": self.gateway,
            "time_start": now - 60,
            "time_end": now + 60,
            "limit": 100,
        }
        ready = self.client.poll(
            lambda: self.client.request("GET", path, query=query),
            lambda r: (
                r.status == 200
                and any(
                    row["alarm_id"] == alarm_ids[0] and row["status"] == "skipped"
                    for row in r.body["data"]["results"]
                )
            ),
            "monitor callback queue to finish without a matching error log",
        ).body["data"]
        own = [row for row in ready["results"] if row["alarm_id"] == alarm_ids[0]]
        self.assertEqual(len(own), 1)
        self.assertEqual(
            (own[0]["gateway_name"], own[0]["stage"], own[0]["resource_name"]),
            (self.gateway, "prod", "echo"),
        )
        self.assertEqual(
            self.client.expect(
                "GET",
                path,
                query={**query, "status": "skipped", "resource_name": "echo"},
            )["count"],
            1,
        )
        self.assertEqual(
            self.client.expect("GET", path, query={**query, "status": "received"})[
                "count"
            ],
            0,
        )
        control_path = f"/inner/apps/{self.client.app_code}/monitor/alarm-records/"
        self.assertEqual(
            self.client.expect("GET", control_path, query=query)["count"], 0
        )
        self.assertEqual(
            self.client.expect("GET", path, query={**query, "time_end": now - 1})[
                "count"
            ],
            0,
        )
        bad_event = json.loads(json.dumps(event))
        bad_event["event"]["id"] = alarm_ids[1]
        self.assert_invalid(
            self.client.request(
                "POST",
                callback,
                query={"token": "invalid-e2e-token"},
                body=bad_event,
                auth=False,
            )
        )
        bad_event["event"]["id"] = alarm_ids[2]
        self.assert_invalid(
            self.client.request(
                "POST",
                "/inner/monitor/alarm-types/e2e-unknown/callback/",
                query={"token": token},
                body=bad_event,
                auth=False,
            )
        )
        unchanged = self.client.expect("GET", path, query=query)
        self.assertEqual(
            [row["alarm_id"] for row in unchanged["results"]], [alarm_ids[0]]
        )
