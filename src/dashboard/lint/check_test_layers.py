"""Check Dashboard test placement and explicit layer boundaries."""

import ast
import runpy
import sys
from importlib.util import resolve_name
from pathlib import Path

PACKAGE = Path("apigateway/apigateway")
LAYERS = {"unit", "integration", "acceptance"}
VIEW_HELPERS = {"request_view", "request_to_view", "request_factory"}
# Load only the pure policy module, without importing Django or changing sys.path.
_RULES = runpy.run_path(str(Path(__file__).resolve().parents[1] / PACKAGE / "tests/layer_fixtures.py"))
CLIENT_FIXTURES = _RULES["CLIENT_FIXTURES"]
BLOCKED_FIXTURES = {
    "unit": VIEW_HELPERS | _RULES["UNIT_DB_FIXTURES"],
    "acceptance": VIEW_HELPERS | _RULES["ACCEPTANCE_FACTORIES"],
}
REQUEST_FACTORIES = {"RequestFactory", "AsyncRequestFactory", "APIRequestFactory"}
DJANGO_TEST_HELPERS = {
    "Client",
    "AsyncClient",
    "LiveServerTestCase",
    "SimpleTestCase",
    "*",
    "TestCase",
    "TransactionTestCase",
}
REQUEST_NAMES = {"request", "req", "http_request", "django_request", "drf_request", "wsgi_request"}
IDENTITY_FIELDS = {"app", "user", "gateway", "tenant_id"}


def layer_for(relative_path: Path) -> str | None:
    layer = relative_path.parts[0]
    return layer if len(relative_path.parts) > 1 and layer in LAYERS else None


def imported_names(tree: ast.Module, package: str) -> list[tuple[int, str, str]]:
    """Return the source line, imported object and local name for each import."""
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(
                (node.lineno, alias.name, alias.asname or alias.name.partition(".")[0]) for alias in node.names
            )
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                module = resolve_name("." * node.level + module, package)
            imports.extend((node.lineno, f"{module}.{alias.name}", alias.asname or alias.name) for alias in node.names)
    return imports


def imported_layer(name: str) -> str | None:
    if not name.startswith("apigateway.tests."):
        return None
    layer = name.removeprefix("apigateway.tests.").partition(".")[0]
    return layer if layer in LAYERS else None


def blocked_helper(name: str, layer: str | None) -> bool:
    module, _, member = name.rpartition(".")
    if layer in {"unit", "acceptance"} and module.startswith("apigateway.tests.") and member in VIEW_HELPERS:
        return True
    if (
        layer == "acceptance"
        and module == "apigateway.tests.utils.testing"
        and member in {"APIRequestFactory", "create_request", "*"}
    ):
        return True
    if module == "rest_framework.test":
        return layer == "acceptance" or member not in REQUEST_FACTORIES
    if module.startswith("django.test"):
        return member in DJANGO_TEST_HELPERS or (layer == "acceptance" and member in REQUEST_FACTORIES)
    return False


def dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = dotted_name(node.value)
        if prefix:
            return f"{prefix}.{node.attr}"
    return ""


def resolved_name(node: ast.AST, aliases: dict[str, str]) -> str:
    name = dotted_name(node)
    root, dot, tail = name.partition(".")
    return aliases.get(root, root) + dot + tail


def request_identity_assignment(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and isinstance(node.ctx, ast.Store)
        and node.attr in IDENTITY_FIELDS
        and dotted_name(node.value).rpartition(".")[2] in REQUEST_NAMES
    )


def first_argument(node: ast.Call, keyword: str) -> ast.expr | None:
    if node.args:
        return node.args[0]
    return next((kw.value for kw in node.keywords if kw.arg == keyword), None)


def patch_target(node: ast.Call, aliases: dict[str, str]) -> str:
    patcher = resolved_name(node.func, aliases)
    if patcher not in {
        "unittest.mock.patch",
        "unittest.mock.patch.object",
        "unittest.mock.patch.multiple",
        "unittest.mock.patch.dict",
        "mocker.patch",
        "mocker.patch.object",
        "mocker.patch.multiple",
        "mocker.patch.dict",
        "monkeypatch.setattr",
    }:
        return ""
    keyword = "in_dict" if patcher.endswith(".dict") else "target"
    target = first_argument(node, keyword)
    if isinstance(target, ast.Constant) and isinstance(target.value, str):
        return target.value
    return resolved_name(target, aliases) if target is not None else ""


