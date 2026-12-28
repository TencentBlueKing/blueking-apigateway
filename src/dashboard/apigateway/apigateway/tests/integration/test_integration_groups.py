import json
import os
import sys
from pathlib import Path

import pytest
from django.test import TestCase

from apigateway.tests import integration_groups
from apigateway.tests.integration_groups import check_partitions, group_for

pytest_plugins = ["pytester"]
pytestmark = pytest.mark.no_meta_schema


@pytest.fixture
def group_pytest(pytester, monkeypatch):
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.setenv("PYTHONPATH", str(Path(integration_groups.__file__).resolve().parents[2]), prepend=os.pathsep)
    pytester.makeini("""
        [pytest]
        markers =
            migration: test database migrations
            django_db: declare databases for classification
    """)

    def run(*args):
        return pytester.run(
            sys.executable, "-m", "pytest", "-q", "-p", "apigateway.tests.integration_groups", *args, timeout=45
        )

    return run


def test_replaced_worker_keeps_failed_test_available_for_rerun(pytester, group_pytest):
    pytester.makeconftest(
        """
        import os

        def pytest_sessionstart(session):
            config = session.config
            manifest = config.option.integration_partition
            worker = getattr(config, "workerinput", {}).get("workerid")
            if manifest and manifest.name == "ordinary" and worker == "gw0":
                os._exit(2)
        """
    )
    pytester.makepyfile(
        test_unit="def test_prior(): pass",
        test_api="""
        import pytest

        def test_failure(): assert False

        @pytest.mark.migration
        def test_backfill(): pass
        """,
    )
    cache = pytest.Cache.for_config(pytester.parseconfig(), _ispytest=True)
    previous = "test_unit.py::test_prior"
    current = "test_api.py::test_failure"
    cache.set("cache/lastfailed", {previous: True})

    xdist_args = ("-p", "xdist.plugin", "-n", "6", "--dist", "worksteal")
    grouped = group_pytest(*xdist_args, "-v", "test_api.py")

    assert grouped.ret == pytest.ExitCode.TESTS_FAILED
    grouped.stdout.fnmatch_lines(
        ["[[]L2 ordinary] replacing crashed worker gw0", "*2 test IDs verified across 3 groups*"]
    )
    assert cache.get("cache/lastfailed", {}) == {previous: True, current: True}

    rerun = group_pytest(*xdist_args, "--lf")
    assert rerun.ret == pytest.ExitCode.TESTS_FAILED
    rerun.stdout.no_fnmatch_line("*L2 database groups*")
    rerun.assert_outcomes(passed=1, failed=1)
    assert cache.get("cache/lastfailed", {}) == {current: True}


def test_worker_crash_before_scheduling_cannot_clear_unrun_failure(pytester, group_pytest):
    pytester.makeconftest(
        """
        import os
        import time

        def pytest_xdist_node_collection_finished(node, ids):
            manifest = node.config.option.integration_partition
            if manifest and manifest.name == "ordinary" and ids:
                manifest.with_suffix(".ready").touch()

        def pytest_sessionstart(session):
            config = session.config
            manifest = config.option.integration_partition
            worker = getattr(config, "workerinput", {}).get("workerid")
            if manifest and manifest.name == "ordinary" and worker == "gw0":
                for _ in range(500):
                    if manifest.with_suffix(".ready").exists():
                        break
                    time.sleep(.01)
                os._exit(2)
        """
    )
    pytester.makepyfile(
        test_api="""
        import pytest

        def test_unrun(): assert False

        @pytest.mark.migration
        def test_backfill(): pass
        """,
    )
    cache = pytest.Cache.for_config(pytester.parseconfig(), _ispytest=True)
    previous = "test_api.py::test_unrun"
    cache.set("cache/lastfailed", {previous: True})

    result = group_pytest("-p", "xdist.plugin", "-n", "6", "--dist", "worksteal", "--max-worker-restart=0", "-v")

    assert (result.ret, cache.get("cache/lastfailed", {})) == (pytest.ExitCode.USAGE_ERROR, {previous: True})
    result.stdout.fnmatch_lines(["*crashed and worker restarting disabled*"])
    result.stderr.fnmatch_lines(["*L2 group ordinary:*1 missing*"])
    assert previous in result.stderr.str()


