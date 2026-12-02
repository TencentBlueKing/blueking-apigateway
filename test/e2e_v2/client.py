"""Small HTTP client shared by the deployed API v2 regression tests."""

from __future__ import annotations

import json
import os
import re
import time
import unittest
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4


@dataclass(frozen=True)
class ApiResponse:
    status: int
    body: Any
    headers: dict[str, str]


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


class ApiClient:
    """Send API-relative or data-plane requests without exposing credentials."""

    def __init__(
        self, base_url: str, app_code: str, app_secret: str, *, host: str = ""
    ):
        self.base_url = base_url.rstrip("/")
        self.app_code = app_code
        self.app_secret = app_secret
        self.host = host
        self.poll_timeout = float(os.environ.get("E2E_POLL_TIMEOUT", "120"))
        self.request_timeout = float(os.environ.get("E2E_REQUEST_TIMEOUT", "30"))
        # Local gateway traffic must not be redirected through a shell HTTP proxy.
        self.opener = build_opener(ProxyHandler({}), _NoRedirect())
        self._secrets = [
            value
            for name, value in os.environ.items()
            if name.startswith("E2E_")
            and any(word in name for word in ("SECRET", "TOKEN", "PASSWORD"))
        ]
        self._secrets.append(app_secret)

    @classmethod
    def from_env(cls) -> ApiClient:
        required = (
            "E2E_GATEWAY_BASE_URL",
            "E2E_ADMIN_APP_CODE",
            "E2E_ADMIN_APP_SECRET",
        )
        missing = [name for name in required if not os.environ.get(name)]
        if missing:
            raise RuntimeError("Missing E2E configuration: " + ", ".join(missing))
        return cls(
            os.environ[required[0]],
            os.environ[required[1]],
            os.environ[required[2]],
            host=os.environ.get("E2E_GATEWAY_HOST", ""),
        )

    def redact(self, value: Any) -> str:
        result = str(value)
        for secret in self._secrets:
            if secret:
                result = result.replace(secret, "[redacted]")
        return result

    def url(self, path: str) -> str:
        if path.startswith(("http://", "https://")):
            return path
        if path.startswith(("/sync/", "/open/", "/inner/", "/mcp-servers/")):
            return self.base_url + "/api/v2" + path
        if path.startswith("/api/v2/"):
            return self.base_url + path
        origin = urlsplit(self.base_url)
        return urlunsplit((origin.scheme, origin.netloc, path, "", ""))

    def request(
        self,
        method: str,
        path: str,
        *,
        body: Any = None,
        data: bytes | None = None,
        query: dict | None = None,
        headers: dict[str, str] | None = None,
        auth: bool = True,
    ) -> ApiResponse:
        if body is not None and data is not None:
            raise ValueError("Specify either JSON body or raw data")
        url = self.url(path)
        if query:
            url += ("&" if "?" in url else "?") + urlencode(query, doseq=True)
        request_headers = {"Accept": "application/json"}
        target = urlsplit(url)
        configured = urlsplit(self.base_url)
        same_origin = (target.scheme, target.netloc) == (
            configured.scheme,
            configured.netloc,
        )
        if same_origin:
            if self.host:
                request_headers["Host"] = self.host
            if auth:
                request_headers["X-Bkapi-Authorization"] = json.dumps(
                    {"bk_app_code": self.app_code, "bk_app_secret": self.app_secret}
                )
        elif auth:
            raise ValueError(
                "Authenticated requests must use the configured gateway origin"
            )
        if body is not None:
            data = json.dumps(body).encode()
            request_headers["Content-Type"] = "application/json"
        request_headers.update(headers or {})
        request = Request(
            url, data=data, headers=request_headers, method=method.upper()
        )
        try:
            response = self.opener.open(request, timeout=self.request_timeout)
        except HTTPError as error:
            response = error
        except (URLError, TimeoutError) as error:
            raise AssertionError(
                self.redact(f"{method} {urlsplit(url).path} transport failed: {error}")
            ) from None
        with response:
            raw = response.read()
            response_headers = {
                name.lower(): value for name, value in response.headers.items()
            }
            text = raw.decode("utf-8", errors="replace")
            try:
                result = json.loads(text) if text else None
            except json.JSONDecodeError:
                result = text
            return ApiResponse(response.status, result, response_headers)

    def expect(self, method: str, path: str, *, status: int = 200, **kwargs) -> Any:
        response = self.request(method, path, **kwargs)
        if response.status != status:
            raise AssertionError(
                f"{method} {urlsplit(path).path}: expected HTTP {status}, got {self.describe_response(response)}"
            )
        if isinstance(response.body, dict) and "error" in response.body:
            raise AssertionError(
                f"{method} {urlsplit(path).path}: {self.describe_response(response)}"
            )
        if isinstance(response.body, dict):
            return response.body.get("data", response.body)
        return response.body

    @staticmethod
    def describe_response(response: ApiResponse) -> str:
        detail = f"HTTP {response.status}"
        if isinstance(response.body, dict) and isinstance(
            response.body.get("error"), dict
        ):
            code = response.body["error"].get("code")
            if isinstance(code, str) and re.fullmatch(r"[A-Z_0-9-]{1,64}", code):
                detail += f" ({code})"
        return detail

    def poll(
        self,
        callback: Callable[[], Any],
        predicate: Callable[[Any], bool],
        description: str,
        *,
        timeout: float | None = None,
        interval: float = 1,
    ) -> Any:
        deadline = time.monotonic() + (
            self.poll_timeout if timeout is None else timeout
        )
        while True:
            result = callback()
            if predicate(result):
                return result
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                detail = (
                    self.describe_response(result)
                    if isinstance(result, ApiResponse)
                    else "predicate not satisfied"
                )
                raise AssertionError(
                    self.redact(f"Timed out waiting for {description}; {detail}")
                )
            time.sleep(min(interval, remaining))


