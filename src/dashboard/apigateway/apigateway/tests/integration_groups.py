"""Opt-in pytest plugin for the Dashboard L2 target.

pytest-django chooses databases from the entire collection in each xdist worker.
Partition before database setup, leaving pytest-django in charge of isolation.
"""

import json
import os
import shlex
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from django.test import TransactionTestCase
from pytest_django.fixtures import validate_django_db


def group_for(item):
    if item.get_closest_marker("migration"):
        return "migration"
    # Django TestCase uses the class attribute even when the module has a marker.
    if item.cls and issubclass(item.cls, TransactionTestCase):
        aliases = item.cls.databases
    elif marker := item.get_closest_marker("django_db"):
        _, _, aliases, _, _ = validate_django_db(marker)
    else:
        aliases = None
    if aliases == "__all__" or (aliases and set(aliases) - {"default"}):
        return "multi"
    return "ordinary"


def check_partitions(parts):
    expected = Counter(parts[0][0])
    selected = Counter()
    for collected, group in parts:
        if Counter(collected) != expected:
            raise pytest.UsageError("L2 groups collected different test IDs")
        selected.update(group)
    if selected != expected:
        raise pytest.UsageError("L2 groups omitted or duplicated test IDs")
    return selected


def pytest_addoption(parser):
    parser.addoption("--integration-partition", type=Path, help="Internal L2 group manifest")


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_collection_modifyitems(config, items):
    # Run after migration marking and pytest's own selection and ordering hooks.
    yield
    manifest = config.option.integration_partition
    if manifest is None:
        return
    selected, deselected = [], []
    for item in items:
        if group_for(item) == manifest.name:
            selected.append(item)
        else:
            deselected.append(item)
    if getattr(config, "workerinput", {}).get("workerid", "gw0") == "gw0":
        # xdist additionally checks that every worker in the group collected identical IDs.
        manifest.write_text(json.dumps([[x.nodeid for x in items], [x.nodeid for x in selected]]))
    config.hook.pytest_deselected(items=deselected)
    items[:] = selected


def _run_group(args, manifest, workers):
    # A lone worker can run directly, without an extra xdist controller.
    command = [
        sys.executable,
        "-m",
        "pytest",
        *args,
        "-n",
        str(workers if workers > 1 else 0),
        "--integration-partition",
        str(manifest),
        "-o",
        f"cache_dir={manifest}.cache",
    ]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
    print(f"\n=== L2 {manifest.name} ({workers}) ===\n{result.stdout}", flush=True)
    return result.returncode


def _merge_failures(config, directory, groups, completed=()):
    # This hook runs before pytest_configure creates config.cache. Use pytest's
    # own cache layout and only replace entries covered by this run.
    parent = pytest.Cache.for_config(config, _ispytest=True)
    key = "cache/lastfailed"
    prior = parent.get(key, {})
    failures = prior.copy()
    for nodeid in completed:
        failures.pop(nodeid, None)
        failures.pop(nodeid.partition("::")[0], None)
    for group in groups:
        child = pytest.Cache(directory / f"{group}.cache", config, _ispytest=True)
        failures.update(child.get(key, {}))
    if failures != prior:
        parent.set(key, failures)


def pytest_cmdline_main(config):
    # xdist has already resolved auto/logical and applied --maxprocesses.
    options = config.option
    workers = len(options.tx)
    if options.integration_partition or workers < 6:
        return None
    # Shared output files, selection, debugging and cache flags need a single pytest session.
    if any(
        not arg.startswith(("--durations=", "--durations-min=", "--tb="))
        for arg in shlex.split(os.getenv("PYTEST_ADDOPTS", ""))
    ):
        return None

    groups = {"ordinary": workers - 3, "migration": 2, "multi": 1}
    print(f"L2 database groups: {groups}", flush=True)
    with TemporaryDirectory(prefix="dashboard-l2-") as tmp:
        directory = Path(tmp)
        with ThreadPoolExecutor(max_workers=len(groups)) as pool:
            runs = {
                group: pool.submit(_run_group, config.invocation_params.args, directory / group, count)
                for group, count in groups.items()
            }
        parts = []
        failed = False
        for group, run in runs.items():
            status = run.result()
            if status not in (pytest.ExitCode.OK, pytest.ExitCode.TESTS_FAILED, pytest.ExitCode.NO_TESTS_COLLECTED):
                # Interrupted collection may already have cached import errors.
                # Do not clear previous failures for tests that might not have run.
                _merge_failures(config, directory, groups)
                return status
            collected, selected = json.loads((directory / group).read_text())
            if status == pytest.ExitCode.NO_TESTS_COLLECTED and selected:
                return status
            failed |= status == pytest.ExitCode.TESTS_FAILED
            parts.append((collected, selected))
        completed = check_partitions(parts)
        _merge_failures(config, directory, groups, completed)
        print(f"L2: {completed.total()} test IDs verified across {len(groups)} groups")
        if failed:
            return pytest.ExitCode.TESTS_FAILED
        return pytest.ExitCode.OK if completed else pytest.ExitCode.NO_TESTS_COLLECTED
