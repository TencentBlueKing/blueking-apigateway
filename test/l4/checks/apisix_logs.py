"""Verify APISIX stderr from bootstrap through the end of an L4 run."""

import json
import re
import sys

LEVEL = re.compile(r"^(?:(?:\d{4}/\d\d/\d\d \d\d:\d\d:\d\d|nginx:) )?\[(\w+)\] (.*)$")
NGINX_CONTEXT = re.compile(r"^\d+#\d+: (?:\*\d+ )?")
REQUEST = re.compile(r', request: "([A-Z]+) ([^ ?"\s]+)(?:\?[^ "\s]*)? HTTP/[0-9.]+"')

# These negative cases intentionally produce errors. Match the method, URI and
# specific failure together so unrelated errors on the same routes still fail.
SSM_PATHS = {
    ("GET", "/api/smoke/prod/user_verify"),
    ("GET", "/api/httpbin/prod/get"),
    ("POST", "/api/httpbin/prod/post"),
    ("GET", "/api/oauth2-app/prod/ats_apikey"),
    ("GET", "/api/oauth2-app/prod/ats_bearer"),
}
SSM_INVALID = re.compile(
    r"\[lua\] ssm\.lua:\d+: ssm_do_request\(\): access_token is invalid, "
    r"ssm error message: http://platform:8080/api/v1/auth/access-tokens/verify, request_id: [\w-]+, "
    r"status: 200, result\.code!=0, response: (\{.*\})"
)
UNKNOWN_BACKEND = re.compile(
    r"\[lua\] (?:"
    r"resolver\.lua:\d+: parse_domain\(\): failed to parse domain: unknownbackend, error: failed to query the DNS server: .+"
    r"|upstream\.lua:\d+: parse_domain_for_nodes\(\): dns resolver domain: unknownbackend error: failed to query the DNS server: .+"
    r'|upstream\.lua:\d+: parse_domain_for_nodes\(\): parse domain for nodes: \[\{[^{}]*"host":"unknownbackend"[^{}]*\}\] error: no valid ip found'
    r"|init\.lua:\d+: handle_upstream\(\): failed to get resolved route: no valid ip found"
    r")"
)
VALIDATION = re.compile(
    r"\[lua\] request-validation\.lua:\d+: phase_func\(\): req schema validation failed"
    r'(?:: property "count" validation failed: wrong type: expected integer, got string'
    r'|property "x-e2e-validation" is required)'
)


def is_expected_error(detail):
    message, _, context = NGINX_CONTEXT.sub("", detail, count=1).partition(", client: ")
    match = REQUEST.search(context)
    if not match:
        return False
    request = match.groups()

    if request in SSM_PATHS and (ssm := SSM_INVALID.fullmatch(message)):
        try:
            return json.loads(ssm[1]) == {
                "code": 1001,
                "message": "Invalid access_token",
            }
        except json.JSONDecodeError:
            return False
    if request == ("GET", "/api/smoke/prod/unknownbackend"):
        return bool(UNKNOWN_BACKEND.fullmatch(message))
    if request == ("GET", "/api/httpbin/prod/get"):
        return bool(
            re.fullmatch(
                r"\[lua\] errorx\.lua:\d+: phase_func\(\): plugin exited with error\. "
                r"plugin_name: bk-break-recursive-call, error: \{.*\}",
                message,
            )
            and '"code_name":"RECURSIVE_REQUEST_DETECTED"' in message
            and '"status":508' in message
        )
    if request == ("POST", "/api/plugin-e2e/prod/validate"):
        return bool(VALIDATION.fullmatch(message))
    if request == ("POST", "/api/smoke/prod/post"):
        return bool(
            re.fullmatch(r"client intended to send too large body: \d+ bytes", message)
        )
    if request == ("GET", "/api/smoke/prod/timeout"):
        return (
            message
            == "upstream timed out (110: Connection timed out) while reading response header from upstream"
            and bool(re.search(r', upstream: "http://[0-9.]+:\d+/delay/2"', context))
        )
    return False


def check(lines):
    entries = expected = unexpected = missing_services = 0
    for line in lines:
        match = LEVEL.match(line)
        if not match:
            continue
        entries += 1
        level, detail = match.groups()
        if level not in {"error", "crit", "alert", "emerg"}:
            continue
        message = detail.split(", client: ", 1)[0]
        if "failed to fetch service configuration by id:" in message:
            missing_services += 1
            unexpected += 1
        elif level == "error" and is_expected_error(detail):
            expected += 1
        else:
            unexpected += 1
    print(
        f"APISIX log entries: {entries}, expected errors: {expected}, "
        f"unexpected errors: {unexpected}, missing services: {missing_services}"
    )
    return 0 if entries and not unexpected else 1


if __name__ == "__main__":
    sys.exit(check(sys.stdin))
