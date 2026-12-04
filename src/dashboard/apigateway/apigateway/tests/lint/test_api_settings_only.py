import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.no_meta_schema

DASHBOARD_ROOT = Path(__file__).resolve().parents[4]
API_ROOT = "apigateway/apigateway/apis"
GLOBAL_RULES = Path("lint/ruff/global")
PUBLISH_LOCK_RULE = GLOBAL_RULES / "stage-publish-lock.toml"
GLOBAL_RUNNER = GLOBAL_RULES.parent / "check_global.sh"


@pytest.mark.parametrize(
    "path, source, expected_codes",
    [
        (f"{API_ROOT}/v2/open/views.py", "from django.conf import settings\n\nVALUE = settings.DEBUG\n", []),
        (f"{API_ROOT}/__init__.py", 'import os\n\nVALUE = os.getenv("DEBUG")\n', ["TID251"]),
        (f"{API_ROOT}/web/views.py", 'import os\n\nVALUE = os.environ["DEBUG"]\n', ["TID251"]),
        (f"{API_ROOT}/open/views.py", 'import os as system\n\nVALUE = system.getenv("DEBUG")\n', ["TID251"]),
        (f"{API_ROOT}/v2/inner/views.py", 'import os as system\n\nVALUE = system.environ.get("DEBUG")\n', ["TID251"]),
        (
            f"{API_ROOT}/v2/sync/views.py",
            'from os import getenv as read_env\n\nVALUE = read_env("DEBUG")\n',
            ["TID251"],
        ),
        (f"{API_ROOT}/v2/open/views.py", 'from os import environ as env\n\nVALUE = env.get("DEBUG")\n', ["TID251"]),
        ("apigateway/apigateway/conf/default.py", 'import os\n\nVALUE = os.getenv("DEBUG")\n', []),
        ("apigateway/apigateway/conf/default.py", 'import os\n\nVALUE = os.environ.get("DEBUG")\n', []),
        ("apigateway/apigateway/biz/example.py", 'import os\n\nVALUE = os.getenv("DEBUG")\n', []),
        ("apigateway/apigateway/tests/example.py", 'import os\n\nVALUE = os.environ.get("DEBUG")\n', []),
    ],
)
def test_ruff_api_environment_reads(path, source, expected_codes):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--config=pyproject.toml",
            "--force-exclude",
            "--output-format=json",
            "--stdin-filename",
            path,
            "-",
        ],
        input=source,
        cwd=DASHBOARD_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == (1 if expected_codes else 0), result.stderr
    assert [error["code"] for error in json.loads(result.stdout)] == expected_codes


@pytest.mark.parametrize(
    "path",
    [
        f"{API_ROOT}/web/release/views.py",
        "apigateway/apigateway/biz/release/release_handler.py",
        "apigateway/apigateway/apps/gateway/management/commands/recover_stage_publish.py",
        "apigateway/apigateway/utils/stage_publish_lock.py",
    ],
)
@pytest.mark.parametrize("suppressed", [False, True])
def test_ruff_publish_lock_guard_applies_to_every_layer(path, suppressed):
    source = "from django.conf import settings\n\nVALUE = settings.REDIS_PUBLISH_LOCK_RETRY_GET_TIMES"
    if suppressed:
        source += "  # noqa: TID251"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            f"--config={PUBLISH_LOCK_RULE}",
            "--force-exclude",
            "--output-format=json",
            "--stdin-filename",
            path,
            "-",
        ],
        input=source + "\n",
        cwd=DASHBOARD_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == (0 if suppressed else 1), result.stderr
    assert [error["code"] for error in json.loads(result.stdout)] == ([] if suppressed else ["TID251"])


