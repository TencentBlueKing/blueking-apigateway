"""Import the existing Bruno fixtures and publish them through Dashboard."""

import tempfile
import time
from pathlib import Path

import requests
import yaml
from django.core.management import call_command


FIXTURES = Path("/sync")
GATEWAYS = ("httpbin", "smoke", "oauth2-app", "oauth2-app-off", "plugin-e2e")
DASHBOARD = "http://dashboard:6000/backend"
APISIX = "http://apisix:9080"
WAIT_TIMEOUT = 60


def manager(gateway, command, filename, *options):
    call_command(
        command,
        f"--gateway-name={gateway}",
        f"--host={DASHBOARD}",
        f"--file={filename}",
        *options,
    )


def sync_fixture(gateway, definition_file, resources_file):
    definition = yaml.safe_load(definition_file.read_text())
    if definition["spec_version"] == 1:
        stages = {"stage": definition["stage"]}
        if "stage2" in definition:
            stages["stage2"] = definition["stage2"]
    else:
        stages = {None: definition["stages"]}
    stage_names = {
        stage["name"]
        for stage in (
            list(stages.values())
            if definition["spec_version"] == 1
            else definition["stages"]
        )
    }
    manager(gateway, "sync_apigw_config", definition_file)
    for namespace in stages:
        options = [f"--namespace={namespace}"] if namespace else []
        manager(gateway, "sync_apigw_stage", definition_file, *options)
    if definition.get("related_apps"):
        manager(gateway, "add_related_apps", definition_file)
    manager(gateway, "sync_apigw_resources", resources_file, "--delete")
    if definition.get("grant_permissions"):
        manager(gateway, "grant_apigw_permissions", definition_file)
    return gateway, definition_file, stage_names


def publish_fixture(gateway, definition_file, stage_names):
    from apigateway.core.models import ReleaseHistory

    manager(
        gateway,
        "create_version_and_release_apigw",
        definition_file,
        "--stage",
        *sorted(stage_names),
    )

    releases = list(
        ReleaseHistory.objects.filter(gateway__name=gateway).values_list(
            "id", "stage__name", "resource_version_id"
        )
    )
    if (
        len(releases) != len(stage_names)
        or {stage for _, stage, _ in releases} != stage_names
    ):
        raise RuntimeError(
            f"{gateway} did not create a publish history for every expected stage: {releases}"
        )
    return [(gateway, *release) for release in releases]


def wait_until_published(releases):
    from apigateway.core.constants import StageStatusEnum
    from apigateway.core.models import PublishEvent, Release

    pending = {
        publish_id: (gateway, stage, version)
        for gateway, publish_id, stage, version in releases
    }
    deadline = time.monotonic() + WAIT_TIMEOUT
    while pending and time.monotonic() < deadline:
        events = PublishEvent.objects.filter(publish_id__in=pending).order_by("id")
        for event in events:
            if event.status == "failure":
                raise RuntimeError(
                    f"Publish {event.publish_id} failed at {event.name}: {event.detail}"
                )
            if event.name != "load_configuration" or event.status != "success":
                continue

            gateway, stage, version = pending[event.publish_id]
            if event.detail.get("publish_id") != event.publish_id:
                raise RuntimeError(
                    f"Wrong APISIX event for publish {event.publish_id}: {event.detail}"
                )
            if not Release.objects.filter(
                gateway__name=gateway,
                stage__name=stage,
                stage__status=StageStatusEnum.ACTIVE.value,
                resource_version_id=version,
            ).exists():
                continue
            response = requests.get(
                f"{APISIX}/api/{gateway}/{stage}/__apigw_version", timeout=5
            )
            response.raise_for_status()
            if response.json()["publish_id"] != event.publish_id:
                raise RuntimeError(
                    f"Wrong loaded version for {gateway}/{stage}: {response.text}"
                )
            del pending[event.publish_id]
            print(f"Loaded {gateway}/{stage} publish_id={event.publish_id}")
        if pending:
            time.sleep(0.25)
    if pending:
        raise TimeoutError(
            f"Fixture publish did not finish within {WAIT_TIMEOUT}s: {pending}"
        )