def internal_patch(name: str) -> bool:
    return name.startswith("apigateway.") and not name.startswith(
        ("apigateway.components.", "apigateway.utils.redis_utils.", "apigateway.tests.")
    )


def acceptance_call_issue(node: ast.Call, aliases: dict[str, str]) -> str | None:
    call = resolved_name(node.func, aliases)
    targets_request = (
        call in {"setattr", "builtins.setattr", "monkeypatch.setattr"}
        and len(node.args) >= 2
        and dotted_name(node.args[0]).rpartition(".")[2] in REQUEST_NAMES
        and isinstance(node.args[1], ast.Constant)
        and isinstance(node.args[1].value, str)
        and node.args[1].value in IDENTITY_FIELDS
    )
    if targets_request or (
        isinstance(node.func, ast.Attribute)
        and node.func.attr in {"force_authenticate", "force_login", "aforce_login"}
    ):
        return "acceptance tests must establish request identity through the client."

    target = patch_target(node, aliases)
    if internal_patch(target):
        return f"acceptance tests cannot patch internal behavior at {target}."
    return None


def node_issue(node: ast.arg | ast.Name | ast.Attribute | ast.Call, layer: str, aliases: dict[str, str]) -> str | None:
    blocked = BLOCKED_FIXTURES[layer]
    fixture = node.arg if isinstance(node, ast.arg) else None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "getfixturevalue":
        arg = first_argument(node, "argname")
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            fixture = arg.value
            blocked = blocked | CLIENT_FIXTURES
    if fixture in blocked:
        return f"{layer} tests cannot take the {fixture} fixture."
    if isinstance(node, ast.Name) and node.id in VIEW_HELPERS:
        return f"{layer} tests cannot use {node.id}."
    if layer == "acceptance" and request_identity_assignment(node):
        return "acceptance tests must establish request identity through the client."
    if isinstance(node, ast.Attribute) and blocked_helper(name := resolved_name(node, aliases), layer):
        return f"{layer} tests cannot use {name}."
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "as_view":
        return f"{layer} tests cannot call as_view()."
    return acceptance_call_issue(node, aliases) if layer == "acceptance" and isinstance(node, ast.Call) else None


def check_file(path: Path, root: Path) -> list[tuple[int, str]]:
    relative_path = path.relative_to(root)
    layer = layer_for(relative_path)
    if layer is None and (path.match("test_*.py") or path.match("*_test.py")):
        return [(1, "Place the test in unit/, integration/, or acceptance/.")]

    tree = ast.parse(path.read_bytes(), filename=str(path))
    package = ".".join(("apigateway", "tests", *relative_path.parent.parts))
    imports = imported_names(tree, package)
    issues = []
    for line, name, _ in imports:
        dependency = imported_layer(name)
        if dependency and dependency != layer:
            issues.append((line, f"Cannot import {name} across test layers. Move shared helpers to tests/utils/."))
        if layer in {"unit", "acceptance"} and blocked_helper(name, layer):
            issues.append((line, f"{layer} tests cannot import {name}."))

    if layer in {"unit", "acceptance"}:
        aliases = {local: name for _, name, local in imports if not name.startswith(f"{local}.")}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                node.name.startswith("test_")
                or any(
                    resolved_name(decorator.func if isinstance(decorator, ast.Call) else decorator, aliases)
                    == "pytest.fixture"
                    for decorator in node.decorator_list
                )
            ):
                issues.extend(
                    (arg.lineno, f"{layer} tests cannot take the {arg.arg} fixture.")
                    for arg in node.args.args + node.args.kwonlyargs
                    if arg.arg in CLIENT_FIXTURES
                )
            if not isinstance(node, (ast.arg, ast.Name, ast.Attribute, ast.Call)):
                continue
            issue = node_issue(node, layer, aliases)
            if issue:
                issues.append((node.lineno, issue))
    return sorted(set(issues))


def main() -> int:
    failed = False
    # EE is versioned here. External editions (linked or copied) are checked
    # through tests/ only when editionctl activates them.
    seen = set()
    for root in (PACKAGE / "tests", PACKAGE / "editions/ee/tests"):
        for path in sorted(root.rglob("*.py")):
            source = path.resolve()
            if source in seen:
                continue
            seen.add(source)
            for line, issue in check_file(path, root):
                print(f"{path}:{line}: {issue}")
                failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