@pytest.mark.parametrize(
    "module, source, allowed",
    [
        ("apis", "from django.conf import settings\n\nVALUE = settings.DEBUG\n", True),
        ("apis", "from apigateway.conf import default\n\nVALUE = default.VALUE\n", True),
        ("apis", 'from apigateway.common.env import Env\n\nVALUE = Env().bool("DEBUG")\n', False),
        ("apis", 'import environ\n\nVALUE = environ.Env().bool("DEBUG")\n', False),
        ("conf", 'from apigateway.common.env import Env\n\nVALUE = Env().bool("DEBUG")\n', True),
        ("conf", 'import environ\n\nVALUE = environ.Env().bool("DEBUG")\n', True),
    ],
)
def test_import_linter_api_settings_contract(tmp_path, module, source, allowed):
    package = tmp_path / "apigateway"
    for name in ("", "apis", "conf", "common"):
        directory = package / name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "__init__.py").touch()
    (package / "common/env.py").write_text("from environ import Env\n")
    (package / "conf/default.py").write_text('from apigateway.common.env import Env\n\nVALUE = Env().bool("DEBUG")\n')
    (package / module / "sample.py").write_text(source)
    shutil.copyfile(DASHBOARD_ROOT / "pyproject.toml", tmp_path / "pyproject.toml")
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from importlinter.cli import lint_imports_command; lint_imports_command()",
            "--config=pyproject.toml",
            "--contract=api-settings-only",
            "--no-cache",
        ],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == (0 if allowed else 1), result.stdout + result.stderr
    assert ("KEPT" if allowed else "BROKEN") in result.stdout


def test_make_lint_check_rejects_api_environment_reads(tmp_path):
    for filename in ("Makefile", "pyproject.toml"):
        shutil.copyfile(DASHBOARD_ROOT / filename, tmp_path / filename)
    api_path = tmp_path / API_ROOT / "v2/open/views.py"
    api_path.parent.mkdir(parents=True)
    api_path.write_text('import os\n\nVALUE = os.getenv("DEBUG")\n')
    result = subprocess.run(
        ["make", "lint-check"],
        cwd=tmp_path,
        env={**os.environ, "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0, result.stdout + result.stderr
    assert "TID251" in result.stdout
    assert "os.getenv" in result.stdout
    assert "ruff check fail" in result.stdout


@pytest.fixture
def global_ruff_workspace(tmp_path):
    for filename in ("Makefile", "pyproject.toml", GLOBAL_RUNNER, PUBLISH_LOCK_RULE):
        target = tmp_path / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DASHBOARD_ROOT / filename, target)
    return tmp_path


def test_make_lint_check_rejects_business_publish_lock_setting_reads(global_ruff_workspace):
    tmp_path = global_ruff_workspace
    shutil.copyfile(DASHBOARD_ROOT / "lint/check.sh", tmp_path / "lint/check.sh")
    source_path = tmp_path / "apigateway/apigateway/biz/release/release_handler.py"
    source_path.parent.mkdir(parents=True)
    source_path.write_text("from django.conf import settings\n\nVALUE = settings.REDIS_PUBLISH_LOCK_RETRY_GET_TIMES\n")
    result = subprocess.run(
        ["make", "lint-check"],
        cwd=tmp_path,
        env={**os.environ, "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0, result.stdout + result.stderr
    assert "TID251" in result.stdout
    assert "REDIS_PUBLISH_LOCK_RETRY_GET_TIMES" in result.stdout
    assert str(PUBLISH_LOCK_RULE) in result.stdout


@pytest.mark.parametrize(
    "target, expected_exit",
    [
        (".", 1),
        ("changed.py", 1),
        ("clean.py", 0),
    ],
)
def test_global_ruff_runner_discovers_new_rules_and_respects_targets(global_ruff_workspace, target, expected_exit):
    tmp_path = global_ruff_workspace
    new_rule = GLOBAL_RULES / "zz-no-sleep.toml"
    (tmp_path / new_rule).write_text(
        """
extend = "../../../pyproject.toml"

[lint]
select = ["TID251"]
per-file-ignores = {}

[lint.flake8-tidy-imports.banned-api]
"time.sleep".msg = "Use the project scheduler."
""".lstrip()
    )
    (tmp_path / "changed.py").write_text("import time\n\ntime.sleep(1)\n")
    (tmp_path / "clean.py").write_text("VALUE = 1\n")

    result = subprocess.run(
        ["sh", GLOBAL_RUNNER, target],
        cwd=tmp_path,
        env={**os.environ, "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == expected_exit, result.stdout + result.stderr
    assert str(new_rule) in result.stdout
    assert ("Use the project scheduler." in result.stdout) is bool(expected_exit)
