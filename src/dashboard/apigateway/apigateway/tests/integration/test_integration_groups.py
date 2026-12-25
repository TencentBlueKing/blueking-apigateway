import json

import pytest
from django.test import TestCase

from apigateway.tests import integration_groups
from apigateway.tests.integration_groups import check_partitions, group_for

pytest_plugins = ["pytester"]
pytestmark = pytest.mark.no_meta_schema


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
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    previous = "unit/test_other.py::test_prior"
    current = "integration/test_api.py::test_current"
    import_error = "integration/test_import.py"
    cache = pytest.Cache.for_config(config, _ispytest=True)
    cache.set("cache/lastfailed", {previous: True, "integration/test_api.py": True})

    def run_group(args, manifest, workers):
        selected = [current] if manifest.name == "ordinary" else []
        manifest.write_text(json.dumps([[current], selected]))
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