class GatewayTestCase(unittest.TestCase):
    """Provision and clean isolated gateway fixtures through API v2."""

    fixture_kind = "release"

    def setUp(self):
        self.client = ApiClient.from_env()
        self.backend = os.environ.get("E2E_BACKEND_URL")
        if not self.backend:
            raise RuntimeError(
                "Missing E2E_BACKEND_URL for an httpbin-compatible backend"
            )
        self.gateway = f"bp-e2e-{self.fixture_kind}-" + uuid4().hex[:12]
        self.sync = f"/sync/gateways/{self.gateway}/"
        self.public = f"/open/gateways/{self.gateway}/"
        self._created_gateways = set()

    def create_gateway(self, name):
        result = self.client.expect(
            "POST",
            f"/sync/gateways/{name}/",
            body={
                "description": f"API v2 {self.fixture_kind} regression",
                "is_public": True,
                "maintainers": [os.environ.get("E2E_MAINTAINER", "admin")],
            },
        )
        if name not in self._created_gateways:
            self._created_gateways.add(name)
            self.addCleanup(self.delete_gateway, name)
        self.assertEqual(result["name"], name)
        self.assertIsInstance(result["id"], int)
        return result

    def delete_gateway(self, name):
        if name not in self._created_gateways:
            raise ValueError("Cleanup requires a gateway created by this test")
        self.client.expect(
            "PUT", f"/inner/gateways/{name}/status/", status=204, body={"status": 0}
        )
        self.client.expect("DELETE", f"/inner/gateways/{name}/", status=204)
        self._created_gateways.remove(name)

    def sync_stage(self, gateway, stage):
        return self.client.expect(
            "POST",
            f"/sync/gateways/{gateway}/stages/",
            body={
                "name": stage,
                "description": f"E2E {stage}",
                "backends": [
                    {
                        "name": "default",
                        "config": {
                            "timeout": 30,
                            "loadbalance": "roundrobin",
                            "hosts": [{"host": self.backend, "weight": 100}],
                        },
                    }
                ],
            },
        )

    def sync_resources(self, document, *, gateway=None):
        return self.client.expect(
            "POST",
            f"/sync/gateways/{gateway or self.gateway}/resources/",
            body={"content": json.dumps(document), "delete": True},
        )

    def create_version(self, version, *, gateway=None):
        result = self.client.expect(
            "POST",
            f"/sync/gateways/{gateway or self.gateway}/resource_versions/",
            body={"version": version, "comment": f"E2E version {version}"},
        )
        self.assertEqual(result["version"], version)
        self.assertIsInstance(result["id"], int)
        return result

    def publish(self, version, stages):
        result = self.client.expect(
            "POST",
            self.sync + "resource_versions/release/",
            body={"version": version, "stage_names": stages},
        )
        self.assertEqual(result["version"], version)
        self.assertCountEqual(result["stage_names"], stages)
