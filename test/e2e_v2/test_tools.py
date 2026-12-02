"""Assert key aliases, exact time conversions and invalid tool inputs."""

import base64
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from .client import GatewayTestCase


class KeyAndTimeToolsTest(GatewayTestCase):
    fixture_kind = "keys"

    def test_public_key_aliases(self):
        self.create_gateway(self.gateway)
        expected = self.client.expect("GET", self.sync + "public_key/")
        pem = expected["public_key"]
        encoded = "".join(
            line for line in pem.splitlines() if not line.startswith("-----")
        )
        der = base64.b64decode(encoded, validate=True)
        self.assertEqual(der[0], 0x30)
        self.assertGreater(len(der), 128)
        for route in (
            f"/open/gateway/{self.gateway}/public_key/",
            f"/open/gateways/{self.gateway}/public_key/",
        ):
            response = self.client.request("GET", route)
            self.assertEqual(
                response.status, 200, self.client.describe_response(response)
            )
            self.assertEqual(response.body["code"], 0)
            self.assertTrue(response.body["result"])
            self.assertEqual(response.body["data"]["public_key"], pem)
            self.assertEqual(response.body["data"]["issuer"], "APIGW")
        missing = self.client.request(
            "GET", "/open/gateways/missing-e2e-key/public_key/"
        )
        self.assertEqual(missing.status, 404, self.client.describe_response(missing))
        self.assertFalse(missing.body["result"])

    def test_time_values_and_invalid_input(self):
        prefix = "/open/tools/time/"
        before = time.time()
        timestamp = self.client.expect("GET", prefix + "get_current_unix_timestamp/")[
            "unix_timestamp"
        ]
        self.assertGreaterEqual(timestamp, int(before) - 5)
        self.assertLessEqual(timestamp, int(time.time()) + 5)
        text = self.client.expect(
            "GET", prefix + "get_datetime/", query={"tz_name": "UTC"}
        )["datetime"]
        actual = (
            datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
            .replace(tzinfo=ZoneInfo("UTC"))
            .timestamp()
        )
        self.assertLess(abs(actual - time.time()), 5)
        server_zone = ZoneInfo(os.environ.get("E2E_SERVER_TIMEZONE", "Asia/Shanghai"))
        expected = int(datetime(2024, 1, 2, 3, 4, 5, tzinfo=server_zone).timestamp())
        converted = self.client.expect(
            "POST",
            prefix + "parse_datetime_str_to_timestamp/",
            body={"datetime": "2024-01-02 03:04:05"},
        )
        self.assertEqual(converted["timestamp"], expected)
        for method, path, kwargs in (
            ("GET", "get_datetime/", {"query": {"tz_name": "E2E/Invalid"}}),
            (
                "POST",
                "parse_datetime_str_to_timestamp/",
                {"body": {"datetime": "invalid-date"}},
            ),
        ):
            response = self.client.request(method, prefix + path, **kwargs)
            self.assertEqual(
                response.status, 400, self.client.describe_response(response)
            )
            self.assertEqual(response.body["error"]["code"], "INVALID_ARGUMENT")
