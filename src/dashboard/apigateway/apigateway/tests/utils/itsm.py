from types import SimpleNamespace

import pytest

from apigateway.service.bk_itsm import ItsmPermissionApplyHelper


@pytest.fixture
def itsm_ready(mocker):
    mocker.patch.object(ItsmPermissionApplyHelper, "is_ready", return_value=True)
    mocker.patch.object(
        ItsmPermissionApplyHelper,
        "config",
        new_callable=mocker.PropertyMock,
        return_value=SimpleNamespace(itsm_system_id="bk-apigateway", system_token="system-token"),
    )
