"""Minimal bounded MCP transports for gateway-level protocol regression tests."""

import json
import os
import time
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request


def authorization(client, *, user=False):
    values = {"bk_app_code": client.app_code, "bk_app_secret": client.app_secret}
    if user:
        values["access_token"] = os.environ["E2E_USER_ACCESS_TOKEN"]
    return {"X-Bkapi-Authorization": json.dumps(values)}


def rpc_request(method, params=None, request_id=1):
    message = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        message["params"] = params
    return message


def initialize_params():
    return {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "gateway-e2e", "version": "1.0.0"},
    }


def rpc_message(body, request_id):
    if isinstance(body, str):
        messages = [
            json.loads(line[5:].strip())
            for line in body.splitlines()
            if line.startswith("data:")
        ]
        body = next((item for item in messages if item.get("id") == request_id), {})
    if not isinstance(body, dict) or body.get("jsonrpc") != "2.0":
        raise AssertionError("Expected a JSON-RPC 2.0 response")
    if body.get("id") != request_id:
        raise AssertionError("Expected a response for the requested RPC ID")
    return body


def rpc_result(body, request_id):
    message = rpc_message(body, request_id)
    if "error" in message or "result" not in message:
        raise AssertionError("Expected a successful JSON-RPC result")
    return message["result"]


class StreamableMCP:
    def __init__(self, client, path, *, user=False):
        self.client = client
        self.path = path
        self.headers = authorization(client, user=user)
        self.headers["Accept"] = "application/json, text/event-stream"
        self.request_id = 0

    def request(self, method, params=None):
        self.request_id += 1
        response = self.client.request(
            "POST",
            self.path,
            headers=self.headers,
            body=rpc_request(method, params, self.request_id),
        )
        if response.status != 200:
            raise AssertionError(self.client.describe_response(response))
        return rpc_result(response.body, self.request_id)


class SSEMCP:
    """Keep the receive stream open while submitting messages to its endpoint."""

    def __init__(self, client, path, *, user=False):
        self.client = client
        self.path = path
        self.headers = authorization(client, user=user)
        headers = {**self.headers, "Accept": "text/event-stream"}
        if client.host:
            headers["Host"] = client.host
        request = Request(client.url(path), headers=headers)
        self.stream = client.opener.open(request, timeout=client.request_timeout)
        if self.stream.status != 200:
            self.close()
            raise AssertionError("SSE connection did not return HTTP 200")
        if not self.stream.headers.get("Content-Type", "").startswith(
            "text/event-stream"
        ):
            self.close()
            raise AssertionError("SSE connection has an unexpected media type")
        try:
            event, endpoint = self.read_event()
        except Exception:
            self.close()
            raise
        if event != "endpoint":
            self.close()
            raise AssertionError("SSE connection did not advertise its endpoint")
        target = urlsplit(endpoint)
        configured = urlsplit(client.base_url)
        allowed_hosts = {configured.netloc, client.host}
        expected_path = urlsplit(client.url(path)).path
        if (
            target.scheme not in ("", configured.scheme)
            or (target.netloc and target.netloc not in allowed_hosts)
            or target.path != expected_path
            or set(parse_qs(target.query)) != {"sessionid"}
            or not parse_qs(target.query)["sessionid"][0]
        ):
            self.close()
            raise AssertionError(
                "SSE endpoint must retain the gateway origin, path and session"
            )
        self.endpoint = target.path + "?" + target.query
        self.request_id = 0

    def close(self):
        self.stream.close()

    def read_event(self):
        deadline = time.monotonic() + self.client.request_timeout
        event = "message"
        data = []
        while time.monotonic() < deadline:
            raw = self.stream.readline(1024 * 1024)
            if not raw:
                raise AssertionError("SSE stream closed before a complete event")
            line = raw.decode("utf-8").rstrip("\r\n")
            if not line and data:
                return event, "\n".join(data)
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].strip())
        raise AssertionError("Timed out waiting for an SSE event")

    def notify_initialized(self):
        response = self.client.request(
            "POST",
            self.endpoint,
            headers=self.headers,
            body={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        if response.status != 202:
            raise AssertionError(self.client.describe_response(response))

    def request(self, method, params=None):
        self.request_id += 1
        response = self.client.request(
            "POST",
            self.endpoint,
            headers=self.headers,
            body=rpc_request(method, params, self.request_id),
        )
        if response.status != 202:
            raise AssertionError(self.client.describe_response(response))
        _, content = self.read_event()
        return rpc_result(json.loads(content), self.request_id)