def test_groups_count_setup_errors_and_skips_as_completed(pytester, group_pytest):
    pytester.makepyfile(
        test_outcomes="""
        import pytest

        def test_passes(): pass

        @pytest.fixture
        def broken_setup():
            raise ValueError("setup failure")

        @pytest.mark.migration
        def test_setup_error(broken_setup): pass

        @pytest.mark.django_db(databases=["default", "bkcore"])
        @pytest.mark.skip(reason="not available")
        def test_skips(): pass
        """
    )
    cache = pytest.Cache.for_config(pytester.parseconfig(), _ispytest=True)
    cache.set(
        "cache/lastfailed",
        {"test_outcomes.py::test_passes": True, "test_outcomes.py::test_skips": True},
    )

    result = group_pytest("-p", "xdist.plugin", "-n", "6", "--dist", "worksteal")

    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.stdout.fnmatch_lines(["*3 test IDs verified across 3 groups*"])
    assert cache.get("cache/lastfailed", {}) == {"test_outcomes.py::test_setup_error": True}


def test_stepwise_reset_clears_parent_cache(pytester, group_pytest):
    pytester.makepyfile(test_api="def test_resolved(): pass")
    cache = pytest.Cache.for_config(pytester.parseconfig(), _ispytest=True)
    key = "cache/stepwise"
    cache.set(
        key,
        {
            "last_failed": "test_api.py::test_resolved",
            "last_test_count": 1,
            "last_cache_date_str": "2026-01-01T00:00:00",
        },
    )

    result = group_pytest("-p", "xdist.plugin", "-n", "6", "--dist", "worksteal", "--sw-reset")

    assert result.ret == pytest.ExitCode.OK
    result.stdout.no_fnmatch_line("*L2 database groups*")
    assert cache.get(key, {})["last_failed"] is None


def test_collect_only_with_xdist_uses_single_session(pytester, group_pytest):
    pytester.makepyfile("def test_never_called(): assert False")
    result = group_pytest("-p", "xdist.plugin", "-n", "6", "--collect-only")
    assert result.ret == pytest.ExitCode.OK
    result.stdout.fnmatch_lines(["*::test_never_called"])
    result.stdout.no_fnmatch_line("*L2 database groups*")


def test_plugin_without_xdist_uses_single_session(pytester, group_pytest):
    pytester.makepyfile("def test_standalone(): pass")
    result = group_pytest("-p", "no:xdist")
    assert result.ret == pytest.ExitCode.OK
    result.assert_outcomes(passed=1)


def test_junit_report_with_xdist_uses_single_session(pytester, group_pytest):
    pytester.makepyfile("def test_in_report(): pass")
    result = group_pytest("-p", "xdist.plugin", "-n", "6", "--junitxml=report.xml")
    assert result.ret == pytest.ExitCode.OK
    result.stdout.no_fnmatch_line("*L2 database groups*")
    assert 'name="test_in_report"' in (pytester.path / "report.xml").read_text()


@pytest.mark.parametrize(
    "args",
    [("--", "test_api.py"), ("-p", "no:cacheprovider"), ("--stepwise-skip",), ("--stepwise-reset",)],
)
def test_arguments_that_require_a_single_session_do_not_start_groups(pytester, monkeypatch, args):
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    config = pytester.parseconfig(*args)
    config.option.integration_partition = None
    config.option.tx = ["popen"] * 6
    config.option.dist = "worksteal"
    config.option.basetemp = None

    def stop_group(args, manifest, workers):
        # Stop at the subprocess boundary to avoid starting recursive pytest runs.
        return pytest.ExitCode.INTERRUPTED

    monkeypatch.setattr(integration_groups, "_run_group", stop_group)
    assert integration_groups.pytest_cmdline_main(config) is None


def test_django_test_cases_must_opt_into_additional_databases():
    assert TestCase.databases == {"default"}


def test_classify_by_declared_database_dependencies(pytester):
    pytester.makepyfile(
        """
        import pytest
        from django.test import TestCase

        def test_plain(): pass

        @pytest.mark.django_db(transaction=True)
        def test_transaction(): pass

        @pytest.mark.django_db(databases=["default", "bkcore"])
        def test_two_databases(): pass

        class TestDual(TestCase):
            databases = {"default", "bkcore"}
            def test_class(self): pass

        @pytest.mark.migration
        @pytest.mark.django_db(databases="__all__")
        def test_backfill(): pass
        """
    )
    result = pytester.inline_run("--collect-only", "--ds=apigateway.settings", "-p", "no:pretty", "-q")
    assert result.ret == pytest.ExitCode.OK
    items = result.getcall("pytest_collection_finish").session.items
    assert {item.name: group_for(item) for item in items} == {
        "test_plain": "ordinary",
        "test_transaction": "ordinary",
        "test_two_databases": "multi",
        "test_class": "multi",
        "test_backfill": "migration",
    }


