import json
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.no_meta_schema

DASHBOARD_ROOT = Path(__file__).resolve().parents[4]
CONFIG = DASHBOARD_ROOT / "ruff-mcp-permission-display-names.toml"
SERIALIZER_PATHS = [
    "apigateway/apigateway/apis/v2/inner/mcp_permission_serializers.py",
    "apigateway/apigateway/apis/web/mcp_server/permission_export_serializers.py",
]


def check_sample(path, source, config=CONFIG):
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--config",
            str(config),
            "--select=TID251",
            "--stdin-filename",
            path,
            "--output-format=json",
            "-",
        ],
        input=source,
        capture_output=True,
        text=True,
        cwd=DASHBOARD_ROOT,
        check=False,
    )


@pytest.mark.parametrize("path", SERIALIZER_PATHS)
def test_context_display_names_are_allowed(path):
    result = check_sample(
        path,
        "from rest_framework import serializers\n"
        "\n"
        "class OutputSLZ(serializers.Serializer):\n"
        "    def get_applied_by(self, obj):\n"
        '        values = self.context.get("permission_display_names", {}).get(obj["id"], {})\n'
        '        return values.get("applied_by", obj.get("applied_by", ""))\n',
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert json.loads(result.stdout) == []


@pytest.mark.parametrize("path", SERIALIZER_PATHS)
@pytest.mark.parametrize(
    "method",
    ["convert_gateway_maintainers_to_display_names", "convert_applied_by_to_display_name"],
)
@pytest.mark.parametrize("module", ["apigateway.biz.permission", "apigateway.biz.permission.permission"])
@pytest.mark.parametrize("alias", ["ResourcePermissionHandler", "PermissionHandler"])
def test_row_display_name_queries_are_rejected(path, method, module, alias):
    result = check_sample(
        path,
        f"from {module} import ResourcePermissionHandler as {alias}\n"
        "\n"
        "class OutputSLZ:\n"
        "    def get_applied_by(self, obj):\n"
        f"        return {alias}.{method}(obj)\n",
    )
    assert result.returncode == 1, result.stderr or result.stdout
    diagnostics = json.loads(result.stdout)
    assert len(diagnostics) == 1
    assert diagnostics[0]["code"] == "TID251"
    assert method in diagnostics[0]["message"]


def test_scoped_make_target_checks_production_serializers():
    result = subprocess.run(
        ["make", "lint-mcp-permission-display-names"],
        capture_output=True,
        text=True,
        cwd=DASHBOARD_ROOT,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert CONFIG.name in result.stdout
    assert all(path in result.stdout for path in SERIALIZER_PATHS)


def test_lint_check_runs_the_scoped_guard():
    result = subprocess.run(
        ["make", "--dry-run", "lint-check"],
        capture_output=True,
        text=True,
        cwd=DASHBOARD_ROOT,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert CONFIG.name in result.stdout
    assert all(path in result.stdout for path in SERIALIZER_PATHS)


@pytest.mark.parametrize(
    "path",
    ["apigateway/apigateway/apis/v2/inner/serializers.py", "apigateway/apigateway/apis/web/mcp_server/serializers.py"],
)
def test_other_serializers_keep_their_existing_query_entrypoints(path):
    result = check_sample(
        path,
        "from apigateway.biz.permission import ResourcePermissionHandler\n"
        "\n"
        "def get_applied_by(obj):\n"
        "    return ResourcePermissionHandler.convert_applied_by_to_display_name(obj)\n",
        config=DASHBOARD_ROOT / "pyproject.toml",
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert json.loads(result.stdout) == []
