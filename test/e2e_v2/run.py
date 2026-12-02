"""Run deployed regressions and audit executed API v2 registrations."""

import argparse
import json
import os
import re
import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import OpenerDirector, Request

HTTP_OPERATIONS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}


class RegistrationAudit:
    def __init__(self, base_url):
        try:
            import yaml
        except ImportError:
            raise RuntimeError(
                "The registration audit requires PyYAML from the Dashboard runtime"
            ) from None
        self.target = urlsplit(base_url)
        if self.target.scheme not in {"http", "https"} or not self.target.netloc:
            raise ValueError("E2E_GATEWAY_BASE_URL must be an HTTP(S) gateway URL")
        self.origin = (self.target.scheme, self.target.netloc.lower())
        self.prefix = self.target.path.rstrip("/")
        source = (
            Path(__file__).resolve().parents[2]
            / "src/dashboard/apigateway/apigateway/data/apigw-definitions/bk-apigateway-resources.yaml"
        )
        definitions = yaml.safe_load(source.read_text())["paths"]
        self.routes = []
        for path, operations in definitions.items():
            if not path.startswith("/api/v2/"):
                continue
            shape = "".join(
                r"[^/]+" if part.startswith("{") else re.escape(part)
                for part in re.split(r"(\{[^}]+\})", path.rstrip("/"))
            )
            for method in HTTP_OPERATIONS & operations.keys():
                operation = operations[method]
                self.routes.append(
                    (method.upper(), re.compile(shape), operation["operationId"], path)
                )
        self.routes.sort(key=lambda row: (row[3].count("{"), -len(row[3])))
        self.history = {}

    def record(self, method, url, status):
        target = urlsplit(url)
        if (target.scheme, target.netloc.lower()) != self.origin:
            return
        if not target.path.startswith(self.prefix + "/api/v2/"):
            return
        path = target.path[len(self.prefix) :].rstrip("/")
        for route_method, shape, operation, _ in self.routes:
            if route_method == method and shape.fullmatch(path):
                self.history.setdefault(operation, set()).add(status)
                return

    def report(self):
        return {
            "registered": len(self.routes),
            "executed": [
                {
                    "operation_id": operation,
                    "method": method,
                    "path": path,
                    "statuses": sorted(self.history[operation]),
                }
                for method, _, operation, path in self.routes
                if operation in self.history
            ],
            "unexecuted": sorted({row[2] for row in self.routes} - self.history.keys()),
        }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modules", nargs="*", help="Optional e2e_v2 module names")
    parser.add_argument("--report", type=Path, help="Write the sanitized JSON audit")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    audit = RegistrationAudit(os.environ["E2E_GATEWAY_BASE_URL"])
    test_root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(test_root))
    loader = unittest.TestLoader()
    if args.modules:
        suite = loader.loadTestsFromNames(args.modules)
    else:
        suite = loader.discover(
            str(test_root / "e2e_v2"), pattern="test_*.py", top_level_dir=str(test_root)
        )
    original_open = OpenerDirector.open

    def traced_open(opener, request, *open_args, **open_kwargs):
        if isinstance(request, Request):
            method, url = request.get_method(), request.full_url
        else:
            method, url = "GET", request
        try:
            response = original_open(opener, request, *open_args, **open_kwargs)
        except HTTPError as error:
            audit.record(method, url, error.code)
            raise
        audit.record(method, url, response.status)
        return response

    OpenerDirector.open = traced_open
    result = None
    try:
        result = unittest.TextTestRunner(verbosity=2 if args.verbose else 1).run(suite)
    finally:
        OpenerDirector.open = original_open
        report = audit.report()
        if result is not None:
            report["tests"] = {
                "executed": result.testsRun,
                "failed": len(result.failures),
                "errors": len(result.errors),
                "skipped": len(result.skipped),
            }
        if args.report:
            args.report.write_text(json.dumps(report, indent=2) + "\n")
        print(
            f"Executed {len(report['executed'])}/{report['registered']} API v2 registrations"
        )
        if report["unexecuted"]:
            print("Unexecuted operation IDs: " + ", ".join(report["unexecuted"]))
    complete = bool(args.modules) or (not report["unexecuted"] and not result.skipped)
    return 0 if result.wasSuccessful() and complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