def test_completion_error_shows_bounded_samples_with_duplicate_counts(tmp_path):
    manifest = tmp_path / "ordinary"
    missing = [f"test_api.py::test_missing[{i}]" for i in range(6)]
    duplicate = "test_api.py::test_repeated"
    manifest.with_suffix(".completed").write_text(json.dumps([duplicate] * 3))

    with pytest.raises(pytest.UsageError) as error:
        integration_groups._check_completion(manifest, [duplicate, *missing])

    message = str(error.value)
    assert "6 missing, 2 unexpected" in message
    assert "missing: " + ", ".join(missing[:5]) in message
    assert missing[-1] not in message
    assert f"unexpected: {duplicate}" in message


def test_verify_all_parameter_ids_are_assigned_once():
    all_ids = ["test_a[1]", "test_a[2]", "test_b"]
    check_partitions([(all_ids, all_ids[:2]), (all_ids, all_ids[2:])])
    for different, selected in [
        (all_ids, []),
        (all_ids, [all_ids[0]]),
        (all_ids, all_ids[1:]),
        (all_ids[:-1], all_ids[2:]),
    ]:
        with pytest.raises(pytest.UsageError):
            check_partitions([(all_ids, all_ids[:2]), (different, selected)])


def test_group_failure_is_available_for_last_failed_rerun(pytester, monkeypatch):
    config = pytester.parseconfig("-o", f"cache_dir={pytester.path / 'cache'}")
    config.option.integration_partition = None
    config.option.tx = ["popen"] * 8
    config.option.dist = "worksteal"
    config.option.basetemp = None
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    previous = "unit/test_other.py::test_prior"
    current = "integration/test_api.py::test_current"
    import_error = "integration/test_import.py"
    cache = pytest.Cache.for_config(config, _ispytest=True)
    cache.set("cache/lastfailed", {previous: True, "integration/test_api.py": True})

    def run_group(args, manifest, workers):
        selected = [current] if manifest.name == "ordinary" else []
        manifest.with_name(f"{manifest.name}.main.json").write_text(json.dumps([[current], selected]))
        manifest.with_suffix(".completed").write_text(json.dumps(selected))
        if not selected:
            return pytest.ExitCode.NO_TESTS_COLLECTED
        if status != pytest.ExitCode.OK:
            child = pytest.Cache(manifest.with_suffix(".cache"), config, _ispytest=True)
            failed = current if status == pytest.ExitCode.TESTS_FAILED else import_error
            child.set("cache/lastfailed", {failed: True})
        return status

    monkeypatch.setattr(integration_groups, "_run_group", run_group)
    status = pytest.ExitCode.TESTS_FAILED
    assert integration_groups.pytest_cmdline_main(config) == pytest.ExitCode.TESTS_FAILED
    assert cache.get("cache/lastfailed", {}) == {previous: True, current: True}
    status = pytest.ExitCode.OK
    assert integration_groups.pytest_cmdline_main(config) == pytest.ExitCode.OK
    assert cache.get("cache/lastfailed", {}) == {previous: True}

    status = pytest.ExitCode.INTERRUPTED
    assert integration_groups.pytest_cmdline_main(config) == status
    assert cache.get("cache/lastfailed", {}) == {previous: True, import_error: True}


@pytest.mark.parametrize(
    ("ordinary_manifest", "error"),
    [
        (None, "no collection manifest"),
        ("[]", "invalid collection manifest"),
        ("{", "cannot read"),
        (json.dumps([["unexpected"], ["unexpected"]]), "collected different test IDs"),
    ],
)
def test_invalid_manifest_preserves_known_failures(pytester, monkeypatch, ordinary_manifest, error):
    config = pytester.parseconfig()
    config.option.integration_partition = None
    config.option.tx = ["popen"] * 6
    config.option.dist = "worksteal"
    config.option.basetemp = None
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    previous = "test_api.py::test_prior"
    current = "test_api.py::test_current"
    cache = pytest.Cache.for_config(config, _ispytest=True)
    cache.set("cache/lastfailed", {previous: True})

    def run_group(args, manifest, workers):
        path = manifest.with_name(f"{manifest.name}.main.json")
        if manifest.name == "ordinary":
            if ordinary_manifest is not None:
                path.write_text(ordinary_manifest)
            manifest.with_suffix(".completed").write_text(json.dumps(["unexpected"]))
            child = pytest.Cache(manifest.with_suffix(".cache"), config, _ispytest=True)
            child.set("cache/lastfailed", {current: True})
            return pytest.ExitCode.TESTS_FAILED
        path.write_text(json.dumps([[previous, current], []]))
        manifest.with_suffix(".completed").write_text("[]")
        return pytest.ExitCode.NO_TESTS_COLLECTED

    monkeypatch.setattr(integration_groups, "_run_group", run_group)

    with pytest.raises(pytest.UsageError, match=error):
        integration_groups.pytest_cmdline_main(config)

    assert cache.get("cache/lastfailed", {}) == {previous: True, current: True}
