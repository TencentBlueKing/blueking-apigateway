"""Exercise the background check without starting Docker."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

L4_ROOT = Path(__file__).resolve().parents[1]
WARN = "2026/12/28 15:27:22 [warn] 48#48: started worker"
ERROR = "2026/12/28 15:27:22 [error] 48#48: *1 "
MISSING_SERVICE = (
    ERROR
    + "[lua] init.lua:891: http_access_phase(): failed to fetch service configuration by id: "
    'fixture-service, client: 127.0.0.1, request: "GET /api/example/prod/echo HTTP/1.1"'
)
EXPECTED_TIMEOUT = (
    ERROR
    + "upstream timed out (110: Connection timed out) while reading response header from upstream, client: 127.0.0.1, "
    'request: "GET /api/smoke/prod/timeout HTTP/1.1", upstream: "http://127.0.0.1:80/delay/2"'
)
EXPECTED_SSM = (
    ERROR
    + "[lua] ssm.lua:80: ssm_do_request(): access_token is invalid, ssm error message: "
    "http://platform:8080/api/v1/auth/access-tokens/verify, request_id: fixture, status: 200, result.code!=0, "
    'response: {"code":1001,"message":"Invalid access_token"}, client: 127.0.0.1, '
    'request: "GET /api/smoke/prod/user_verify HTTP/1.1"'
)

DOCKER = """#!/usr/bin/env bash
case "$1:$*" in
    inspect:*local-apisix-1) printf '%s\n' "${APISIX_STATE:-true 0}" ;;
    inspect:*) echo 'true 0' ;;
    logs:*local-apisix-1)
        cat "$APISIX_LOG" >&2
        exit "${APISIX_LOG_EXIT:-0}"
        ;;
    logs:*local-celery-1)
        echo 'Task test[123] received'
        echo 'Task test[123] succeeded in 0.3s: None'
        ;;
    logs:*) echo 'boot completed' ;;
    exec:*) echo '0' ;;
    *) exit 99 ;;
esac
"""


class TestBackground(unittest.TestCase):
    def check(self, *lines, **overrides):
        with tempfile.TemporaryDirectory() as temp:
            bin_dir = Path(temp)
            docker = bin_dir / "docker"
            docker.write_text(DOCKER)
            docker.chmod(0o700)
            log = bin_dir / "apisix.log"
            log.write_text("".join(f"{line}\n" for line in lines))
            return subprocess.run(
                ["bash", "checks/background.sh", "local"],
                cwd=L4_ROOT,
                env={
                    **os.environ,
                    "PATH": f"{bin_dir}:{os.environ['PATH']}",
                    "APISIX_LOG": str(log),
                    "L4_WAIT_TASKS": "0",
                    **overrides,
                },
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )

    def test_recognizes_expected_requests_and_counts_errors(self):
        proc = self.check(WARN, EXPECTED_TIMEOUT, EXPECTED_SSM)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("expected errors: 2", proc.stdout)

    def test_missing_service_always_fails_without_printing_payload(self):
        proc = self.check(WARN, EXPECTED_TIMEOUT, MISSING_SERVICE)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("missing services: 1", proc.stdout)
        self.assertNotIn("fixture-service", proc.stdout + proc.stderr)

    def test_other_errors_on_known_paths_and_high_severity_fail(self):
        other_errors = (
            EXPECTED_SSM.replace("/prod/user_verify", "/prod/user_verify/other"),
            EXPECTED_SSM.replace("access_token is invalid", "SSM request failed"),
            EXPECTED_SSM.replace("status: 200", "status: 500"),
            EXPECTED_SSM.replace('"code":1001', '"code":500'),
            EXPECTED_TIMEOUT.replace("/delay/2", "/other"),
            EXPECTED_TIMEOUT.replace("[error]", "[crit]"),
            "nginx: [emerg] config contains a private value",
            "2026/12/28 15:27:22 [alert] 48#48: worker exited on signal",
        )
        for line in other_errors:
            with self.subTest(line=line):
                proc = self.check(WARN, line)
                self.assertNotEqual(proc.returncode, 0)
                self.assertNotIn(line, proc.stdout + proc.stderr)

    def test_no_nginx_logs_fails(self):
        for lines in ((), ("starting......",)):
            with self.subTest(lines=lines):
                self.assertNotEqual(self.check(*lines).returncode, 0)

    def test_failed_retrieval_fails_even_after_valid_logs(self):
        proc = self.check(WARN, "private Docker diagnostic", APISIX_LOG_EXIT="1")
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("private Docker diagnostic", proc.stdout + proc.stderr)

    def test_stopped_or_restarted_container_fails(self):
        for state in ("false 0", "true 1"):
            with self.subTest(state=state):
                proc = self.check(WARN, APISIX_STATE=state)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn("apisix stopped or restarted", proc.stderr)


if __name__ == "__main__":
    unittest.main()
