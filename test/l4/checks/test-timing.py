"""Run with .build/venv/bin/python after ./run.sh prepare fast, from test/l4."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml


def services(mode):
    args = ["docker", "compose", "-f", "compose.yaml"]
    for overlay in ["full", "frontend-mcp"] + (["fast"] if mode == "fast" else []):
        args += ["-f", f"overlays/{overlay}.yaml"]
    data = subprocess.check_output([*args, "config", "--format", "json"])
    return json.loads(data)["services"]


def mount(service, target):
    return next(
        (Path(v["source"]) for v in service["volumes"] if v["target"] == target), None
    )


class OperatorTimingTest(unittest.TestCase):
    def test_checked_logs_are_local_to_each_container(self):
        for mode in ("full", "fast"):
            stack = services(mode)
            for service in ("apisix", "celery", "operator", "core-api"):
                with self.subTest(mode=mode, service=service):
                    self.assertEqual(
                        stack[service].get("logging", {}).get("driver"), "local"
                    )

    def test_fast_rejects_a_changed_timer_with_the_same_prefix(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "src").symlink_to(Path("../../src").resolve())
            work = root / "test/l4"
            (work / "config").mkdir(parents=True)
            (work / ".build").mkdir()
            config = Path("config/operator.yaml").read_text()
            (work / "config/operator.yaml").write_text(
                config.replace("timeout: 2m", "timeout: 2m30s")
            )
            result = subprocess.run(
                [
                    sys.executable,
                    Path("prepare/fast.py").resolve(),
                    services("fast")["apisix"]["image"],
                    "test",
                ],
                cwd=work,
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Unexpected timer definition", result.stderr)
            self.assertFalse((work / ".build/fast/ready").exists())

    def test_deletion_outlasts_router_rebuild(self):
        router = "/usr/local/apisix/apisix/http/router/radixtree_uri_with_parameter.lua"
        for mode, interval, rebuild in (("full", "16s", 15), ("fast", "2s", 1)):
            with self.subTest(mode=mode):
                stack = services(mode)
                config = yaml.safe_load(
                    mount(stack["operator"], "/app/config.yaml").read_text()
                )
                self.assertEqual(config["operator"]["etcdDelInterval"], interval)
                window = "5s" if mode == "full" else "250ms"
                self.assertEqual(
                    config["operator"]["agentEventsWaitingTimeWindow"], window
                )
                self.assertEqual(config["operator"]["agentCommitTimeWindow"], window)
                probe = config["eventReporter"]["versionProbe"]
                apisix = stack["apisix"]
                override = mount(apisix, router)
                if mode == "full":
                    self.assertIsNone(override)
                    source = subprocess.check_output(
                        [
                            "docker",
                            "run",
                            "--rm",
                            "--network",
                            "none",
                            "--entrypoint",
                            "cat",
                            apisix["image"],
                            router,
                        ],
                        text=True,
                    )
                    self.assertIn(f"random_interval = random(5, {rebuild})", source)
                    self.assertEqual(
                        probe["retry"], {"count": 60, "interval": "1000ms"}
                    )
                    self.assertEqual(probe["waitTime"], "15s")
                    self.assertEqual(probe["timeout"], "2m")
                else:
                    self.assertIn(
                        f"random_interval = {rebuild}\n", override.read_text()
                    )
                    self.assertEqual(probe["retry"], {"count": 8, "interval": "500ms"})
                    self.assertEqual(probe["waitTime"], "250ms")
                    self.assertEqual(probe["timeout"], "45s")

                self.assertEqual(config["operator"]["etcdPutInterval"], "100ms")


if __name__ == "__main__":
    unittest.main()
