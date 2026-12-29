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

import argparse
import json
import os

import pytest

from apigateway.apps.bk_itsm.management.commands.register_to_itsm import Command as RegisterToItsmCommand
from apigateway.apps.bk_itsm.models import ItsmSystemConfig
from apigateway.apps.permission.constants import FormattedGrantDimensionEnum
from apigateway.components.bkitsm import ItsmFormModelUpdateResult, ItsmWorkflowList
from apigateway.service.bk_itsm import ItsmPermissionApplyHelper


class TestItsmPermissionApplyHelper:
    def test_is_ready_logs_lookup_exception(self, mocker, caplog):
        caplog.set_level("WARNING", logger="apigateway.service.bk_itsm")
        mocker.patch.object(ItsmSystemConfig.objects, "get", side_effect=RuntimeError("database unavailable"))

        assert ItsmPermissionApplyHelper().is_ready() is False

        assert "database unavailable" in caplog.text
        records = [
            record
            for record in caplog.records
            if record.name == "apigateway.service.bk_itsm"
            and "Failed to check ITSM integration readiness" in record.getMessage()
        ]
        assert len(records) == 1
        assert records[0].exc_info is not None

    def test_default_system_code_should_match_template_system_code(self):
        parser = argparse.ArgumentParser()
        RegisterToItsmCommand().add_arguments(parser)
        options = parser.parse_args([])
        with open(options.template_file, encoding="utf-8") as fp:
            template = json.load(fp)

        helper = ItsmPermissionApplyHelper()
        assert helper.system_code == template["system"]["code"]

    def test_register_to_itsm_default_template_file_should_exist(self):
        parser = argparse.ArgumentParser()
        RegisterToItsmCommand().add_arguments(parser)
        options = parser.parse_args([])

        assert options.template_file.endswith("apps/bk_itsm/management/system_bk-apigateway.json")
        assert os.path.exists(options.template_file)

    def test_register_to_itsm_form_model_update_options(self):
        parser = argparse.ArgumentParser()
        RegisterToItsmCommand().add_arguments(parser)
        options = parser.parse_args(["--update-form-model", "--form-model-key", "fm-001"])

        assert options.update_form_model is True
        assert options.form_model_key == "fm-001"

    def test_register_to_itsm_form_model_key_requires_update_form_model(self):
        parser = argparse.ArgumentParser()
        RegisterToItsmCommand().add_arguments(parser)
        options = parser.parse_args(["--form-model-key", "fm-001"])

        with pytest.raises(RuntimeError, match="--form-model-key requires --update-form-model"):
            RegisterToItsmCommand().handle(**vars(options))

    def test_register_to_itsm_update_form_model_fails_when_workflow_list_query_failed(self, mocker):
        parser = argparse.ArgumentParser()
        RegisterToItsmCommand().add_arguments(parser)
        options = parser.parse_args(["--update-form-model"])

        mocker.patch(
            "apigateway.apps.bk_itsm.management.commands.register_to_itsm.system_workflow_list",
            side_effect=Exception("ITSM 503"),
        )
        mock_system_migrate = mocker.patch(
            "apigateway.apps.bk_itsm.management.commands.register_to_itsm.system_migrate"
        )

        with pytest.raises(RuntimeError, match="failed to query system_workflow_list"):
            RegisterToItsmCommand().handle(**vars(options))

        mock_system_migrate.assert_not_called()

    def test_register_to_itsm_migrates_when_system_not_registered(self, mocker):
        parser = argparse.ArgumentParser()
        RegisterToItsmCommand().add_arguments(parser)
        options = parser.parse_args([])

        command = RegisterToItsmCommand()
        mocker.patch.object(command, "_get_system_workflow_list", return_value=ItsmWorkflowList.empty())
        mock_system_migrate = mocker.patch(
            "apigateway.apps.bk_itsm.management.commands.register_to_itsm.system_migrate"
        )
        mock_ensure_config = mocker.patch.object(command, "_ensure_config_from_template")

        command.handle(**vars(options))

        mock_system_migrate.assert_called_once()
        mock_ensure_config.assert_called_once()

    def test_get_system_workflow_list_does_not_warn_when_system_not_found(self, mocker):
        mocker.patch(
            "apigateway.apps.bk_itsm.management.commands.register_to_itsm.system_workflow_list",
            return_value=ItsmWorkflowList.empty(),
        )
        mock_logger = mocker.patch("apigateway.apps.bk_itsm.management.commands.register_to_itsm.logger")

        result = RegisterToItsmCommand._get_system_workflow_list("bk-apigateway")

        assert result.is_registered is False
        mock_logger.warning.assert_not_called()

    def test_register_to_itsm_build_form_model_update_payload(self):
        parser = argparse.ArgumentParser()
        RegisterToItsmCommand().add_arguments(parser)
        options = parser.parse_args([])

        with open(options.template_file, encoding="utf-8") as fp:
            template = json.load(fp)

        payload = RegisterToItsmCommand._build_form_model_update_payload("bk-apigateway-20260804", template)

        assert payload["key"] == "20260804110000000101"
        assert payload["name"] == "bk-apigateway-20260804"
        assert payload["app_id"] == "core"
        assert payload["system_id"] == "bk-apigateway-20260804"
        assert payload["meta"]["fields"]["apply_reason"]["type"] == "textarea"
        assert "styleCode" not in payload["meta"]

    def test_register_to_itsm_update_form_model_when_system_registered(self, mocker):
        parser = argparse.ArgumentParser()
        RegisterToItsmCommand().add_arguments(parser)
        options = parser.parse_args(["--update-form-model"])

        with open(options.template_file, encoding="utf-8") as fp:
            template = json.load(fp)

        field_keys = set(template["form_models"][0]["meta"]["fields"].keys())
        remote_properties = {key: {} for key in field_keys}
        command = RegisterToItsmCommand()
        mocker.patch.object(
            command,
            "_get_system_workflow_list",
            return_value=ItsmWorkflowList.from_response(
                {
                    "count": 1,
                    "results": [{"form_schema": {"properties": remote_properties}}],
                }
            ),
        )
        mocker.patch.object(command, "_ensure_config_from_template")
        mock_update_form_model = mocker.patch(
            "apigateway.apps.bk_itsm.management.commands.register_to_itsm.update_form_model",
            return_value=ItsmFormModelUpdateResult(meta={"fields": {key: {} for key in field_keys}}),
        )
        mock_system_migrate = mocker.patch(
            "apigateway.apps.bk_itsm.management.commands.register_to_itsm.system_migrate"
        )

        command.handle(**vars(options))

        mock_system_migrate.assert_not_called()
        mock_update_form_model.assert_called_once()
        assert mock_update_form_model.call_args.kwargs["key"] == "20260804110000000101"
        assert "apply_reason" in mock_update_form_model.call_args.kwargs["meta"]["fields"]

    def test_register_to_itsm_update_form_model_does_not_require_workflow_schema_updated(self, mocker):
        parser = argparse.ArgumentParser()
        RegisterToItsmCommand().add_arguments(parser)
        options = parser.parse_args(["--update-form-model"])

        with open(options.template_file, encoding="utf-8") as fp:
            template = json.load(fp)

        field_keys = set(template["form_models"][0]["meta"]["fields"].keys())
        remote_properties = {"ticket_info_group": {}, "ticket_handle_group": {}}
        command = RegisterToItsmCommand()
        mocker.patch.object(
            command,
            "_get_system_workflow_list",
            return_value=ItsmWorkflowList.from_response(
                {
                    "count": 1,
                    "results": [{"form_schema": {"properties": remote_properties}}],
                }
            ),
        )
        mock_ensure_config = mocker.patch.object(command, "_ensure_config_from_template")
        mocker.patch(
            "apigateway.apps.bk_itsm.management.commands.register_to_itsm.update_form_model",
            return_value=ItsmFormModelUpdateResult(meta={"fields": {key: {} for key in field_keys}}),
        )
        mock_system_migrate = mocker.patch(
            "apigateway.apps.bk_itsm.management.commands.register_to_itsm.system_migrate"
        )

        command.handle(**vars(options))

        mock_system_migrate.assert_not_called()
        mock_ensure_config.assert_called_once()

    def test_default_mcp_workflow_auto_approves_the_creator(self):
        parser = argparse.ArgumentParser()
        RegisterToItsmCommand().add_arguments(parser)
        with open(parser.parse_args([]).template_file, encoding="utf-8") as fp:
            template = json.load(fp)

        workflow = next(item for item in template["workflows"] if "MCP" in item["workflow"]["name"])
        approval = next(node for node in workflow["version"]["activities"].values() if node["type"] == "APPROVE_TASK")
        assert [p["path"] for p in approval["meta"]["processors"]] == ["instance_approvers"]
        assert approval["meta"]["advanced_settings"]["creator_auto_approve"] is True

    def test_register_to_itsm_default_template_contains_apply_reason_and_style(self):
        parser = argparse.ArgumentParser()
        RegisterToItsmCommand().add_arguments(parser)
        options = parser.parse_args([])

        with open(options.template_file, encoding="utf-8") as fp:
            template = json.load(fp)

        form_model_meta = template["form_models"][0]["meta"]
        assert form_model_meta["fields"]["apply_reason"]["type"] == "textarea"
        for translation in form_model_meta["fields"]["apply_reason"]["meta"]["translations"].values():
            assert translation["name_en"] == "Apply Reason"
            assert translation["name_zh_hans"] == "申请理由"
        assert form_model_meta["fields_order"] == [
            "gateway_name",
            "grant_dimension",
            "bk_app_code",
            "apply_record_id",
            "apply_resources",
            "apply_reason",
            "instance_approvers",
        ]

        for workflow_item in template["workflows"]:
            version = workflow_item["version"]
            submit_activity = next(
                activity for activity in version["activities"].values() if activity["type"] == "SUBMIT"
            )
            assert submit_activity["meta"]["fields"]["apply_reason"] == {"state": "readonly", "required": False}

            form_canvas_data = version["form_canvas_data"]
            assert form_canvas_data["jsonschema"]["properties"]["apply_reason"]["maxLength"] == 512

            def iter_layout_fields(layout):
                for row in layout:
                    for field in row["list"]:
                        yield field
                        yield from iter_layout_fields(field.get("list", []))

            layout = form_canvas_data["form_data"]["layout"]
            assert [field["key"] for row in layout for field in row["list"]] == [
                "ticket_info_group",
                "ticket_handle_group",
            ]
            assert [field["key"] for field in layout[0]["list"][0]["list"][0]["list"]] == [
                "ticket__title",
                "gateway_name",
            ]
            layout_fields = list(iter_layout_fields(layout))
            assert "apply_reason" in {field["key"] for field in layout_fields}
            apply_reason_layout = next(field for field in layout_fields if field["key"] == "apply_reason")
            for translation in apply_reason_layout["translations"].values():
                assert translation["name_en"] == "Apply Reason"
                assert translation["name_zh_hans"] == "申请理由"
            assert apply_reason_layout["verification"]["wordLimit"]["value"]["max"] == 512
            assert ".reason" in form_canvas_data["form_data"]["styleCode"]
            assert form_canvas_data["form_data"]["classList"] == [
                "header",
                "gateway",
                "scope",
                "target",
                "app",
                "reason",
                "ticket",
                "approver",
            ]

    def test_build_callback_url_prefers_configured_url(self, settings):
        settings.BK_API_URL_TMPL = "https://bkapi.example.com/api/{api_name}"
        settings.BK_ITSM4_CALLBACK_PATH = "/prod/api/v2/inner/itsm/callback/"
        settings.BK_ITSM4_CALLBACK_URL = (
            "  https://bkapi-dev.example.com/api/bk-apigateway/prod/api/v2/inner/itsm/callback/  "
        )

        helper = ItsmPermissionApplyHelper()
        callback_url = helper._build_callback_url()

        assert callback_url == "https://bkapi-dev.example.com/api/bk-apigateway/prod/api/v2/inner/itsm/callback/"

    def test_build_callback_url_uses_configured_path(self, settings):
        settings.BK_API_URL_TMPL = "https://bkapi.example.com/api/{api_name}"
        settings.BK_ITSM4_CALLBACK_PATH = "/stag/api/v2/inner/itsm/callback/"
        settings.BK_ITSM4_CALLBACK_URL = ""

        helper = ItsmPermissionApplyHelper()
        callback_url = helper._build_callback_url()

        assert callback_url == "https://bkapi.example.com/api/bk-apigateway/stag/api/v2/inner/itsm/callback/"

    def test_build_callback_url_ignores_blank_override(self, settings):
        settings.BK_API_URL_TMPL = "https://bkapi.example.com/api/{api_name}"
        settings.BK_ITSM4_CALLBACK_PATH = "/gray/api/v2/inner/itsm/callback/"
        settings.BK_ITSM4_CALLBACK_URL = "   "

        helper = ItsmPermissionApplyHelper()
        callback_url = helper._build_callback_url()

        assert callback_url == "https://bkapi.example.com/api/bk-apigateway/gray/api/v2/inner/itsm/callback/"

    def test_build_ticket_url_with_valid_template(self, settings):
        settings.BK_ITSM4_TICKET_URL_TEMPLATE = "http://itsm.example.com/ticket/{ticket_id}"

        url = ItsmPermissionApplyHelper.build_ticket_url("102025092210362600001802")
        assert url == "http://itsm.example.com/ticket/102025092210362600001802"

    def test_build_ticket_url_returns_empty_when_template_not_set(self, settings):
        settings.BK_ITSM4_TICKET_URL_TEMPLATE = ""

        url = ItsmPermissionApplyHelper.build_ticket_url("102025092210362600001802")
        assert url == ""

    def test_build_ticket_url_returns_empty_when_ticket_id_empty(self, settings):
        settings.BK_ITSM4_TICKET_URL_TEMPLATE = "http://itsm.example.com/ticket/{ticket_id}"

        assert ItsmPermissionApplyHelper.build_ticket_url("") == ""
        # Exercise the fallback for None outside the declared input type.
        assert ItsmPermissionApplyHelper.build_ticket_url(None) == ""  # ty: ignore[invalid-argument-type]

    def test_build_ticket_title_for_gateway(self):
        title = ItsmPermissionApplyHelper._build_ticket_title(
            FormattedGrantDimensionEnum.GATEWAY.value, "demo-gateway", "bk-test", "demo-gateway"
        )
        assert title == "应用 [bk-test] 申请蓝鲸 API 网关 [demo-gateway] 权限"

    def test_build_ticket_title_for_mcp_server(self):
        title = ItsmPermissionApplyHelper._build_ticket_title(
            FormattedGrantDimensionEnum.MCP_SERVER.value, "demo-gateway", "bk-test", "mcp-a"
        )
        assert title == "应用 [bk-test] 申请蓝鲸 MCP [mcp-a] 权限"

    def test_build_apply_resources_display_for_gateway(self):
        helper = ItsmPermissionApplyHelper()
        result = helper._build_apply_resources_display(
            FormattedGrantDimensionEnum.GATEWAY.value, "demo-gateway", ["res-a", "res-b"]
        )
        assert result == "demo-gateway"

    def test_build_apply_resources_display_within_limit(self):
        helper = ItsmPermissionApplyHelper()
        result = helper._build_apply_resources_display(
            FormattedGrantDimensionEnum.RESOURCE.value, "demo-gateway", ["res-a", "res-b"]
        )
        assert result == "res-a, res-b"

    def test_build_apply_resources_display_truncated(self):
        helper = ItsmPermissionApplyHelper()
        result = helper._build_apply_resources_display(
            FormattedGrantDimensionEnum.RESOURCE.value,
            "demo-gateway",
            ["res-a", "res-b", "res-c", "res-d", "res-e", "res-f"],
            max_display=5,
        )
        assert result == "res-a, res-b, res-c, res-d, res-e 等 6 个资源"

    def test_build_apply_resources_display_fallback_to_gateway_when_empty(self):
        helper = ItsmPermissionApplyHelper()
        result = helper._build_apply_resources_display(FormattedGrantDimensionEnum.RESOURCE.value, "demo-gateway", [])
        assert result == "demo-gateway"

    def test_build_form_options_uses_enum(self):
        options = ItsmPermissionApplyHelper._build_form_options(FormattedGrantDimensionEnum.GATEWAY.value)
        assert options["grant_dimension"][0]["name"] == "网关"
        assert options["grant_dimension"][0]["key"] == FormattedGrantDimensionEnum.GATEWAY.value

        options = ItsmPermissionApplyHelper._build_form_options(FormattedGrantDimensionEnum.RESOURCE.value)
        assert options["grant_dimension"][0]["name"] == "资源"
        assert options["grant_dimension"][0]["key"] == FormattedGrantDimensionEnum.RESOURCE.value

        options = ItsmPermissionApplyHelper._build_form_options(FormattedGrantDimensionEnum.MCP_SERVER.value)
        assert options["grant_dimension"][0]["name"] == "MCP Server"
        assert options["grant_dimension"][0]["key"] == FormattedGrantDimensionEnum.MCP_SERVER.value
