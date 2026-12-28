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
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

import pytest
from django.test import TransactionTestCase
from pytest_django.fixtures import validate_django_db

# These modes share output, caches or stopping conditions across the session.
_SINGLE_SESSION_OPTIONS = (
    "basetemp",
    "cacheclear",
    "cacheshow",
    "collectonly",
    "cov_source",
    "failedfirst",
    "keyword",
    "lf",
    "markexpr",
    "maxfail",
    "newfirst",
    "setuponly",
    "setupplan",
    "stepwise",
    "stepwise_reset",
    "stepwise_skip",
    "trace",
    "usepdb",
    "xmlpath",
)
_OUTPUT_LOCK = Lock()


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


class _CompletionReporter:
    def __init__(self, path):
        self.path = path
        self.node_ids = []

    def pytest_runtest_logreport(self, report):
        # Teardown is reported even for skipped tests and setup failures.
        # xdist's synthetic crash report does not have a teardown phase.
        if report.when == "teardown":
            self.node_ids.append(report.nodeid)

    @pytest.hookimpl(trylast=True)
    def pytest_sessionfinish(self):
        self.path.write_text(json.dumps(self.node_ids))


def pytest_configure(config):
    manifest = config.option.integration_partition
    if manifest is not None and not hasattr(config, "workerinput"):
        # xdist forwards worker reports to the controller. Serial groups report locally.
        config.pluginmanager.register(_CompletionReporter(manifest.with_suffix(".completed")))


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
    worker_id = getattr(config, "workerinput", {}).get("workerid", "main")
    # A worker may exit before collecting. Publish each successful collection
    # atomically so another worker's manifest is available in that case.
    path = manifest.with_name(f"{manifest.name}.{worker_id}.json")
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps([[x.nodeid for x in items], [x.nodeid for x in selected]]))
    pending.replace(path)
    config.hook.pytest_deselected(items=deselected)
    items[:] = selected


def _read_partition(manifest):
    partition = None
    for path in manifest.parent.glob(f"{manifest.name}.*.json"):
        try:
            part = json.loads(path.read_text())
        except (OSError, ValueError) as exc:
            raise pytest.UsageError(f"L2 group {manifest.name}: cannot read {path.name}: {exc}") from exc
        if not (
            isinstance(part, list)
            and len(part) == 2
            and all(isinstance(ids, list) and all(isinstance(nodeid, str) for nodeid in ids) for ids in part)
        ):
            raise pytest.UsageError(f"L2 group {manifest.name}: invalid collection manifest {path.name}")
        if partition is not None and partition != part:
            raise pytest.UsageError(f"L2 group {manifest.name}: workers collected different test IDs")
        partition = part
    if partition is None:
        raise pytest.UsageError(f"L2 group {manifest.name}: no collection manifest")
    return partition


def _check_completion(manifest, selected):
    path = manifest.with_suffix(".completed")
    try:
        node_ids = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise pytest.UsageError(f"L2 group {manifest.name}: cannot read completion report: {exc}") from exc
    if not isinstance(node_ids, list) or not all(isinstance(nodeid, str) for nodeid in node_ids):
        raise pytest.UsageError(f"L2 group {manifest.name}: invalid completion report")

    reported = Counter(node_ids)
    expected = Counter(selected)
    if reported != expected:
        missing, unexpected = expected - reported, reported - expected
        message = (
            f"L2 group {manifest.name}: completed test IDs differ from selection "
            f"({missing.total()} missing, {unexpected.total()} unexpected)"
        )
        for label, diff in (("missing", missing), ("unexpected", unexpected)):
            if diff:
                message += f"\n{label}: " + ", ".join(islice(diff, 5))
        raise pytest.UsageError(message)


def _print_group_output(message):
    with _OUTPUT_LOCK:
        print(message, flush=True)


def _run_group(args, manifest, workers):
    # A lone worker can run directly, without an extra xdist controller.
    command = [
        sys.executable,
        "-u",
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
    _print_group_output(f"\n=== L2 {manifest.name} ({workers}) ===")
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as process:
        assert process.stdout is not None
        for line in process.stdout:
            _print_group_output(f"[L2 {manifest.name}] {line.rstrip()}")
        return process.wait()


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
    workers = len(getattr(options, "tx", None) or ())
    # Child options must be parsed as options, and failure merging requires pytest's cache.
    if (
        options.integration_partition
        or workers < 6
        or "--" in config.invocation_params.args
        or not config.pluginmanager.hasplugin("cacheprovider")
    ):
        return None
    if options.dist in ("no", "each") or any(getattr(options, name, None) for name in _SINGLE_SESSION_OPTIONS):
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
        completed = ()
        try:
            with ThreadPoolExecutor(max_workers=len(groups)) as pool:
                runs = {
                    group: pool.submit(_run_group, config.invocation_params.args, directory / group, count)
                    for group, count in groups.items()
                }
            parts = []
            failed = False
            for group, run in runs.items():
                status = run.result()
                if status not in (
                    pytest.ExitCode.OK,
                    pytest.ExitCode.TESTS_FAILED,
                    pytest.ExitCode.NO_TESTS_COLLECTED,
                ):
                    return status
                collected, selected = _read_partition(directory / group)
                if (status == pytest.ExitCode.NO_TESTS_COLLECTED) != (not selected):
                    raise pytest.UsageError(f"L2 group {group}: exit status {status} disagrees with collection")
                _check_completion(directory / group, selected)
                failed |= status == pytest.ExitCode.TESTS_FAILED
                parts.append((collected, selected))
            completed = check_partitions(parts)
        finally:
            # Preserve known failures even when a run or its manifests are invalid.
            # Only evict old failures once all groups have verified their coverage.
            _merge_failures(config, directory, groups, completed)
        print(f"L2: {completed.total()} test IDs verified across {len(groups)} groups")
        if failed:
            return pytest.ExitCode.TESTS_FAILED
        return pytest.ExitCode.OK if completed else pytest.ExitCode.NO_TESTS_COLLECTED
