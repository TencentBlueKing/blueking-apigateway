# -*- coding: utf-8 -*-
#
# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - API 网关(BlueKing - APIGateway) available.
# Copyright (C) Tencent. All rights reserved.
# Licensed under the MIT License (the "License"); you may not use this file except
# in compliance with the License. You may obtain a copy of the License at
#
#     http://opensource.org/licenses/MIT
#
# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
# either express or implied. See the License for the specific language governing permissions and
# limitations under the License.
#
# We undertake not to change the open source license (MIT license) applicable
# to the current version of the project delivered to anyone in the future.
#

from unittest.mock import Mock

import pytest
from django_dynamic_fixture import G

from apigateway.apps.plugin.models import PluginConfig, PluginType
from apigateway.biz.stage import StageHandler, StageSyncHandler
from apigateway.common.exceptions import RequestValidationError
from apigateway.core.models import Gateway


class TestStageHandler:
    @pytest.fixture(autouse=True)
    def setup_fixtures(self):
        self.gateway = G(Gateway)

    @pytest.mark.parametrize(
        "stage_names, expected, will_error",
        [
            ([], [1, 2], False),
            (["prod"], [1], False),
            (["stag"], None, True),
        ],
    )
    def test_get_stage_ids(self, mocker, fake_request, fake_gateway, stage_names, expected, will_error):
        mocker.patch(
            "apigateway.biz.stage.stage.Stage.objects.get_name_id_map",
            return_value={"prod": 1, "test": 2},
        )

        if will_error:
            with pytest.raises(Exception):
                StageHandler.get_stage_ids(fake_gateway, stage_names)
            return

        result = StageHandler.get_stage_ids(fake_gateway, stage_names)
        assert expected == sorted(result)

    def test_delete_reconciles_after_release_and_stage_are_deleted(self, mocker):
        gateway = Mock(id=1)
        stage = Mock(id=2, gateway=gateway)
        mocker.patch("apigateway.biz.stage.stage.trigger_gateway_publish", return_value=True)
        mocker.patch("apigateway.biz.stage.stage.BackendConfig.objects.filter")
        delete_releases = mocker.patch("apigateway.biz.stage.stage.Release.objects.delete_by_stage_ids")
        reconcile = mocker.patch(
            "apigateway.biz.stage.stage.OAuth2BuiltinPermissionReconciler"
        ).return_value.reconcile_gateway

        StageHandler.delete(stage)

        delete_releases.assert_called_once_with([stage.id])
        stage.delete.assert_called_once_with()
        reconcile.assert_called_once_with(gateway)

    def test_delete_stops_when_revoke_fails(self, mocker):
        gateway = Mock(id=1)
        stage = Mock(id=2, gateway=gateway)
        mocker.patch("apigateway.biz.stage.stage.trigger_gateway_publish", return_value=False)
        backend_configs = mocker.patch("apigateway.biz.stage.stage.BackendConfig.objects.filter")
        delete_releases = mocker.patch("apigateway.biz.stage.stage.Release.objects.delete_by_stage_ids")
        reconcile = mocker.patch(
            "apigateway.biz.stage.stage.OAuth2BuiltinPermissionReconciler"
        ).return_value.reconcile_gateway

        with pytest.raises(RequestValidationError, match="环境下架失败"):
            StageHandler.delete(stage)

        backend_configs.assert_not_called()
        delete_releases.assert_not_called()
        stage.delete.assert_not_called()
        reconcile.assert_not_called()


@pytest.mark.parametrize(
    "code, scope, multi_tenant",
    [
        ("bk-verified-user-exempted-apps", "stage", True),
        ("bk-oauth2-verify", "stage_and_resource", False),
        ("ai-proxy", "stage", False),
        ("test-resource-only", "resource", False),
    ],
)
def test_stage_binding_restrictions(settings, code, scope, multi_tenant):
    settings.ENABLE_MULTI_TENANT_MODE = multi_tenant
    G(PluginType, code=code, schema=None, scope=scope, is_public=False)
    with pytest.raises(RequestValidationError, match=code):
        StageSyncHandler.validate_plugin_configs([{"type": code, "yaml": "{}"}])


def test_stage_hidden_plugin_preserves_yaml(fake_gateway, settings):
    settings.ENABLE_MULTI_TENANT_MODE = False
    code = "bk-verified-user-exempted-apps"
    G(PluginType, code=code, schema=None, scope="stage", is_public=False)
    for value in [r"label: '中文\new'", r"label: '更新\test'"]:
        configs = [{"type": code, "yaml": value}]
        StageSyncHandler.validate_plugin_configs(configs)
        StageSyncHandler.sync_plugin_configs(fake_gateway.id, 1, configs)
        assert PluginConfig.objects.get(gateway=fake_gateway).yaml == value


def test_stage_validates_the_yaml_that_is_stored(fake_gateway, mocker):
    plugin = G(PluginType, schema=None, scope="stage")
    configs = [{"type": plugin.code, "yaml": "label: 中文\npattern: foo\\n\n"}]
    validate = mocker.patch("apigateway.biz.stage.sync.PluginConfigYamlValidator.validate")
    StageSyncHandler.validate_plugin_configs(configs)
    StageSyncHandler.sync_plugin_configs(fake_gateway.id, 1, configs)
    stored = PluginConfig.objects.get(gateway=fake_gateway).yaml
    assert stored == configs[0]["yaml"]
    validate.assert_called_once_with(plugin.code, stored, None)


def test_stage_rejects_double_encoded_yaml_without_schema():
    plugin = G(PluginType, schema=None, scope="stage")
    with pytest.raises(RequestValidationError, match="YAML"):
        StageSyncHandler.validate_plugin_configs([{"type": plugin.code, "yaml": r"label: 中文\ncount: 2"}])
