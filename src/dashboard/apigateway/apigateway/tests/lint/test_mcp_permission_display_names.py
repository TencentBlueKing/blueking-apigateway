import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.no_meta_schema

DASHBOARD_ROOT = Path(__file__).resolve().parents[4]
RULE_DIR = DASHBOARD_ROOT / "lint/ruff/scoped"
CONFIG = RULE_DIR / "mcp-permission-display-names.toml"
GUARD = runpy.run_path(str(RULE_DIR / "check_mcp_permission_display_names.py"))
SERIALIZERS = GUARD["SERIALIZERS"]
SERIALIZER_PATHS = list(SERIALIZERS)


def check_sample(path, source, config=CONFIG):
    if config == CONFIG:
        source = GUARD["get_scoped_source"](path, source)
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
        f"class {SERIALIZERS[path]}(serializers.Serializer):\n"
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
        f"class {SERIALIZERS[path]}:\n"
        "    def get_applied_by(self, obj):\n"
        f"        return {alias}.{method}(obj)\n",
    )
    assert result.returncode == 1, result.stderr or result.stdout
    diagnostics = json.loads(result.stdout)
    assert len(diagnostics) == 1
    assert diagnostics[0]["code"] == "TID251"
    assert method in diagnostics[0]["message"]


@pytest.mark.parametrize("path", SERIALIZER_PATHS)
def test_other_classes_in_the_same_file_keep_existing_queries(path):
    result = check_sample(
        path,
        "from apigateway.biz.permission import ResourcePermissionHandler\n"
        "\n"
        "class ExistingOutputSLZ:\n"
        "    def get_applied_by(self, obj):\n"
        "        return ResourcePermissionHandler.convert_applied_by_to_display_name(obj)\n"
        "\n"
        f"class {SERIALIZERS[path]}:\n"
        "    def get_applied_by(self, obj):\n"
        '        return obj["applied_by"]\n',
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert json.loads(result.stdout) == []


@pytest.mark.parametrize("path", SERIALIZER_PATHS)
def test_guard_keeps_original_diagnostic_line_numbers(path):
    result = check_sample(
        path,
        "from apigateway.biz.permission import ResourcePermissionHandler\n"
        "\n"
        "class ExistingOutputSLZ:\n"
        "    pass\n"
        "\n"
        f"class {SERIALIZERS[path]}:\n"
        "    def get_applied_by(self, obj):\n"
        "        return ResourcePermissionHandler.convert_applied_by_to_display_name(obj)\n",
    )
    assert result.returncode == 1, result.stderr or result.stdout
    diagnostics = json.loads(result.stdout)
    assert len(diagnostics) == 1
    assert diagnostics[0]["location"]["row"] == 8


@pytest.mark.parametrize("path", SERIALIZER_PATHS)
def test_guard_fails_when_the_target_class_is_missing(path):
    with pytest.raises(ValueError, match="Missing batch-prepared serializer"):
        GUARD["get_scoped_source"](path, "class ExistingOutputSLZ: pass\n")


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
    assert "lint/ruff/scoped/check_mcp_permission_display_names.py" in result.stdout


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