def log_search_files(directory):
    """Create the fixture for Dashboard's external log query service."""
    definition = {
        "spec_version": 2,
        "release": {"version": "1.0.0", "title": "Local log query fixture"},
        "apigateway": {
            "description": "Local log query fixture",
            "is_public": False,
            "maintainers": ["admin"],
        },
        "stages": [
            {
                "name": "prod",
                "backends": [
                    {
                        "name": "default",
                        "config": {
                            "timeout": 10,
                            "loadbalance": "roundrobin",
                            "hosts": [{"host": "http://external:8080", "weight": 100}],
                        },
                    }
                ],
            }
        ],
    }
    resources = {
        "openapi": "3.0.0",
        "info": {"title": "Local log query", "version": "1.0.0"},
        "paths": {
            "/esquery_dsl/": {
                "post": {
                    "operationId": "esquery_dsl",
                    "responses": {
                        "200": {"description": "Results from the local log index"}
                    },
                    "x-bk-apigateway-resource": {
                        "isPublic": False,
                        "allowApplyPermission": False,
                        "matchSubpath": False,
                        "backend": {
                            "name": "default",
                            "method": "post",
                            "path": "/esquery_dsl/",
                        },
                        "authConfig": {
                            "userVerifiedRequired": False,
                            "appVerifiedRequired": True,
                            "resourcePermissionRequired": False,
                        },
                    },
                }
            }
        },
    }
    definition_file = directory / "log-search-definition.yaml"
    resources_file = directory / "log-search-resources.yaml"
    definition_file.write_text(yaml.safe_dump(definition))
    resources_file.write_text(yaml.safe_dump(resources))
    return definition_file, resources_file


def configure_alarm_filter():
    from django.conf import settings

    from apigateway.apps.monitor.constants import AlarmTypeEnum
    from apigateway.apps.monitor.models import AlarmFilterConfig
    from apigateway.schema.instances import MonitorAlarmFilter
    from apigateway.schema.models import Schema

    if not settings.FAKE_SEND_NOTICE:
        raise RuntimeError(
            "Local L4 requires FAKE_SEND_NOTICE to prevent real notifications"
        )

    meta = MonitorAlarmFilter()
    AlarmFilterConfig.objects.update_or_create(
        alarm_type=AlarmTypeEnum.APP_REQUEST.value,
        comment="L4 application alarm fixture",
        defaults={
            "schema": Schema.objects.get_by_natural_key(
                meta.name, meta.type, meta.version
            ),
            "config": [
                {"field": "api_name", "method": "startswith", "value": "bp-e2e-alarm-"},
                {"field": "app_code", "method": "eq", "value": "l4app"},
            ],
        },
    )


def publish_all(options, definition):
    configure_alarm_filter()
    with tempfile.TemporaryDirectory(prefix="l4-sync-") as work:
        directory = Path(work)
        fixtures = []
        for gateway in GATEWAYS:
            source = FIXTURES / gateway
            definition_file = directory / f"{gateway}-definition.yaml"
            # Replace the deployed test app with the local credential fixture.
            definition_file.write_text(
                (source / "definition.yaml")
                .read_text()
                .replace("bk_apigw_test", "l4app")
            )
            fixtures.append(
                sync_fixture(gateway, definition_file, source / "resources.yaml")
            )

        fixtures.append(sync_fixture("bk-log-search", *log_search_files(directory)))
        # Submit all releases together to avoid repeated APISIX router rebuilds.
        call_command("create_version_and_release_apigw", *options, definition)
        releases = []
        for fixture in fixtures:
            releases.extend(publish_fixture(*fixture))
        wait_until_published(releases)
        manager(
            "httpbin",
            "sync_apigw_stage_mcp_servers",
            directory / "httpbin-definition.yaml",
        )
