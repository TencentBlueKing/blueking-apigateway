"""Seed only the data needed by the Bruno ITSM callback and ESB permission cases."""

import json
import re
import sys
from datetime import timedelta
from secrets import token_urlsafe

from django.conf import settings
from django.db import router, transaction
from django.test.utils import override_settings
from django.utils import timezone

from apigateway.apps.esb.bkcore.models import (
    AppComponentPermission,
    ComponentSystem,
    ESBChannel,
)
from apigateway.apps.mcp_server.models import MCPServer, MCPServerAppPermissionApply
from apigateway.apps.permission.models import AppPermissionApply
from apigateway.biz.permission.manager import ResourcePermissionDimensionManager
from apigateway.common.tenant.constants import (
    SELF_HOST_GATEWAY_DEFAULT_TENANT_ID,
    SELF_HOST_GATEWAY_DEFAULT_TENANT_MODE,
)
from apigateway.core.constants import GatewayStatusEnum, StageStatusEnum
from apigateway.core.models import Gateway, Resource, Stage

MARKER = "Owned by the Bruno E2E fixture runner"


@transaction.atomic
def prepare_itsm(name, app, maintainer):
    gateway = Gateway.objects.create(
        name=name,
        description=MARKER,
        status=GatewayStatusEnum.ACTIVE.value,
        is_public=True,
        tenant_id=SELF_HOST_GATEWAY_DEFAULT_TENANT_ID,
        tenant_mode=SELF_HOST_GATEWAY_DEFAULT_TENANT_MODE,
    )
    stage = Stage.objects.create(
        gateway=gateway, name="prod", status=StageStatusEnum.ACTIVE.value
    )
    fixtures = []
    for state in ("rejected", "approved"):
        resource = Resource.objects.create(
            gateway=gateway, name=state, method="GET", path=f"/{state}", proxy_id=0
        )
        server = MCPServer(
            name=f"{name}-prod-{state}",
            gateway=gateway,
            stage=stage,
            status=1,
            is_public=True,
            protocol_type="streamable_http",
        )
        server.update_resource_names([state], [state])
        server.save()
        for kind in ("resource", "mcp_server"):
            ticket = f"e2e-{token_urlsafe(18)}"
            token = token_urlsafe(24)
            if kind == "resource":
                # The suite supplies synthetic callbacks. Do not open a real ITSM ticket.
                with override_settings(ENABLE_ITSM4_PERMISSION_APPLY=False):
                    record = ResourcePermissionDimensionManager().create_apply_record(
                        bk_app_code=app,
                        gateway=gateway,
                        resource_ids=[resource.id],
                        grant_dimension=kind,
                        reason=MARKER,
                        expire_days=180,
                        username=maintainer,
                    )
                record.itsm_ticket_id = ticket
                record.save(update_fields=["itsm_ticket_id"])
                AppPermissionApply.objects.filter(
                    gateway=gateway, apply_record_id=record.id
                ).update(itsm_ticket_id=ticket, itsm_callback_token=token)
            else:
                record = MCPServerAppPermissionApply.objects.create(
                    bk_app_code=app,
                    mcp_server=server,
                    applied_by=maintainer,
                    applied_time=timezone.now(),
                    reason=MARKER,
                    status="pending",
                    itsm_ticket_id=ticket,
                    itsm_callback_token=token,
                )
            fixtures.append(
                dict(
                    kind=kind,
                    record_id=record.id,
                    ticket_id=ticket,
                    callback_token=token,
                    gateway_name=name,
                    app_code=app,
                    expected_status=state,
                )
            )
    return fixtures


def prepare_esb(names, app):
    with transaction.atomic(using=router.db_for_write(ComponentSystem)):
        system, control = [
            ComponentSystem.objects.create(name=name, description=MARKER)
            for name in names
        ]
        target, renewable, foreign = [
            ESBChannel.objects.create(
                system=owner,
                name=name,
                description=MARKER,
                method="GET",
                path=f"/bruno/{owner.name}/{name}/",
                component_codename="testing",
                permission_level="normal",
                verified_user_required=False,
            )
            for owner, name in (
                (system, "example"),
                (system, "renewable"),
                (control, "other"),
            )
        ]
        AppComponentPermission.objects.create(
            bk_app_code=app,
            component_id=renewable.id,
            expires=timezone.now() + timedelta(days=1),
        )
    return {
        "v2_esb_system_id": system.id,
        "v2_esb_component_id": target.id,
        "v2_esb_granted_component_id": renewable.id,
        "v2_esb_other_component_id": foreign.id,
        "v2_esb_app_code": app,
    }


def cleanup(itsm_name, esb_names, app):
    with transaction.atomic():
        gateways = Gateway.objects.filter(name=itsm_name, description=MARKER)
        Resource.objects.filter(gateway__in=gateways).delete()
        Stage.objects.filter(gateway__in=gateways).delete()
        gateways.delete()
    with transaction.atomic(using=router.db_for_write(ComponentSystem)):
        systems = ComponentSystem.objects.filter(name__in=esb_names, description=MARKER)
        channels = ESBChannel.objects.filter(system__in=systems)
        AppComponentPermission.objects.filter(
            bk_app_code=app, component_id__in=channels.values_list("id", flat=True)
        ).delete()
        channels.delete()
        systems.delete()


def main(action, inputs):
    run_id, app, maintainer = (inputs[key] for key in ("runId", "app", "maintainer"))
    if not re.fullmatch(r"[0-9a-f]{20}", run_id) or not app or not maintainer:
        raise ValueError("Invalid E2E fixture inputs")

    itsm_name = f"bp-e2e-itsm-{run_id}"
    esb_names = (f"bp-e2e-esb-{run_id}", f"bp-e2e-esb-alt-{run_id}")
    if action == "prepare":
        if settings.USE_GATEWAY_BK_ESB_MANAGE_COMPONENT_PERMISSIONS:
            raise RuntimeError(
                "ESB E2E requires a test Dashboard in direct ESB permission mode"
            )
        fixtures = {
            "itsmFixtures": prepare_itsm(itsm_name, app, maintainer),
            "esbEnv": prepare_esb(esb_names, app),
        }
        print("APIGW_E2E_FIXTURES=" + json.dumps(fixtures))
    else:
        cleanup(itsm_name, esb_names, app)


main(sys.argv[-2], json.loads(sys.argv[-1]))
