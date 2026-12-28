import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.no_meta_schema

DASHBOARD_ROOT = Path(__file__).resolve().parents[5]
PACKAGE = "apigateway/apigateway"
SYNC_VIEWS = ["apis/open/gateway/views.py", "apis/v2/sync/views.py"]
LEGACY_IMPORT = "from apigateway.utils.responses import V1OKJsonResponse as Legacy\n"
ENABLE_FLAG = "allow_gateway_not_exist = True\n"


@pytest.fixture
def dashboard(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    shutil.copyfile(DASHBOARD_ROOT.parents[1] / ".gitignore", tmp_path / ".gitignore")
    dashboard = tmp_path / "src/dashboard"
    dashboard.mkdir(parents=True)
    shutil.copyfile(DASHBOARD_ROOT / "pyproject.toml", dashboard / "pyproject.toml")
    shutil.copytree(DASHBOARD_ROOT / "lint/ruff", dashboard / "lint/ruff")
    for filename in ("check.sh", "check_gateway_not_exist.py", "check_test_layers.py"):
        path = Path("lint") / filename
        shutil.copyfile(DASHBOARD_ROOT / path, dashboard / path)
    rules = Path(PACKAGE) / "tests/layer_fixtures.py"
    (dashboard / rules.parent).mkdir(parents=True)
    shutil.copyfile(DASHBOARD_ROOT / rules, dashboard / rules)
    return dashboard


def run_guard(dashboard, path, source):
    file = dashboard / PACKAGE / path
    file.parent.mkdir(parents=True, exist_ok=True)
    parent = file.parent
    while parent != dashboard / "apigateway":
        (parent / "__init__.py").touch()
        parent = parent.parent
    file.write_text(source)
    return subprocess.run(
        ["sh", "lint/check.sh", "."],
        cwd=dashboard,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    ("path", "source"),
    [
        ("apis/web/probe.py", LEGACY_IMPORT + "class Response(Legacy): pass\n"),
        (
            "apis/v2/probe.py",
            "import apigateway.utils.responses as responses\ncallback = responses.V1FailJsonResponse\n",
        ),
        ("apis/web/probe.py", "from ...utils.responses import V1FailJsonResponse  # noqa: TID251\n"),
        ("editions/te/apis/web/probe.py", LEGACY_IMPORT),
        ("editions/ee/apis/v2/probe.py", LEGACY_IMPORT),
    ],
)
def test_modern_api_rejects_legacy_response(dashboard, path, source):
    result = run_guard(dashboard, path, source)
    assert result.returncode != 0
    assert "TID251" in result.stdout, result.stderr or result.stdout
    assert path in result.stdout


@pytest.mark.parametrize(
    ("path", "source"),
    [
        ("apis/web/probe.py", ENABLE_FLAG),
        ("apis/web/probe.py", "allow_gateway_not_exist: bool = True\n"),
        ("apis/web/probe.py", "view.allow_gateway_not_exist = True\n"),
        ("apis/web/probe.py", 'setattr(view, "allow_gateway_not_exist", True)\n'),
        ("apis/web/probe.py", "View.as_view(allow_gateway_not_exist=True)\n"),
        ("editions/te/apis/v2/sync/views.py", "class GatewaySyncApi:\n    " + ENABLE_FLAG),
        *((path, "class OtherApi:\n    " + ENABLE_FLAG) for path in SYNC_VIEWS),
        *((path, ENABLE_FLAG) for path in SYNC_VIEWS),
    ],
)
def test_flag_is_rejected_outside_the_approved_class(dashboard, path, source):
    result = run_guard(dashboard, path, source)
    assert result.returncode != 0
    assert f"{path}:" in result.stdout, result.stderr or result.stdout
    assert "Only GatewaySyncApi" in result.stdout


@pytest.mark.parametrize(
    ("path", "source"),
    [
        ("apis/open/probe.py", LEGACY_IMPORT),
        ("apis/web/probe.py", "from apigateway.utils.responses import OKJsonResponse\n"),
        ("apis/web/probe.py", 'allowed = getattr(view, "allow_gateway_not_exist", False)\n'),
        ("apis/web/probe.py", "allow_gateway_not_exist = False\n"),
        ("tests/apis/web/probe.py", LEGACY_IMPORT + ENABLE_FLAG),
        ("editions/te/tests/apis/v2/probe.py", LEGACY_IMPORT + ENABLE_FLAG),
        ("apis/v2/migrations/probe.py", LEGACY_IMPORT + ENABLE_FLAG),
        *((path, "class GatewaySyncApi:\n    " + ENABLE_FLAG) for path in SYNC_VIEWS),
    ],
)
def test_valid_and_out_of_scope_code_passes(dashboard, path, source):
    result = run_guard(dashboard, path, source)
    assert result.returncode == 0, result.stderr or result.stdout


@pytest.mark.parametrize("target", ["lint", "lint-check"])
def test_make_runs_shared_checks(target):
    result = subprocess.run(
        ["make", "--dry-run", target],
        cwd=DASHBOARD_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
    assert "sh lint/check.sh ." in result.stdout
