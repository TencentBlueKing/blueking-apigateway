"""Run inside the disposable Dashboard from test-publish.sh after the release suite."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import django
import requests
from django.conf import settings
from django.db import OperationalError, connection, connections, transaction


def callback(history):
    release = Release.objects.get(stage_id=history.stage_id)
    update_release_data_after_success(
        history.pk, release.pk, history.resource_version_id, "admin", str(history.pk)
    )


def concurrent(worker, main):
    def run():
        try:
            worker()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(run)
        main()
        future.result()


def check_history_insert(history):
    # A new publication must be able to take both FK locks while the previous
    # callback owns its projection locks, before that callback updates Stage.
    updating = Event()
    inserted = Event()

    def insert():
        assert updating.wait(10)
        with transaction.atomic():
            GatewayReleaser(
                history.gateway, history.stage, history.resource_version
            )._save_release_history(history.data_plane)
            transaction.set_rollback(True)
        inserted.set()

    def pause(execute, sql, params, many, context):
        if "FROM `core_stage`" in sql and "FOR UPDATE" in sql:
            updating.set()
            assert inserted.wait(5), "ReleaseHistory blocked by the callback"
        return execute(sql, params, many, context)

    with connection.execute_wrapper(pause):
        concurrent(insert, lambda: callback(history))


def check_projections(gateway, prod, rollback, stale):
    barrier = Barrier(2, timeout=10)

    def apply(history):
        barrier.wait()
        callback(history)

    concurrent(lambda: apply(prod), lambda: apply(rollback))
    concurrent(lambda: apply(stale), lambda: apply(rollback))
    releases = Release.objects.filter(gateway=gateway)
    assert set(
        releases.values_list(
            "stage_id", "resource_version_id", "comment", "stage__status"
        )
    ) == {
        (h.stage_id, h.resource_version_id, str(h.pk), StageStatusEnum.ACTIVE.value)
        for h in (prod, rollback)
    }
    assert set(
        ReleasedResource.objects.filter(gateway=gateway).values_list(
            "resource_version_id", "resource_name"
        )
    ) == {
        (h.resource_version_id, item["name"])
        for h in (prod, rollback)
        for item in h.resource_version.data
    }


def check_stage_update(gateway):
    # Use an unpublished stage so an eventual ReleaseHistory FK cannot mask
    # a missing gateway lock at the start of the stage edit.
    stage = Stage.objects.create(
        gateway=gateway, name="edit", status=StageStatusEnum.ACTIVE.value
    )

    def disable():
        try:
            with transaction.atomic():
                Gateway.objects.select_for_update(nowait=True).get(pk=gateway.pk)
        except OperationalError as exc:
            if exc.args[0] != 3572:  # ER_LOCK_NOWAIT
                raise
        else:
            raise AssertionError("Disable acquired the gateway during a stage edit")

    with transaction.atomic():
        StageHandler.update(stage, {"description": "edit", "backends": []}, "admin")
        concurrent(disable, lambda: None)
        transaction.set_rollback(True)


def check_revoke(gateway, history, *, delete_gateway):
    release = Release.objects.get(stage_id=history.stage_id)
    gateway.status = GatewayStatusEnum.INACTIVE.value
    gateway.save(update_fields=["status"])
    revoke = ReleaseHistory.objects.create(
        gateway=gateway,
        stage_id=release.stage_id,
        data_plane=history.data_plane,
        resource_version_id=release.resource_version_id,
        source=PublishSourceEnum.GATEWAY_DISABLE.value,
    )
    writing = Event()
    competing = Event()
    finished = Event()

    def late_callback():
        assert writing.wait(10)

        def observe(execute, sql, params, many, context):
            if "FROM `core_release`" in sql and "FOR UPDATE" in sql:
                competing.set()
            return execute(sql, params, many, context)

        with connection.execute_wrapper(observe):
            callback(history)
        finished.set()

    def delete():
        assert writing.wait(10)
        competing.set()
        auth = {
            "bk_app_code": settings.BK_APP_CODE,
            "bk_app_secret": settings.BK_APP_SECRET,
        }
        response = requests.delete(
            f"http://apisix:9080/api/bk-apigateway/prod/api/v2/inner/gateways/{gateway.name}/",
            headers={"X-Bkapi-Authorization": json.dumps(auth)},
            params={"target_app_code": settings.BK_APP_CODE},
            timeout=55,
        )
        finished.set()
        assert response.status_code == 204, response.status_code

    def pause(execute, sql, params, many, context):
        if (
            sql.startswith("INSERT INTO `core_publish_event`")
            and "distribute_configuration" in params
            and "success" in params
        ):
            writing.set()
            assert competing.wait(10)
            assert not finished.wait(0.5), "Concurrent write overtook the revoke event"
        return execute(sql, params, many, context)

    def disable():
        with connection.execute_wrapper(pause):
            assert revoke_release(release.pk, revoke.pk, history.data_plane_id)

    if not delete_gateway:
        concurrent(late_callback, disable)
        release.refresh_from_db()
        assert release.stage.status == StageStatusEnum.INACTIVE.value
        assert release.resource_version_id == history.resource_version_id
        assert release.comment == str(history.pk)
        # Finish this stage's revoke/callback case before starting revoke/delete.
        # DELETE waits for every stage, including any unfinished earlier case.
        assert wait_release_done(revoke.pk) == ReleaseHistoryStatusEnum.SUCCESS.value
        return

    concurrent(delete, disable)
    assert not Gateway.objects.filter(pk=gateway.pk).exists()
    assert not ReleaseHistory.objects.filter(pk=revoke.pk).exists()
    assert not revoke_release(release.pk, revoke.pk, history.data_plane_id)


if __name__ == "__main__":
    django.setup()

    from apigateway.biz.release.gateway_releaser import GatewayReleaser
    from apigateway.biz.stage import StageHandler
    from apigateway.controller.tasks import (
        revoke_release,
        update_release_data_after_success,
    )
    from apigateway.core.constants import (
        GatewayStatusEnum,
        PublishSourceEnum,
        ReleaseHistoryStatusEnum,
        StageStatusEnum,
    )
    from apigateway.core.models import (
        Gateway,
        Release,
        ReleasedResource,
        ReleaseHistory,
        Stage,
    )
    from apigateway.service.release.wait import wait_release_done

    assert connection.vendor == "mysql"
    gateway = Gateway.objects.get(name__startswith="bp-e2e-release-")
    prod, _, upgrade, rollback = ReleaseHistory.objects.filter(
        gateway=gateway
    ).order_by("pk")
    check_history_insert(rollback)
    check_projections(gateway, prod, rollback, upgrade)
    check_stage_update(gateway)
    check_revoke(gateway, prod, delete_gateway=False)
    check_revoke(gateway, rollback, delete_gateway=True)
    print(
        "Passed concurrent history insert, callbacks, rollback, stage edit, revoke/callback and revoke/delete"
    )
