"""Check explicit uses of the gateway synchronization permission exception."""

import ast
import sys
from pathlib import Path

PACKAGE = Path("apigateway/apigateway")
FLAG = "allow_gateway_not_exist"
SYNC_VIEWS = {
    PACKAGE / "apis/open/gateway/views.py",
    PACKAGE / "apis/v2/sync/views.py",
}
EXCLUDED_DIRS = {"tests", "migrations", "__pycache__"}


def is_true(value: ast.expr | None) -> bool:
    return isinstance(value, ast.Constant) and value.value is True


def is_flag_target(target: ast.expr) -> bool:
    if isinstance(target, ast.Name):
        return target.id == FLAG
    return isinstance(target, ast.Attribute) and target.attr == FLAG


def enables_flag(node: ast.AST) -> bool:
    if isinstance(node, ast.Assign):
        return is_true(node.value) and any(is_flag_target(target) for target in node.targets)
    if isinstance(node, ast.AnnAssign):
        return is_true(node.value) and is_flag_target(node.target)
    if not isinstance(node, ast.Call):
        return False
    if isinstance(node.func, ast.Attribute) and node.func.attr == "as_view":
        return any(keyword.arg == FLAG and is_true(keyword.value) for keyword in node.keywords)
    return (
        isinstance(node.func, ast.Name)
        and node.func.id == "setattr"
        and len(node.args) == 3
        and isinstance(node.args[1], ast.Constant)
        and node.args[1].value == FLAG
        and is_true(node.args[2])
    )


def check_file(path: Path) -> list[int]:
    tree = ast.parse(path.read_bytes(), filename=str(path))
    allowed_nodes: set[ast.AST] = set()
    if path in SYNC_VIEWS:
        for definition in tree.body:
            if isinstance(definition, ast.ClassDef) and definition.name == "GatewaySyncApi":
                for statement in definition.body:
                    allowed_nodes.update(ast.walk(statement))

    return sorted(
        {
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.Call))
            and node not in allowed_nodes
            and enables_flag(node)
        }
    )


def main() -> int:
    failed = False
    for directory, subdirs, files in PACKAGE.walk():
        subdirs[:] = sorted(set(subdirs) - EXCLUDED_DIRS)
        for filename in sorted(files):
            if Path(filename).suffix != ".py":
                continue
            path = directory / filename
            for line in check_file(path):
                print(f"{path}:{line}: Only GatewaySyncApi in the two approved sync views may enable {FLAG}.")
                failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
