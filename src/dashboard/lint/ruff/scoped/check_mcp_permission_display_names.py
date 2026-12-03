"""Run the Ruff display-name guard on batch-prepared serializer classes."""

import ast
import subprocess
import sys
from pathlib import Path

RULE_DIR = Path(__file__).resolve().parent
DASHBOARD_ROOT = RULE_DIR.parents[2]
CONFIG = RULE_DIR / "mcp-permission-display-names.toml"
SERIALIZERS = {
    "apigateway/apigateway/apis/v2/inner/serializers.py": "MCPServerAppPermissionRecordBaseSLZ",
    "apigateway/apigateway/apis/web/mcp_server/serializers.py": "GatewayMCPServerAppPermissionExportOutputSLZ",
}


def get_scoped_source(path: str, source: str) -> str:
    """Keep module imports and the target class at their original line numbers."""
    tree = ast.parse(source, filename=path)
    class_name = SERIALIZERS[path]
    target = next((node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name), None)
    if target is None:
        raise ValueError(f"Missing batch-prepared serializer: {path}:{class_name}")

    lines = source.splitlines(keepends=True)
    scoped_lines = ["\n"] * len(lines)
    for node in tree.body:
        if node is target or isinstance(node, (ast.Import, ast.ImportFrom)):
            scoped_lines[node.lineno - 1 : node.end_lineno] = lines[node.lineno - 1 : node.end_lineno]
    return "".join(scoped_lines)


def main() -> int:
    exit_code = 0
    for path, class_name in SERIALIZERS.items():
        source = get_scoped_source(path, (DASHBOARD_ROOT / path).read_text())
        print(f"Checking {path}:{class_name} with {CONFIG.name}", flush=True)
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--config",
                str(CONFIG),
                "--force-exclude",
                "--stdin-filename",
                path,
                "-",
            ],
            input=source,
            text=True,
            cwd=DASHBOARD_ROOT,
            check=False,
        )
        exit_code = max(exit_code, result.returncode)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
