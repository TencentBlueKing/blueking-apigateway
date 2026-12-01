import pytest
from ddf import G
from django.utils.translation import override

from apigateway.apps.data_plane.models import GatewayDataPlaneBinding
from apigateway.apps.permission.constants import OAUTH2_PUBLIC_CLIENT_APP_CODE
from apigateway.biz.permission import ResourcePermissionHandler
from apigateway.common.exception_handler import custom_exception_handler
from apigateway.common.exceptions import RequestValidationError
from apigateway.core.constants import BackendKindEnum
from apigateway.core.models import (
    Backend,
    BackendConfig,
    Gateway,
    PublishEvent,
    Release,
    ReleaseHistory,
    ResourceVersion,
    Stage,
)


@pytest.fixture
def allow_sync(mocker):
    mocker.patch(
        "apigateway.apis.open.permissions.OpenAPIGatewayRelatedAppPermission.has_permission", return_value=True
    )
    mocker.patch(
        "apigateway.apis.v2.permissions.OpenAPIV2GatewayRelatedAppPermission.has_permission", return_value=True
    )


@pytest.mark.parametrize("legacy", [False, True])
def test_gateway_sync_unknown_data_plane_response(
    legacy, request_view, unique_gateway_name, allow_sync, default_data_plane, mocker
):
    message = "校验失败: data_planes: data planes not found: missing"
    expected = (
        {"result": False, "code": 40002, "message": message, "data": None}
        if legacy
        else {"error": {"code": "INVALID_ARGUMENT", "message": message, "data": None}}
    )
    with override("zh-hans"):
        response = request_view(
            method="POST",
            view_name="openapi.gateway.sync" if legacy else "openapi.v2.sync.gateway.sync",
            path_params={"gateway_name": unique_gateway_name},
            data={"description": "desc", "is_public": True, "data_planes": ["missing", default_data_plane.name]},
            app=mocker.MagicMock(app_code="foo"),
        )

    assert response.status_code == 400
    assert response.json() == expected
    assert not Gateway.objects.filter(name=unique_gateway_name).exists()


@pytest.mark.parametrize("legacy", [False, True])
def test_release_missing_path_variable_preserves_failure(
    legacy, request_view, allow_sync, fake_gateway, fake_stage, fake_resource_version_v2, default_data_plane, mocker
):
    mocker.patch("apigateway.biz.release.release_handler.stage_publish_lock")
    stage = fake_stage
    version = fake_resource_version_v2
    version.version = "1.2.3"
    resources = version.data
    resources[0]["stage_vars"] = {"in_path": ["required_path"], "in_host": []}
    version.data = resources
    version.save()
    G(GatewayDataPlaneBinding, gateway=fake_gateway, data_plane=default_data_plane)

    with override("zh-hans"):
        response = request_view(
            method="POST",
            view_name="openapi.resource_version.release" if legacy else "openapi.v2.sync.resource_version.release",
            gateway=fake_gateway,
            path_params={"gateway_name": fake_gateway.name},
            data={"stage_names": [stage.name], "version": version.version},
        )

    message = f"环境【{stage.name}】中，环境变量【required_path】在发布版本的资源配置中被用作路径变量，必须存在。"
    if legacy:
        assert response.status_code == 400
        assert response.json() == {"result": False, "code": 40000, "message": message, "data": None}
    else:
        assert response.status_code == 500
        assert response.json() == {"error": {"code": "UNKNOWN", "message": message, "details": [], "data": {}}}

    history = ReleaseHistory.objects.get(gateway=fake_gateway, stage=stage, resource_version=version)
    event = PublishEvent.objects.get(publish_id=history.id)
    assert event.detail == {"err_msg": message}
    assert not Release.objects.filter(stage=stage).exists()


@pytest.mark.parametrize("legacy", [False, True])
def test_stage_sync_backend_kind_conflict_rolls_back_writes(legacy, request_view, allow_sync, fake_gateway):
    G(Backend, gateway=fake_gateway, name="existing", kind=BackendKindEnum.AI.value)
    config = {"timeout": 30, "loadbalance": "roundrobin", "hosts": [{"host": "http://example.com"}]}
    message = "校验失败: backends: 后端服务 existing 已存在且 kind 不一致。"
    expected = (
        {"result": False, "code": 40002, "message": message, "data": None}
        if legacy
        else {"error": {"code": "INVALID_ARGUMENT", "message": message, "data": None}}
    )

    with override("zh-hans"):
        response = request_view(
            method="POST",
            view_name="openapi.stage.sync" if legacy else "openapi.v2.sync.gateway.stages.sync",
            gateway=fake_gateway,
            path_params={"gateway_name": fake_gateway.name},
            data={
                "name": "prod",
                "vars": {},
                "backends": [{"name": "new-backend", "config": config}, {"name": "existing", "config": config}],
            },
        )

    assert response.status_code == 400
    assert response.json() == expected
    assert not Stage.objects.filter(gateway=fake_gateway, name="prod").exists()
    assert not Backend.objects.filter(gateway=fake_gateway, name="new-backend").exists()
    assert not BackendConfig.objects.filter(gateway=fake_gateway).exists()


@pytest.mark.parametrize("legacy", [False, True])
def test_unwrapped_business_validation_preserves_bad_request(legacy, request_factory):
    request = request_factory.get("/backend/api/v1/example/" if legacy else "/backend/api/v2/example/")
    with override("zh-hans"):
        with pytest.raises(RequestValidationError) as exc_info:
            ResourcePermissionHandler.validate_user_managed_app_code(OAUTH2_PUBLIC_CLIENT_APP_CODE)
        response = custom_exception_handler(exc_info.value, {"request": request})

    message = f"校验失败: index=0, 应用【{OAUTH2_PUBLIC_CLIENT_APP_CODE}】的 API 权限由系统管理。"
    expected = (
        {"result": False, "code": 40002, "message": message, "data": None}
        if legacy
        else {"error": {"code": "INVALID_ARGUMENT", "message": message, "data": None}}
    )
    assert response.status_code == 400
    assert response.data == expected


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize(
    ("requested_version", "detail"),
    [("1.2.3", "stage_names: 环境【missing】不存在。"), ("2.3.4", "version: 版本【2.3.4】不存在。")],
)
def test_release_validation_keeps_fields_and_order(
    legacy, requested_version, detail, request_view, allow_sync, fake_gateway
):
    G(ResourceVersion, gateway=fake_gateway, version="1.2.3")
    message = f"校验失败: {detail}"
    expected = (
        {"result": False, "code": 40002, "message": message, "data": None}
        if legacy
        else {"error": {"code": "INVALID_ARGUMENT", "message": message, "data": None}}
    )
    with override("zh-hans"):
        response = request_view(
            method="POST",
            view_name="openapi.resource_version.release" if legacy else "openapi.v2.sync.resource_version.release",
            gateway=fake_gateway,
            path_params={"gateway_name": fake_gateway.name},
            data={"stage_names": ["missing"], "version": requested_version},
        )

    assert response.status_code == 400
    assert response.json() == expected
    assert not ReleaseHistory.objects.filter(gateway=fake_gateway).exists()
