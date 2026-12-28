"""Set up the EE control plane and check the end-to-end publish results."""

import sys
import time
from glob import glob

import django
import requests
from django.core.management import call_command


def migrate():
    # Use the same schema migrations as src/dashboard/bin/on_migrate.
    call_command("migrate", interactive=False, verbosity=0)
    call_command("migrate", "bkcore", database="bkcore", interactive=False, verbosity=0)


def initialize():
    call_command(
        "loaddata", *sorted(glob("apigateway/fixtures/*.yaml")), ignorenonexistent=True
    )
    for command in (
        "sync_schema",
        "sync_managers_to_user",
        "init_default_data_plane",
        "bind_gateways_to_default_data_plane",
    ):
        call_command(command)


def register():
    # Use the same definitions and Dashboard APIs as bin/post_migrate.
    call_command("sync_global_resources")
    options = ["--gateway-name=bk-apigateway", "--host=http://dashboard:6000/backend"]
    prefix = "--file=apigateway/data/apigw-definitions/bk-apigateway-"
    definition = prefix + "definition.yaml"
    call_command("sync_apigw_config", *options, definition)
    call_command("sync_apigw_stage", *options, definition)
    call_command(
        "sync_apigw_resources", "--delete", *options, prefix + "resources.yaml"
    )
    call_command("grant_apigw_permissions", *options, definition)
    call_command("fetch_apigw_public_key", *options)
    return options, definition


def verify(gateway):
    from apigateway.core.models import PublishEvent, Release, ReleaseHistory

    history = list(
        ReleaseHistory.objects.filter(gateway__name=gateway)
        .order_by("id")
        .values_list("id", "stage__name", "resource_version__version")
    )
    versions = {"prod": [], "test": []}
    latest = {}
    for pk, stage, version in history:
        versions[stage].append(version)
        latest[stage] = pk
    if gateway == "bk-apigateway":
        if len(history) != 1 or "prod" not in latest:
            raise RuntimeError(f"Unexpected built-in gateway history: {history}")
    elif versions != {"prod": ["1.0.0"], "test": ["1.0.0", "1.1.0", "1.0.0"]}:
        raise RuntimeError(f"Unexpected release history: {history}")

    target = {stage: versions[stage][-1] for stage in latest}
    deadline = time.monotonic() + 45
    while True:
        events = PublishEvent.objects.filter(
            gateway__name=gateway, name="load_configuration"
        )
        loaded = {}
        for event in events:
            if event.status == "failure":
                raise RuntimeError(f"Failed to load publish_id={event.publish_id}")
            if event.status == "success":
                loaded[event.publish_id] = event.detail["publish_id"]
        current = dict(
            Release.objects.filter(gateway__name=gateway).values_list(
                "stage__name", "resource_version__version"
            )
        )
        if loaded == {pk: pk for pk, _, _ in history} and current == target:
            break
        if time.monotonic() >= deadline:
            raise TimeoutError(
                f"{gateway} history={history}, loaded={loaded}, current={current}"
            )
        time.sleep(0.5)

    for stage, pk in latest.items():
        response = requests.get(
            f"http://apisix:9080/api/{gateway}/{stage}/__apigw_version", timeout=5
        )
        response.raise_for_status()
        if response.json()["publish_id"] != pk:
            raise RuntimeError(f"{stage} expected publish_id={pk}, got {response.text}")
    print(
        f"Verified {gateway} history={history}, load_configuration={loaded}, APISIX={latest}"
    )


if __name__ == "__main__":
    django.setup()
    if len(sys.argv) == 1 or sys.argv[1] == "full":
        initialize()
        options, definition = register()
        if len(sys.argv) > 1:
            import seed

            seed.publish_all(options, definition)
            call_command("sync_platform_skill_bundles")
        else:
            call_command("create_version_and_release_apigw", *options, definition)
        verify("bk-apigateway")
    elif sys.argv[1] == "migrate":
        migrate()
    else:
        verify(sys.argv[1])
